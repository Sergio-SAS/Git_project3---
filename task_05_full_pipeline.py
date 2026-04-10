import argparse
import re
from pathlib import Path
import pandas as pd


# =========================
# Stage 1: phone + date
# =========================
def norm_phone(value):
    s = str(value).strip()
    if s.endswith(".0"):
        s = s[:-2]
    digits = re.sub(r"\D", "", s)
    if len(digits) == 10:
        digits = "7" + digits
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    return digits if len(digits) == 11 else None


def norm_date(value):
    text = str(value).strip().lower()
    if text in {"", "none", "nan", "nat"}:
        return None
        
    # Обработка русских названий месяцев
    ru_months = {
        'янв': '01', 'фев': '02', 'мар': '03', 'апр': '04',
        'май': '05', 'мая': '05', 'июн': '06', 'июл': '07',
        'авг': '08', 'сен': '09', 'окт': '10', 'ноя': '11', 'дек': '12'
    }
    for ru, num in ru_months.items():
        if ru in text:
            text = re.sub(r'[а-яёa-z]+', num, text)
            break
            
    # Приводим разделители к единому виду для надежного парсинга
    text = text.replace(' ', '.').replace('-', '.')
    text = re.sub(r'\.+', '.', text)

    if re.fullmatch(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", text):
        dt = pd.to_datetime(text, errors="coerce", dayfirst=False)
    else:
        dt = pd.to_datetime(text, errors="coerce", dayfirst=True)
        
    if pd.isna(dt):
        return None
    return dt.strftime("%Y-%m-%d")


# =========================
# Stage 2: amount + status
# =========================
def norm_amount(value):
    s = str(value).strip()
    # Оставляем только цифры, запятые, точки и минусы
    s = re.sub(r"[^\d,.\-]", "", s)
    if not s:
        return None
        
    # Если есть и запятая, и точка (например, 1,850.00 или 1.850,00)
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            # Запятая стоит после точки -> значит запятая это десятичный разделитель
            s = s.replace('.', '').replace(',', '.')
        else:
            # Точка стоит после запятой -> значит запятая это разделитель тысяч (1,850.00)
            s = s.replace(',', '')
    elif ',' in s:
        # Если есть только запятая
        parts = s.split(',')
        # Если запятых несколько (1,000,000) или после запятой ровно 3 цифры (5,000)
        if len(parts) > 2 or len(parts[-1]) == 3:
            s = s.replace(',', '') # Убираем разделитель тысяч
        else:
            s = s.replace(',', '.') # Это десятичная запятая (1250,50)
            
    try:
        return float(s)
    except ValueError:
        return None


status_map = {
    "завершен": "completed",
    "завершён": "completed",
    "закрыт": "completed",
    "в работе": "in_progress",
    "в процессе": "in_progress",
    "отменен": "cancelled",
    "отменён": "cancelled",
    "cancelled": "cancelled",
    "completed": "completed",
    "in_progress": "in_progress",
}


def norm_status(value):
    key = str(value).strip().lower()
    return status_map.get(key, "cancelled")


# =========================
# Stage 3: cleaning
# =========================
def remove_empty_rows(df, key_columns=None):
    if key_columns:
        existing_keys = [col for col in key_columns if col in df.columns]
        if existing_keys:
            return df.dropna(subset=existing_keys, how="all").copy()
    return df.dropna(how="all").copy()


def remove_total_rows(df, columns_to_check):
    result = df.copy()
    mask = pd.Series(False, index=result.index)
    for col in columns_to_check:
        if col in result.columns:
            col_str = result[col].astype(str).str.strip().str.upper()
            col_mask = col_str.str.startswith("ИТОГ") | col_str.str.startswith("---")
            mask = mask | col_mask
    return result[~mask].copy()


def trim_string_fields(df):
    result = df.copy()
    str_cols = result.select_dtypes(include=["object", "string"]).columns
    for col in str_cols:
        result[col] = result[col].astype(str).str.strip()
        result[col] = result[col].replace({"nan": None, "None": None})
    return result


def remove_full_duplicates(df):
    return df.drop_duplicates(keep="first").copy()


def clean_data(df, key_columns=None, columns_for_total_check=None):
    if columns_for_total_check is None:
        columns_for_total_check = []
    print(f"Строк до очистки: {len(df)}")
    step_1 = remove_empty_rows(df, key_columns=key_columns)
    print(f"После удаления пустых строк: {len(step_1)}")
    step_2 = remove_total_rows(step_1, columns_for_total_check)
    print(f"После удаления строк ИТОГО: {len(step_2)}")
    step_3 = trim_string_fields(step_2)
    step_4 = remove_full_duplicates(step_3)
    print(f"После удаления дублей: {len(step_4)}")
    return step_4


# =========================
# Stage 4: orders logic
# =========================
def extract_clients(df):
    row_type_norm = df["row_type"].astype(str).str.strip().str.lower()
    clients = df[row_type_norm == "клиент"].copy()
    if "vin" not in clients.columns:
        clients["vin"] = None
    if "master" not in clients.columns:
        clients["master"] = None
    return clients[["order_id", "date", "client", "phone", "vin", "master"]].copy()


def calc_order_totals(df):
    row_type_norm = df["row_type"].astype(str).str.strip().str.lower()
    return (
        df[row_type_norm.isin(["работа", "товар"])]
        .groupby("order_id", as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "total_amount"})
    )


