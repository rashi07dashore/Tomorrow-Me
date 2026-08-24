from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models.bedrock_output import AIBriefingOutput
from src.models.briefing import BriefingSection


class AIReasoningResult(BaseModel):
    """
    The full output of one Bedrock reasoning invocation.
    Wraps the raw response with structured output, provenance, and quality metadata.
    """

    briefing_id: str
    model_id: str  # Bedrock model ID used, e.g. "anthropic.claude-3-5-sonnet-..."

    # Structured output validated against AIBriefingOutput schema.
    # None only when used_fallback is True and fallback also failed (should not happen).
    output: Optional[AIBriefingOutput] = None

    # Rendered Markdown briefing derived from output.to_markdown()
    summary: str = ""

    # Legacy sections list (kept for backward compat with BriefingAgent)
    sections: list[BriefingSection] = Field(default_factory=list)

    # Quality / provenance
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)

    # Retry tracking
    retry_count: int = Field(default=0, ge=0, le=2)  # 0 = first attempt succeeded
    used_fallback: bool = False  # True when deterministic fallback was used

    # Raw Bedrock response (for debugging; never logged at INFO level)
    raw_response: str = ""

    # Optional chain-of-thought trace
    reasoning_notes: str = ""

    generated_at: datetime = Field(default_factory=datetime.utcnow)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["generated_at"] = self.generated_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> AIReasoningResult:
        return cls.model_validate(item)
