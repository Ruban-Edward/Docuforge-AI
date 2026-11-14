from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _assume_utc(value: datetime) -> datetime:
    # All timestamps are stored in UTC, but SQLite drops the offset. Without it,
    # browsers would read "2026-11-15T10:30:00" as local time.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UTCDateTime = Annotated[datetime, AfterValidator(_assume_utc)]