def build_flat_orders(clients, totals):
    return clients.merge(totals, on="order_id", how="left")


def require_columns(df, required):
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Отсутствуют обязательные колонки: {missing}")


def _norm_col_name(name):
    return str(name).strip().lower()


def _pick_col(df, aliases, required=True):
    norm_to_real = {_norm_col_name(c): c for c in df.columns}
    for alias in aliases:
        if alias in norm_to_real:
            return norm_to_real[alias]
    if required:
        raise ValueError(f"Не найдена колонка. Ожидаются варианты: {aliases}")
    return None


def map_format_columns(df):
    out = pd.DataFrame()
    def assign_col(out_name, aliases):
        col = _pick_col(df, aliases, required=False)
        if col:
            out[out_name] = df[col]
        else:
            out[out_name] = None
            
    assign_col("visit_date", ["visit_date", "дата", "дата визита", "дата (исходная)"])
    assign_col("client_name", ["client_name", "клиент"])
    assign_col("phone", ["phone", "телефон", "телефон (исходный)"])
    assign_col("vin", ["vin"])
    assign_col("service_name", ["service_name", "услуга", "наименование"])
    assign_col("amount", ["amount", "сумма", "цена", "сумма (исходная)"])
    assign_col("status", ["status", "статус", "статус (исходный)", "тип строки"])
    assign_col("comment", ["comment", "комментарий", "тип проблемы", "тип проблемы суммы"])
    return out


def map_logic_columns(df):
    out = pd.DataFrame()
    def assign_col(out_name, aliases, req=False):
        col = _pick_col(df, aliases, required=req)
        if col:
            out[out_name] = df[col]
        else:
            out[out_name] = None
            
    assign_col("order_id", ["order_id", "id", "#"], req=True)
    assign_col("date", ["date", "дата"])
    assign_col("client", ["client", "клиент"])
    assign_col("phone", ["phone", "телефон"])
    assign_col("vin", ["vin"])
    assign_col("row_type", ["row_type", "тип строки"], req=True)
    assign_col("item_name", ["item_name", "наименование", "услуга"])
    assign_col("qty", ["qty", "кол-во", "количество"])
    assign_col("amount", ["amount", "цена", "сумма"], req=True)
    assign_col("master", ["master", "мастер"])
    assign_col("comment", ["comment", "комментарий"])
    return out


def read_sheet_with_fallback(path, sheet_name, skiprows):
    candidates = [skiprows, skiprows + 1, skiprows + 2]
    best_df = None
    best_bad = None
    for s in candidates:
        df = pd.read_excel(path, sheet_name=sheet_name, skiprows=s)
        bad_headers = 0
        for c in df.columns:
            c_str = str(c).strip().lower()
            if c_str.startswith("unnamed") or "задача" in c_str or "инструкция" in c_str:
                bad_headers += 1
        if best_bad is None or bad_headers < best_bad:
            best_bad = bad_headers
            best_df = df
        if bad_headers == 0:
            return df
    return best_df if best_df is not None else pd.read_excel(path, sheet_name=sheet_name, skiprows=skiprows)


