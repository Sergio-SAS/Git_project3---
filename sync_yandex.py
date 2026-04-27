import os
import sys
from pathlib import PurePosixPath

try:
    import yadisk
except ImportError as exc:
    raise SystemExit(
        "Библиотека 'yadisk' не установлена. Установите ее командой: pip install yadisk"
    ) from exc

from services.normalize_service import normalize_uploaded_file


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


def build_remote_output_path(remote_input_path, output_filename):
    input_path = PurePosixPath(remote_input_path)
    parent = str(input_path.parent)
    if parent in {"", "."}:
        parent = "/"
    if parent == "/":
        return f"/{output_filename}"
    return f"{parent}/{output_filename}"


def cleanup_local_files(paths):
    print("Удаление временных файлов...")
    for path in paths:
        if path and os.path.exists(path):
            os.remove(path)
            print(f"Удален файл: {path}")


def main():
    env_map = load_env_config()
    token = get_setting("YANDEX_API_KEY", env_map)
    if not token:
        token = get_setting("YANDEX_TOKEN", env_map)
    remote_input_path = get_setting("YANDEX_INPUT_PATH", env_map, "/homework_lesson13.xlsx")
    output_filename = get_setting("YANDEX_OUTPUT_FILENAME", env_map, "clean_homework_result.xlsx")
    remote_output_path = build_remote_output_path(remote_input_path, output_filename)

    if not token:
        print(
            "Ошибка: переменная YANDEX_API_KEY (или YANDEX_TOKEN) не найдена "
            "в .env или в переменных окружения."
        )
        sys.exit(1)

    local_input_path = "temp_yandex.xlsx"
    local_output_path = output_filename
    cleanup_targets = [local_input_path, local_output_path]

    print("Подключение к Яндекс.Диску...")
    disk = yadisk.YaDisk(token=token)

    try:
        if not disk.check_token():
            print("Ошибка: токен Яндекс.Диска невалиден.")
            sys.exit(1)
        print("Успешное подключение к Яндекс.Диску.")

        print(f"Скачивание файла: {remote_input_path} -> {local_input_path}")
        disk.download(remote_input_path, local_input_path)
        print("Скачивание завершено.")

        print("Запуск backend-ядра нормализации...")
        result_bytes, result_name = normalize_uploaded_file(
            input_path=local_input_path,
            platform="yandex",
            user_id="disk_user",
        )
        with open(local_output_path, "wb") as out_f:
            out_f.write(result_bytes)
        print(f"Локальная обработка завершена. Результат: {result_name}")

        print(f"Загрузка результата: {local_output_path} -> {remote_output_path}")
        disk.upload(local_output_path, remote_output_path, overwrite=True)
        print("Загрузка завершена (overwrite=True).")
    except Exception as exc:
        print(f"Ошибка выполнения sync_yandex.py: {exc}")
        sys.exit(1)
    finally:
        cleanup_local_files(cleanup_targets)


if __name__ == "__main__":
    main()
