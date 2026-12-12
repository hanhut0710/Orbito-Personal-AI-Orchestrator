"""UTC clock helpers for consistent ISO-8601 timestamp storage (ADR-0001)."""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted as ISO-8601 with 'Z' suffix."""
    return utc_now().isoformat().replace("+00:00", "Z")
