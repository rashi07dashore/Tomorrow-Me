from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class CalendarEvent(BaseModel):
    """A single calendar event, timezone-aware."""

    event_id: str = ""
    user_id: str = ""
    title: str
    # Stored as ISO 8601 strings; include offset when available (e.g. "2026-08-24T09:00:00+09:00")
    start_time: str          # ISO datetime string
    end_time: str            # ISO datetime string
    timezone: str = "UTC"   # IANA timezone of the event
    location: str = ""
    description: str = ""
    is_all_day: bool = False
    attendees: list[str] = Field(default_factory=list)
    is_recurring: bool = False
    recurrence_rule: str = ""   # iCal RRULE string if recurring
    source: str = "manual"       # e.g. "google_calendar", "outlook", "manual"
    external_id: str = ""

    @field_validator("start_time", "end_time")
    @classmethod
    def _validate_iso_datetime(cls, v: str) -> str:
        # Python 3.9's fromisoformat() does not accept the 'Z' suffix (fixed in 3.11).
        # Normalise 'Z' → '+00:00' so the model works on all supported runtimes.
        normalised = v[:-1] + "+00:00" if v.endswith("Z") else v
        try:
            datetime.fromisoformat(normalised)
        except ValueError as exc:
            raise ValueError(f"Expected ISO datetime string, got {v!r}") from exc
        return normalised  # store the normalised form

    @property
    def start_datetime(self) -> datetime:
        return datetime.fromisoformat(self.start_time)

    @property
    def end_datetime(self) -> datetime:
        return datetime.fromisoformat(self.end_time)

    @property
    def duration_minutes(self) -> int:
        delta = self.end_datetime - self.start_datetime
        return int(delta.total_seconds() // 60)

    def to_dynamo(self) -> dict[str, Any]:
        return self.model_dump()

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> CalendarEvent:
        return cls.model_validate(item)
