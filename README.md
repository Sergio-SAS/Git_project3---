# Нормализация Excel и чат-боты (Telegram / VK / MAX)

Проект обрабатывает Excel-файл пользователя (`.xlsx`) через локальный пайплайн `task_05_full_pipeline.py` и возвращает нормализованный файл в тот же канал (Telegram или VK). Архитектура построена через единое backend-ядро в `services/`.

## Возможности

- Нормализация всех 5 листов входного файла (`homework_lesson13.xlsx`).
- Единый сервис обработки для всех платформ (`services/normalize_service.py`).
- Уникальное имя результата: `clean_<platform>_<user_id>_<YYYYMMDD_HHMMSS>.xlsx`.
- Валидация входного файла: поддерживается только `.xlsx`.
- Безопасная очистка временных файлов после каждого запроса.
- Поддержка ботов:
  - Telegram: готово.
  - VK: готово.
  - MAX: будет включен после добавления рабочего токена и подтверждения API.

## Установка

1. Убедитесь, что установлен Python 3.10+.
2. Установите зависимости:

```bash
pip install -r requirements.txt
```

3. Создайте `env/.env`.

## Переменные окружения (`env/.env`)

Минимально необходимый пример:

```env
# --- Общие ---
BOT_REQUEST_TIMEOUT_SEC=20
LOG_LEVEL=INFO

# --- Telegram ---
TELEGRAM_BOT_TOKEN=your_telegram_bot_token

# --- VK ---
VK_BOT_TOKEN=your_vk_group_token
VK_GROUP_ID=your_vk_group_id

# --- MAX (этап D, позже) ---
MAX_BOT_TOKEN=will_be_added_later

# --- Яндекс.Диск (опционально) ---
YANDEX_API_KEY=your_yandex_oauth_token
YANDEX_INPUT_PATH=/homework_lesson13.xlsx
YANDEX_OUTPUT_FILENAME=clean_homework_result.xlsx

# --- Google Drive (опционально) ---
GOOGLE_CREDENTIALS_PATH=env/google-service-account.json
GOOGLE_FILE_ID=your_google_file_id
GOOGLE_OUTPUT_FILENAME=clean_homework_result.xlsx
```

## Команды запуска ботов

Telegram:

```bash
python bots/telegram_bot.py
```

VK:

```bash
python bots/vk_bot.py
```

MAX (после этапа D):

```bash
python bots/max_bot.py
```

## Локальный end-to-end тест (Telegram / VK)

1. Заполните токены в `env/.env`.
2. Установите зависимости: `pip install -r requirements.txt`.
3. Запустите нужного бота:
   - Telegram: `python bots/telegram_bot.py`
   - VK: `python bots/vk_bot.py`
4. Отправьте в бот файл `homework_lesson13.xlsx`.
5. Убедитесь, что:
   - бот принимает файл;
   - бот присылает нормализованный `.xlsx` в тот же чат/диалог;
   - имя результата имеет формат `clean_<platform>_<user_id>_<YYYYMMDD_HHMMSS>.xlsx`.

## Типовые ошибки и что проверить

- `Поддерживаются только файлы формата .xlsx`:
  - отправлен не `.xlsx` файл.
- `Превышено время обработки (20 сек)`:
  - увеличьте `BOT_REQUEST_TIMEOUT_SEC` или протестируйте на меньшем файле.
- `Не найден TELEGRAM_BOT_TOKEN` / `Не найден VK_BOT_TOKEN`:
  - проверьте переменные в `env/.env`.
- VK не отвечает:
  - проверьте `VK_GROUP_ID`, права токена (`messages`, `docs`) и включенный Long Poll.

## Дополнительно

- Папка `env/` (включая `env/.env` и ключи) должна оставаться вне git.
- Для теста лучше использовать файл `homework_lesson13.xlsx` из корня проекта.
- Cloud-сценарии по-прежнему доступны:
  - `python sync_yandex.py`
  - `python sync_google.py`
