import asyncio
import logging
import os
import sys
from pathlib import Path

from telegram import InputFile, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

# Allow running as: python bots/telegram_bot.py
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


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    del context
    if update.message:
        await update.message.reply_text(
            "Отправьте Excel-файл (.xlsx), и я верну нормализованный результат."
        )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.document:
        return

    document = update.message.document
    file_name = document.file_name or "uploaded.xlsx"

    if not file_name.lower().endswith(".xlsx"):
        await update.message.reply_text(
            "Поддерживаются только файлы формата .xlsx. "
            "Пожалуйста, отправьте корректный Excel-файл."
        )
        return

    timeout_sec = int(context.bot_data.get("request_timeout_sec", 20))
    user_id = str(update.effective_user.id) if update.effective_user else "unknown"

    await update.message.reply_text("Файл получен. Запускаю нормализацию...")

    try:
        with RequestTempStorage(prefix="telegram_in_") as storage:
            input_path = storage.path(file_name)
            telegram_file = await document.get_file()
            await telegram_file.download_to_drive(custom_path=str(input_path))

            result_bytes, result_name = await asyncio.wait_for(
                asyncio.to_thread(
                    normalize_uploaded_file,
                    input_path=input_path,
                    platform="telegram",
                    user_id=user_id,
                ),
                timeout=timeout_sec,
            )

        await update.message.reply_document(
            document=InputFile(result_bytes, filename=result_name),
            caption="Готово. Нормализованный файл во вложении.",
        )
    except asyncio.TimeoutError:
        await update.message.reply_text(
            f"Превышено время обработки ({timeout_sec} сек). Попробуйте файл меньшего размера."
        )
    except InputFileValidationError as exc:
        await update.message.reply_text(str(exc))
    except Exception:
        logger.exception("Telegram request failed")
        await update.message.reply_text(
            "Не удалось обработать файл. Проверьте, что это корректный .xlsx, и повторите попытку."
        )


def main() -> None:
    env_map = load_env_config()
    token = get_setting("TELEGRAM_BOT_TOKEN", env_map)
    timeout_sec = int(get_setting("BOT_REQUEST_TIMEOUT_SEC", env_map, "20"))

    if not token:
        raise SystemExit(
            "Не найден TELEGRAM_BOT_TOKEN. Добавьте токен в env/.env или переменные окружения."
        )

    app = Application.builder().token(token).build()
    app.bot_data["request_timeout_sec"] = timeout_sec

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    logger.info("Telegram bot started")
    app.run_polling()


if __name__ == "__main__":
    main()

