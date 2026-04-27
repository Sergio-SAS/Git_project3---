import logging
import shutil
from pathlib import Path

from task_05_full_pipeline import process_all_sheets

from services.file_naming import build_result_filename
from services.temp_storage import RequestTempStorage
from services.validators import validate_input_xlsx

logger = logging.getLogger(__name__)


def normalize_uploaded_file(input_path: str | Path, platform: str, user_id: str) -> tuple[bytes, str]:
    """
    Run full normalization pipeline from single, reusable backend entrypoint.

    Returns:
        tuple[bytes, str]: result bytes and output filename.
    """
    src = validate_input_xlsx(input_path)
    output_filename = build_result_filename(platform=platform, user_id=user_id)

    with RequestTempStorage(prefix=f"{platform}_") as storage:
        local_input = storage.path(src.name)
        local_output = storage.path(output_filename)
        shutil.copy2(src, local_input)

        logger.info(
            "Normalize start",
            extra={
                "platform": platform,
                "user_id": str(user_id),
                "source_file": src.name,
            },
        )
        process_all_sheets(str(local_input), str(local_output))
        logger.info(
            "Normalize done",
            extra={
                "platform": platform,
                "user_id": str(user_id),
                "result_filename": output_filename,
            },
        )

        result_bytes = local_output.read_bytes()
        return result_bytes, output_filename

