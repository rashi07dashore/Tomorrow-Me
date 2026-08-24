from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class FeedbackCategory(StrEnum):
    TOO_LONG = "too_long"
    TOO_SHORT = "too_short"
    WRONG_INFO = "wrong_info"
    MISSING_INFO = "missing_info"
    WRONG_TONE = "wrong_tone"
    NOT_RELEVANT = "not_relevant"
    OTHER = "other"


class Feedback(BaseModel):
    """User feedback on a generated briefing."""

    feedback_id: str
    briefing_id: str
    user_id: str

    # Numeric rating 1–5 (1 = poor, 5 = excellent)
    rating: int = Field(ge=1, le=5)

    # Optional free-text comment
    comment: str = ""

    # Structured boolean signals
    was_accurate: Optional[bool] = None    # Was the information correct?
    was_useful: Optional[bool] = None      # Did it help the user prepare?
    was_well_timed: Optional[bool] = None  # Was the delivery time appropriate?

    # Which aspects were problematic
    categories: list[FeedbackCategory] = Field(default_factory=list)

    created_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("comment")
    @classmethod
    def _strip_comment(cls, v: str) -> str:
        return v.strip()

    @property
    def is_positive(self) -> bool:
        return self.rating >= 4

    @property
    def is_negative(self) -> bool:
        return self.rating <= 2

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["created_at"] = self.created_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> Feedback:
        return cls.model_validate(item)
