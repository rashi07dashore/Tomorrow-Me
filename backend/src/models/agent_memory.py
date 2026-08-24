from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class AgentMemoryType(StrEnum):
    PREFERENCE = "preference"   # Inferred user preference (e.g. prefers short summaries)
    PATTERN = "pattern"         # Observed behavioural pattern (e.g. always skips weather)
    FEEDBACK = "feedback"       # Derived from explicit user feedback
    CONTEXT = "context"         # One-off contextual note (e.g. "user on holiday this week")


class AgentMemory(BaseModel):
    """
    A piece of persistent knowledge the agent has learned about the user.
    Stored per-user and injected into future briefing prompts.
    """

    memory_id: str
    user_id: str
    memory_type: AgentMemoryType
    content: str                              # Natural-language statement of the memory
    metadata: dict[str, Any] = Field(default_factory=dict)

    relevance_score: float = Field(default=1.0, ge=0.0, le=1.0)
    # How many times this memory has been reinforced
    reinforcement_count: int = Field(default=1, ge=1)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    # None means never expires
    expires_at: Optional[datetime] = None

    @field_validator("content")
    @classmethod
    def _content_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("AgentMemory content must not be empty")
        return v.strip()

    def is_expired(self, as_of: Optional[datetime] = None) -> bool:
        if self.expires_at is None:
            return False
        reference = as_of or datetime.utcnow()
        return self.expires_at < reference

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        if self.expires_at:
            data["expires_at"] = self.expires_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> AgentMemory:
        return cls.model_validate(item)
