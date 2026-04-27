from datetime import datetime


def build_result_filename(platform: str, user_id: str, now: datetime | None = None) -> str:
    """Build unique output filename for normalized workbook."""
    ts = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    safe_platform = str(platform).strip().lower() or "unknown"
    safe_user = str(user_id).strip() or "anonymous"
    return f"clean_{safe_platform}_{safe_user}_{ts}.xlsx"

