"""
Structured JSON output schema returned by the Bedrock reasoning step.

The model is instructed to always return JSON matching this schema.
Pydantic validates the response; on failure the service falls back to
deterministic content derived from DeterministicFindings.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class AIBriefingOutput(BaseModel):
    """
    The structured evening briefing produced by the AI reasoning step.
    Every field has a clear, constrained meaning so the model can't drift.
    """

    # One compelling sentence that captures the most important thing about tomorrow
    headline: str

    # 2–4 specific, actionable priorities for the day
    top_priorities: list[str] = Field(default_factory=list, min_length=1, max_length=4)

    # 1–3 concrete actions to take before bed to prepare
    prepare_tonight: list[str] = Field(default_factory=list, max_length=5)

    # 0–3 risks, conflicts, or stress points to be aware of
    watch_out_for: list[str] = Field(default_factory=list, max_length=3)

    # Weather impact sentence. Empty string if weather is unremarkable.
    weather_notes: str = ""

    # Single most important piece of advice for tomorrow
    main_recommendation: str

    # Model's self-assessed confidence in the output quality (0.0–1.0)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)

    @field_validator("headline", "main_recommendation")
    @classmethod
    def _not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Field must not be empty")
        return v.strip()

    @field_validator("top_priorities", "prepare_tonight", "watch_out_for")
    @classmethod
    def _strip_items(cls, items: list[str]) -> list[str]:
        return [i.strip() for i in items if i.strip()]

    def to_markdown(self) -> str:
        """Render the structured output as a Markdown briefing."""
        lines = [f"# {self.headline}", ""]
        if self.top_priorities:
            lines += ["## Top Priorities", ""]
            lines += [f"- {p}" for p in self.top_priorities]
            lines.append("")
        if self.prepare_tonight:
            lines += ["## Prepare Tonight", ""]
            lines += [f"- {a}" for a in self.prepare_tonight]
            lines.append("")
        if self.watch_out_for:
            lines += ["## Watch Out For", ""]
            lines += [f"- {w}" for w in self.watch_out_for]
            lines.append("")
        if self.weather_notes:
            lines += ["## Weather", "", self.weather_notes, ""]
        lines += ["---", f"*{self.main_recommendation}*"]
        return "\n".join(lines)
