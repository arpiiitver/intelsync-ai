"""How long a researched value can be trusted before it needs checking again."""

import enum
from datetime import UTC, datetime, timedelta

from app.config import get_settings

# People move more often than sectors do.
_DAYS = {
    "email": 60, "phone": 90, "title": 60, "status": 90, "growth_signal": 90, "address": 180,
    "description": 180, "offering": 180, "positioning": 180, "primary_sector": 365,
    "founded_year": 3650, "registration_number": 3650, "legal_name": 365,
}  # fmt: skip


class Freshness(enum.StrEnum):
    NEVER = "never"  # not researched yet
    FRESH = "fresh"
    DUE = "due"  # waiting for its next check
    STALE = "stale"  # long overdue; do not rely on it


def days_for(field: str) -> int:
    return _DAYS.get(field, 180)


def is_outdated(field: str, checked_at: datetime) -> bool:
    return datetime.now(UTC) - checked_at > timedelta(days=days_for(field))


def company_freshness(last_enriched_at: datetime | None) -> Freshness:
    if last_enriched_at is None:
        return Freshness.NEVER
    due = timedelta(days=get_settings().recheck_days)
    age = datetime.now(UTC) - last_enriched_at
    return Freshness.FRESH if age < due else Freshness.DUE if age < due * 2 else Freshness.STALE
