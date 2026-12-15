"""UTC and timezone-aware calendar clock helpers (ADR-0001 & ADR-0005)."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted as ISO-8601 with 'Z' suffix."""
    return utc_now().isoformat().replace("+00:00", "Z")


def local_today_iso(timezone_name: str | None = None) -> str:
    """Return today's calendar date (`YYYY-MM-DD`) in the requested IANA timezone.

    Falls back to UTC if the configured timezone name is empty or invalid.
    """
    tz_label = (timezone_name or "").strip() or "UTC"
    try:
        tz = ZoneInfo(tz_label)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date().isoformat()
