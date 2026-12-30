from datetime import datetime, timezone
from app import db


def utc_now():
    """Return current naive UTC datetime for MariaDB DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    """Shared created_at and updated_at timestamp columns."""

    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )
