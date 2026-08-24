from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class BriefingStatus(StrEnum):
    PENDING = "pending"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"


class BriefingSection(BaseModel):
    title: str
    content: str
    source: str = ""          # e.g. "calendar", "weather", "tasks", "ai"
    metadata: dict[str, Any] = Field(default_factory=dict)


class Briefing(BaseModel):
    briefing_id: str
    user_id: str

    # briefing_date: the calendar date (YYYY-MM-DD) on which this briefing was generated
    briefing_date: str
    # target_date: the calendar date being briefed about (typically tomorrow)
    target_date: str

    status: BriefingStatus = BriefingStatus.PENDING
    sections: list[BriefingSection] = Field(default_factory=list)
    summary: str = ""

    # Provenance
    model_id: str = ""        # Bedrock model ID used for generation
    prompt_tokens: int = 0
    completion_tokens: int = 0
    generation_duration_ms: Optional[int] = None  # Wall-clock ms for the AI call

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    error: str = ""

    # Linked feedback — set after user rates the briefing
    feedback_id: Optional[str] = None

    @field_validator("briefing_date", "target_date")
    @classmethod
    def _validate_date(cls, v: str) -> str:
        from datetime import date
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError(f"Expected YYYY-MM-DD, got {v!r}") from exc
        return v

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> Briefing:
        return cls.model_validate(item)