def process_format_df(df):
    present_keys = [c for c in ["visit_date", "client_name", "phone", "amount"] if c in df.columns and df[c].notna().any()]
    if not present_keys:
        present_keys = None

    cleaned = clean_data(
        df,
        key_columns=present_keys,
        columns_for_total_check=["visit_date", "status", "client_name", "service_name"],
    )
    
    if "visit_date" in cleaned.columns:
        cleaned["visit_date"] = cleaned["visit_date"].apply(norm_date)
    if "phone" in cleaned.columns:
        cleaned["phone_norm"] = cleaned["phone"].apply(norm_phone)
    else:
        cleaned["phone_norm"] = None
        
    if "amount" in cleaned.columns:
        cleaned["amount_rub"] = cleaned["amount"].apply(norm_amount)
    else:
        cleaned["amount_rub"] = None
        
    if "status" in cleaned.columns:
        cleaned["status_norm"] = cleaned["status"].apply(norm_status)
    else:
        cleaned["status_norm"] = None

    cols = ["visit_date", "client_name", "phone_norm", "vin", "service_name", "amount_rub", "status_norm", "comment"]
    for c in cols:
        if c not in cleaned.columns:
            cleaned[c] = None
            
    result = cleaned[cols].copy()
    return result


def process_logic_df(df):
    if "master" not in df.columns:
        df["master"] = None
    if "comment" not in df.columns:
        df["comment"] = None
    if "vin" not in df.columns:
        df["vin"] = None
    cleaned = clean_data(
        df,
        key_columns=["order_id"],
        columns_for_total_check=["order_id", "row_type", "client"],
    )
    cleaned["amount"] = cleaned["amount"].apply(norm_amount)
    cleaned["date"] = cleaned["date"].apply(norm_date)
    cleaned["phone_norm"] = cleaned["phone"].apply(norm_phone)
    clients = extract_clients(cleaned)
    totals = calc_order_totals(cleaned)
    clients["date"] = clients["date"].apply(norm_date)
    clients["phone_norm"] = clients["phone"].apply(norm_phone)
    result = build_flat_orders(clients, totals)
    return result


def build_unified_table(format_result, logic_result):
    # Итоговый вид как в требуемом "спикере":
    # visit_date, client_name, phone_norm, vin, service_name, amount_rub, status, comment
    result = format_result.copy()
    result = result.rename(columns={"status_norm": "status"})
    result = result[
        ["visit_date", "client_name", "phone_norm", "vin", "service_name", "amount_rub", "status", "comment"]
    ].copy()
    result = remove_full_duplicates(result)
    return result


def process_all_sheets(input_path, output_path):
    print(f"=== Начинаем обработку всех листов из {input_path} ===")
    
    sheets_config = {
        1: ("format", "1_Phones"),
        2: ("format", "2_Amounts"),
        3: ("format", "3_Duplicates"),
        4: ("logic", "4_Orders"),
        5: ("format", "5_Complex"),
    }
    
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        for sheet_idx, (proc_type, sheet_name) in sheets_config.items():
            print(f"\n--- Обработка листа {sheet_idx} ({sheet_name}) ---")
            try:
                df_raw = read_sheet_with_fallback(input_path, sheet_idx, skiprows=2)
                
                if proc_type == "format":
                    df_mapped = map_format_columns(df_raw)
                    df_clean = process_format_df(df_mapped)
                else:
                    df_mapped = map_logic_columns(df_raw)
                    df_clean = process_logic_df(df_mapped)
                    
                df_clean.to_excel(writer, sheet_name=sheet_name, index=False)
                print(f"Успешно! Сохранено строк: {len(df_clean)}")
            except Exception as e:
                print(f"Ошибка при обработке листа {sheet_idx}: {e}")
                
    print(f"\n=== Готово! Результат сохранен в {output_path} ===")


def run_full_pipeline(
    format_input="dirty_format.xlsx",
    format_sheet="raw_export",
    format_skiprows=11,
    format_output="clean_output.xlsx",
    logic_input=None,
    logic_sheet="orders_export",
    logic_skiprows=11,
    logic_output="clean_logic_output.xlsx",
    unified_output="clean_unified_output.xlsx",
):
    print("=== Полный pipeline: форматный кейс ===")
    df_format_raw = read_sheet_with_fallback(format_input, format_sheet, format_skiprows)
    df_format = map_format_columns(df_format_raw)
    format_result = process_format_df(df_format)
    format_result.to_excel(format_output, index=False)
    print(f"Сохранено: {format_output}, строк: {len(format_result)}")

    if not logic_input:
        candidates = sorted(Path(".").glob("*этапа 4*.xlsx"))
        if candidates:
            logic_input = str(candidates[0])
            print(f"\nЛогический файл не задан, найден автоматически: {logic_input}")
        else:
            raise FileNotFoundError(
                "Не найден логический файл. Укажите --logic-input или положите файл с названием, содержащим 'этапа 4'."
            )

    print("\n=== Полный pipeline: логический кейс ===")
    df_logic_raw = read_sheet_with_fallback(logic_input, logic_sheet, logic_skiprows)
    df_logic = map_logic_columns(df_logic_raw)
    logic_result = process_logic_df(df_logic)
    logic_result.to_excel(logic_output, index=False)
    print(f"Сохранено: {logic_output}, строк: {len(logic_result)}")

    unified_result = build_unified_table(format_result, logic_result)
    unified_result.to_excel(unified_output, index=False)
    print(f"Сохранено: {unified_output}, строк: {len(unified_result)}")


