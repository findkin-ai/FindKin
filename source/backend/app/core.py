import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

env = os.getenv("APP_ENV", "development")
if env not in ("development", "test", "production"):
    raise RuntimeError("Invalid APP_ENV.")
root = Path(os.getenv("PRIVATE_DIR", "private")).resolve()
root.mkdir(mode=0o700, parents=True, exist_ok=True)
origin = os.getenv("APP_BASE_URL", "http://localhost:3000")
mode = os.getenv("REVIEW_MODE", "manual")
if mode not in ("manual", "authorized_test", "operational"):
    raise RuntimeError("Invalid REVIEW_MODE.")
research_enabled = mode == "authorized_test" or env == "test" and mode == "manual"
public_manual = (env == "production" and mode == "manual"
                 and os.getenv("FINDKIN_PUBLIC_MANUAL", "").lower() == "true")
admin_portal = (env == "production" and mode == "manual"
                and os.getenv("FINDKIN_ADMIN_PORTAL", "").lower() == "true")



database = os.getenv("DATABASE_URL", f"sqlite:///{root / 'local.db'}")
max_bytes = min(20_000_000, int(os.getenv("UPLOAD_MAX_BYTES", "20000000")))
source_days = int(os.getenv("SOURCE_DAYS", "0"))
retention_days = int(os.getenv("RETENTION_DAYS", "0"))
if not (0 <= source_days <= 30 and 0 <= retention_days <= 365):
    raise RuntimeError("Review retention settings")


if env == "production":
    from urllib.parse import urlsplit
    url = urlsplit(origin)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or origin != "https://" + url.netloc or url.hostname in {"localhost", "127.0.0.1", "::1"}):
        raise RuntimeError("APP_BASE_URL must be the exact public HTTPS origin.")
    if (not database.startswith("postgresql+psycopg://") or not os.getenv("PRIVATE_DIR")
            or not Path(os.environ["PRIVATE_DIR"]).is_absolute()
            or research_enabled or mode != "manual" or source_days
            or os.getenv("FINDKIN_CONTACT_MODE") != "external"):
        raise RuntimeError("Production requires private database/storage, unique keys, external delivery, and manual review mode.")
    if mode == "operational" and (os.getenv("FINDKIN_VECTOR_BACKEND") != "pgvector" or
            not os.getenv("FINDKIN_MATCH_THRESHOLD") or not os.getenv("FINDKIN_CALIBRATION_REF","").strip()):
        raise RuntimeError("Configure pgvector, a calibrated threshold and its evaluation reference.")


def utc_instant(value):
    """Preserve the instant returned by PostgreSQL. SQLite drops the UTC offset."""
    if value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def now():
    return datetime.now(timezone.utc)


def uid():
    return str(uuid4())


class Problem(Exception):
    def __init__(self, code, message, status=422):
        self.code, self.message, self.status = code, message, status
        super().__init__(code)


def require(condition, code="FORBIDDEN", message="Access denied.", status=403):
    if not condition:
        raise Problem(code, message, status)


def valid(condition, message, code="INVALID_INPUT"):
    require(condition, code, message, 422)


def exists(item):
    require(item is not None, "NOT_FOUND", "Record unavailable.", 404)
    return item
