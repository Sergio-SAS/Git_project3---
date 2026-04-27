from pathlib import Path


class InputFileValidationError(ValueError):
    """Raised when user-provided file is invalid."""


def validate_input_xlsx(input_path: str | Path) -> Path:
    """Validate uploaded file before processing."""
    path = Path(input_path)

    if path.suffix.lower() != ".xlsx":
        raise InputFileValidationError(
            "Поддерживаются только файлы формата .xlsx. "
            "Пожалуйста, отправьте Excel-файл с расширением .xlsx."
        )

    if not path.exists() or not path.is_file():
        raise InputFileValidationError("Файл не найден или недоступен для чтения.")

    if path.stat().st_size == 0:
        raise InputFileValidationError("Файл пустой. Загрузите непустой .xlsx файл.")

    return path

