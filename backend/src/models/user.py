from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class NotificationChannel(StrEnum):
    EMAIL = "email"
    PUSH = "push"
    NONE = "none"


class UserPreferences(BaseModel):
    timezone: str = "UTC"          # IANA timezone string, e.g. "America/New_York"
    briefing_time: str = "20:00"   # HH:MM local time to generate the evening briefing
    sections_enabled: list[str] = Field(
        default_factory=lambda: ["calendar", "tasks", "weather", "news"]
    )
    language: str = "en"
    notification_channel: NotificationChannel = NotificationChannel.EMAIL

    @field_validator("briefing_time")
    @classmethod
    def _validate_hhmm(cls, v: str) -> str:
        parts = v.split(":")
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            raise ValueError(f"briefing_time must be HH:MM, got {v!r}")
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError(f"briefing_time out of range: {v!r}")
        return v

    @field_validator("timezone")
    @classmethod
    def _timezone_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("timezone must not be empty")
        return v


class User(BaseModel):
    user_id: str
    email: str
    name: str = ""
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> User:
        return cls.model_validate(item)
