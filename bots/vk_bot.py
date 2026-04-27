import logging
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from pathlib import Path

import requests
import vk_api
from vk_api.exceptions import ApiError
from vk_api.longpoll import VkEventType, VkLongPoll

# Allow running as: python bots/vk_bot.py
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from services.normalize_service import normalize_uploaded_file
from services.temp_storage import RequestTempStorage
from services.validators import InputFileValidationError

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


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
            env[key.strip()] = value.strip().strip('"').strip("'")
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


def parse_group_id(raw_value: str) -> int | None:
    text = str(raw_value).strip()
    if not text:
        return None
    match = re.search(r"(?:club)?(\d+)", text)
    return int(match.group(1)) if match else None


def send_text(vk, peer_id: int, text: str) -> None:
    vk.messages.send(
        peer_id=peer_id,
        random_id=random.randint(1, 2_147_483_647),
        message=text,
    )


def get_message(vk, message_id: int) -> dict:
    payload = vk.messages.getById(message_ids=message_id)
    items = payload.get("items", [])
    if not items:
        raise RuntimeError("Не удалось получить данные входящего сообщения из VK API.")
    return items[0]


def pick_doc_attachment(message: dict) -> dict | None:
    attachments = message.get("attachments", [])
    for item in attachments:
        if item.get("type") == "doc":
            return item.get("doc")
    return None


def download_doc_to_path(url: str, local_path: str) -> None:
    response = requests.get(url, timeout=60)
    response.raise_for_status()
    with open(local_path, "wb") as f:
        f.write(response.content)


def upload_doc_to_peer(vk, peer_id: int, file_name: str, file_bytes: bytes) -> str:
    with RequestTempStorage(prefix="vk_out_") as storage:
        local_output_path = storage.path(file_name)
        with open(local_output_path, "wb") as f:
            f.write(file_bytes)

        upload_server = vk.docs.getMessagesUploadServer(type="doc", peer_id=peer_id)
        with open(local_output_path, "rb") as file_obj:
            upload_resp = requests.post(
                upload_server["upload_url"],
                files={
                    "file": (
                        file_name,
                        file_obj,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
                timeout=60,
            )
        upload_resp.raise_for_status()
        upload_payload = upload_resp.json()
        file_field = upload_payload.get("file")
        if not file_field:
            raise RuntimeError(f"Не удалось загрузить документ в VK: {upload_payload}")

        save_resp = vk.docs.save(file=file_field, title=file_name)
        doc_info = save_resp.get("doc") if isinstance(save_resp, dict) else None
        if not doc_info and isinstance(save_resp, list) and save_resp:
            doc_info = save_resp[0]
        if not doc_info:
            raise RuntimeError(f"VK docs.save вернул неожиданный формат: {save_resp}")

        return f"doc{doc_info['owner_id']}_{doc_info['id']}"


def process_document(url: str, title: str, user_id: str, timeout_sec: int) -> tuple[bytes, str]:
    with RequestTempStorage(prefix="vk_in_") as storage:
        local_input_path = storage.path(title)
        download_doc_to_path(url, str(local_input_path))
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(
                normalize_uploaded_file,
                input_path=local_input_path,
                platform="vk",
                user_id=user_id,
            )
            return future.result(timeout=timeout_sec)


def handle_message(vk, event, timeout_sec: int) -> None:
    message = get_message(vk, event.message_id)
    peer_id = message["peer_id"]
    user_id = str(message.get("from_id", "unknown"))

    doc = pick_doc_attachment(message)
    if not doc:
        send_text(vk, peer_id, "Пришлите .xlsx файлом, и я верну нормализованный результат.")
        return

    ext = str(doc.get("ext", "")).lower()
    title = doc.get("title", "uploaded.xlsx")
    url = doc.get("url")
    if ext != "xlsx":
        send_text(
            vk,
            peer_id,
            "Поддерживаются только файлы формата .xlsx. Пожалуйста, отправьте корректный Excel-файл.",
        )
        return
    if not url:
        send_text(vk, peer_id, "Не удалось получить ссылку на файл из VK. Отправьте файл повторно.")
        return

    send_text(vk, peer_id, "Файл получен. Запускаю нормализацию...")
    start_ts = time.perf_counter()
    try:
        result_bytes, result_name = process_document(
            url=url,
            title=title,
            user_id=user_id,
            timeout_sec=timeout_sec,
        )
        attachment = upload_doc_to_peer(vk, peer_id, result_name, result_bytes)
        send_text(vk, peer_id, "Готово. Нормализованный файл отправлен.")
        vk.messages.send(
            peer_id=peer_id,
            random_id=random.randint(1, 2_147_483_647),
            attachment=attachment,
        )

        elapsed = time.perf_counter() - start_ts
        logger.info(
            "VK request done | user_id=%s file=%s duration=%.2fs status=success",
            user_id,
            title,
            elapsed,
        )
    except FuturesTimeoutError:
        send_text(
            vk,
            peer_id,
            f"Превышено время обработки ({timeout_sec} сек). Попробуйте файл меньшего размера.",
        )
    except ApiError as exc:
        code = getattr(exc, "code", None)
        if code == 15 or "current scopes" in str(exc).lower():
            send_text(
                vk,
                peer_id,
                "Файл обработан, но боту не хватает прав VK для отправки документов. "
                "Нужно выдать токену права messages и docs, затем перезапустить бота.",
            )
            logger.exception("VK token lacks required scopes (messages/docs)")
            return
        logger.exception("VK API error during request processing")
        send_text(
            vk,
            peer_id,
            "Ошибка VK API при отправке результата. Попробуйте повторить позже.",
        )
    except InputFileValidationError as exc:
        send_text(vk, peer_id, str(exc))
    except Exception:
        logger.exception("VK request failed | user_id=%s file=%s status=error", user_id, title)
        send_text(
            vk,
            peer_id,
            "Не удалось обработать файл. Проверьте, что это корректный .xlsx, и повторите попытку.",
        )


def main() -> None:
    env_map = load_env_config()
    token = get_setting("VK_BOT_TOKEN", env_map)
    group_id_raw = get_setting("VK_GROUP_ID", env_map, "")
    group_id = parse_group_id(group_id_raw)
    timeout_sec = int(get_setting("BOT_REQUEST_TIMEOUT_SEC", env_map, "20"))

    if not token:
        raise SystemExit("Не найден VK_BOT_TOKEN. Добавьте токен в env/.env или переменные окружения.")

    vk_session = vk_api.VkApi(token=token)
    vk = vk_session.get_api()
    longpoll = VkLongPoll(vk_session, group_id=group_id) if group_id else VkLongPoll(vk_session)

    logger.info("VK bot started")
    for event in longpoll.listen():
        if event.type == VkEventType.MESSAGE_NEW and event.to_me:
            try:
                handle_message(vk, event, timeout_sec=timeout_sec)
            except Exception:
                logger.exception("Unhandled VK event error")


if __name__ == "__main__":
    main()