def parse_sheet_value(value):
    text = str(value).strip()
    return int(text) if text.isdigit() else value


def run_demo():
    print("=== DEMO: форматный кейс ===")
    format_df = pd.DataFrame(
        {
            "visit_date": ["2026-04-08", "08.04.2026", "ИТОГО", None],
            "client_name": [" Иван ", " Петр ", "Служебно", None],
            "phone": ["+7 (999) 111-22-33", "8-999-000-22-11", "12345", None],
            "vin": ["VIN1", "VIN2", None, None],
            "service_name": ["ТО", "Диагностика", "ИТОГО", None],
            "amount": ["1 250,50 RUB", "900", "500", None],
            "status": ["Завершен", "в работе", "ИТОГО", None],
            "comment": ["ok", "", "", None],
        }
    )
    print("До:")
    print(format_df.to_string(index=False))
    format_result = process_format_df(format_df)
    print("\nПосле:")
    print(format_result.to_string(index=False))

    print("\n=== DEMO: логический кейс ===")
    logic_df = pd.DataFrame(
        {
            "order_id": [101, 101, 101, 102, 102],
            "date": ["2026-04-08", None, None, "09.04.2026", None],
            "client": ["Иван", None, None, "Петр", None],
            "phone": ["79990001122", None, None, "8-999-000-33-44", None],
            "vin": ["VIN101", None, None, "VIN102", None],
            "row_type": ["Клиент", "Работа", "Товар", "Клиент", "Работа"],
            "item_name": ["", "Замена масла", "Фильтр", "", "Диагностика"],
            "qty": [None, 1, 1, None, 1],
            "amount": [0, "2000", "500", 0, "1500"],
            "master": ["Мастер А", None, None, "Мастер Б", None],
            "comment": ["", "", "", "", ""],
        }
    )
    print("До:")
    print(logic_df.to_string(index=False))
    logic_result = process_logic_df(logic_df)
    print("\nПосле:")
    print(logic_result.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true", help="Запуск полного pipeline на Excel-файлах")
    parser.add_argument("--process-all", action="store_true", help="Обработка всех 5 листов из homework_lesson13.xlsx")
    parser.add_argument("--input-file", default="homework_lesson13.xlsx", help="Входной файл для --process-all")
    parser.add_argument("--output-file", default="clean_homework_result.xlsx", help="Выходной файл для --process-all")
    parser.add_argument("--format-input", default="dirty_format.xlsx", help="Excel для форматного кейса")
    parser.add_argument("--format-sheet", default="raw_export", help="Лист форматного кейса")
    parser.add_argument("--format-skiprows", type=int, default=11, help="Сколько строк пропустить в форматном кейсе")
    parser.add_argument("--format-output", default="clean_output.xlsx", help="Выходной файл форматного кейса")
    parser.add_argument("--logic-input", default=None, help="Excel для логического кейса (если не указать, ищется автоматически)")
    parser.add_argument("--logic-sheet", default="orders_export", help="Лист логического кейса")
    parser.add_argument("--logic-skiprows", type=int, default=11, help="Сколько строк пропустить в логическом кейсе")
    parser.add_argument("--logic-output", default="clean_logic_output.xlsx", help="Выходной файл логического кейса")
    parser.add_argument("--unified-output", default="clean_unified_output.xlsx", help="Единый выходной файл (формат + логика)")
    args = parser.parse_args()
    
    if args.process_all:
        process_all_sheets(args.input_file, args.output_file)
    elif args.run:
        run_full_pipeline(
            format_input=args.format_input,
            format_sheet=parse_sheet_value(args.format_sheet),
            format_skiprows=args.format_skiprows,
            format_output=args.format_output,
            logic_input=args.logic_input,
            logic_sheet=parse_sheet_value(args.logic_sheet),
            logic_skiprows=args.logic_skiprows,
            logic_output=args.logic_output,
            unified_output=args.unified_output,
        )
    else:
        run_demo()
