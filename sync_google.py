import os
import sys

try:
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
except ImportError as exc:
    raise SystemExit(
        "Библиотеки Google API не установлены. Установите: "
        "pip install google-api-python-client google-auth"
    ) from exc

from services.normalize_service import normalize_uploaded_file

SCOPES = ["https://www.googleapis.com/auth/drive"]


def read_env_file(path=".env"):
    env = {}
    if not os.path.exists(path):
        return env

    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            env[key] = value
    return env


def load_env_config():
    for candidate in ("env/.env", ".env"):
        env_map = read_env_file(candidate)
        if env_map:
            return env_map
    return {}


def get_setting(name, env_map, default=None):
    value = os.getenv(name)
    if value is not None and str(value).strip() != "":
        return value

    value = env_map.get(name)
    if value is not None and str(value).strip() != "":
        return value

    return default


def cleanup_local_files(paths):
    print("Удаление временных файлов...")
    for path in paths:
        if path and os.path.exists(path):
            os.remove(path)
            print(f"Удален файл: {path}")


def build_drive_service(credentials_path):
    print(f"Чтение credentials: {credentials_path}")
    credentials = service_account.Credentials.from_service_account_file(
        credentials_path, scopes=SCOPES
    )
    print("Подключение к Google Drive API...")
    service = build("drive", "v3", credentials=credentials)
    return service


def download_file_by_id(service, file_id, local_path):
    print(f"Получение метаданных файла по ID: {file_id}")
    file_meta = service.files().get(fileId=file_id, fields="id,name,parents").execute()
    request = service.files().get_media(fileId=file_id)
    with open(local_path, "wb") as f:
        downloader = MediaIoBaseDownload(f, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    print(f"Файл скачан: {local_path}")
    return file_meta


def upload_result(service, local_output_path, output_filename, parents):
    parent_id = parents[0] if parents else None
    safe_name = output_filename.replace("'", "\\'")
    query_parts = [f"name='{safe_name}'", "trashed=false"]
    if parent_id:
        query_parts.append(f"'{parent_id}' in parents")
    query = " and ".join(query_parts)

    existing = service.files().list(
        q=query,
        fields="files(id,name)",
        pageSize=1,
    ).execute().get("files", [])

    media = MediaFileUpload(
        local_output_path,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        resumable=False,
    )

    if existing:
        target_id = existing[0]["id"]
        print(f"Обновление существующего файла: {existing[0]['name']} ({target_id})")
        service.files().update(fileId=target_id, media_body=media).execute()
    else:
        metadata = {"name": output_filename}
        if parent_id:
            metadata["parents"] = [parent_id]
        print("Создание нового файла результата на Google Drive...")
        service.files().create(body=metadata, media_body=media, fields="id,name").execute()


def main():
    env_map = load_env_config()
    credentials_path = get_setting("GOOGLE_CREDENTIALS_PATH", env_map, "credentials.json")
    file_id = get_setting("GOOGLE_FILE_ID", env_map)
    output_filename = get_setting("GOOGLE_OUTPUT_FILENAME", env_map, "clean_homework_result.xlsx")

    if not file_id:
        print("Ошибка: переменная GOOGLE_FILE_ID не найдена в .env или в переменных окружения.")
        sys.exit(1)

    if not os.path.exists(credentials_path):
        print(f"Ошибка: файл credentials не найден: {credentials_path}")
        sys.exit(1)

    local_input_path = "temp_google.xlsx"
    local_output_path = output_filename
    cleanup_targets = [local_input_path, local_output_path]

    try:
        service = build_drive_service(credentials_path)
        print("Подключение к Google Drive API установлено.")

        source_meta = download_file_by_id(service, file_id, local_input_path)

        print("Запуск backend-ядра нормализации...")
        result_bytes, result_name = normalize_uploaded_file(
            input_path=local_input_path,
            platform="google",
            user_id=file_id,
        )
        with open(local_output_path, "wb") as out_f:
            out_f.write(result_bytes)
        print(f"Локальная обработка завершена. Результат: {result_name}")

        print("Загрузка результата на Google Drive...")
        upload_result(
            service=service,
            local_output_path=local_output_path,
            output_filename=output_filename,
            parents=source_meta.get("parents", []),
        )
        print("Загрузка результата завершена.")
    except Exception as exc:
        print(f"Ошибка выполнения sync_google.py: {exc}")
        sys.exit(1)
    finally:
        cleanup_local_files(cleanup_targets)


if __name__ == "__main__":
    main()
