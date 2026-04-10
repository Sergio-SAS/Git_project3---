# Нормализация Excel из Яндекс.Диска и Google Drive

Проект автоматизирует обработку многолистового Excel-файла: скачивает исходник из облака, прогоняет локальный пайплайн нормализации, загружает результат обратно в облако и удаляет временные файлы.

## Что делает пайплайн

- Обрабатывает 5 рабочих листов (`1..5`) из исходного файла.
- Для листов `1, 2, 3, 5` применяет форматную нормализацию (даты, телефоны, суммы, статусы, очистка).
- Для листа `4` применяет логическую агрегацию заказов (`1 order_id = 1 строка`).
- Сохраняет результат в `clean_homework_result.xlsx`.

## Установка

1. Убедитесь, что установлен Python 3.10+.
2. Установите зависимости:

```bash
pip install -r requirements.txt
```

3. Создайте файл `env/.env` на основе `.env.example`.

## Настройка `env/.env`

Пример переменных:

```env
YANDEX_API_KEY=your_yandex_oauth_token
YANDEX_INPUT_PATH=/homework_lesson13.xlsx
YANDEX_OUTPUT_FILENAME=clean_homework_result.xlsx

GOOGLE_CREDENTIALS_PATH=env/google-service-account.json
GOOGLE_FILE_ID=your_google_file_id
GOOGLE_OUTPUT_FILENAME=clean_homework_result.xlsx
```

## Яндекс.Диск: получение OAuth-токена

1. Перейдите в кабинет разработчика Яндекса: [https://oauth.yandex.ru/](https://oauth.yandex.ru/).
2. Создайте приложение и запросите доступ к Яндекс.Диску.
3. Получите OAuth-токен.
4. Вставьте токен в `env/.env` в переменную `YANDEX_API_KEY`.
5. Укажите путь к исходному файлу в `YANDEX_INPUT_PATH` (например, `/homework_lesson13.xlsx`).

Запуск:

```bash
python sync_yandex.py
```

## Google Drive: Service Account и `credentials.json`

1. Откройте Google Cloud Console: [https://console.cloud.google.com/](https://console.cloud.google.com/).
2. Создайте проект (или используйте существующий).
3. Включите Google Drive API.
4. Создайте Service Account.
5. Сгенерируйте JSON-ключ и сохраните его в `env/` (например, `env/google-service-account.json`).
6. Укажите путь к ключу в `GOOGLE_CREDENTIALS_PATH` и ID файла в `GOOGLE_FILE_ID` в `env/.env`.
7. Обязательно расшарьте исходный файл/папку на email сервисного аккаунта (`client_email` из JSON-ключа), иначе скрипт не получит доступ.

Запуск:

```bash
python sync_google.py
```

## Полезные замечания

- Папка `env/` (включая `env/.env` и JSON-ключи) уже добавлена в `.gitignore`.
- Временные локальные файлы (`temp_yandex.xlsx`, `temp_google.xlsx`) удаляются автоматически после завершения скриптов.
