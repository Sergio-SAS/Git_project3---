import shutil
import tempfile
from pathlib import Path


class RequestTempStorage:
    """Temporary directory for single bot request lifecycle."""

    def __init__(self, prefix: str = "bot_req_") -> None:
        self.prefix = prefix
        self.base_path: Path | None = None

    def __enter__(self) -> "RequestTempStorage":
        self.base_path = Path(tempfile.mkdtemp(prefix=self.prefix))
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.cleanup()

    def path(self, filename: str) -> Path:
        if self.base_path is None:
            raise RuntimeError("Temporary storage is not initialized.")
        return self.base_path / filename

    def cleanup(self) -> None:
        if self.base_path and self.base_path.exists():
            shutil.rmtree(self.base_path, ignore_errors=True)

