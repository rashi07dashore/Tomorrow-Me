from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings
from src.models._compat import StrEnum


class AgentRunStage(StrEnum):
    OBSERVE = "observe"
    ANALYSE = "analyse"
    COMPLETE = "complete"
    FAILED = "failed"


class AgentRunResult(BaseModel):
    """
    Captures the full output of one agent execution cycle.
    Phase 4: contains context + deterministic findings.
    Phase 5+: will also carry AIReasoningResult and Briefing.
    """

    run_id: str
    user_id: str
    briefing_date: str   # YYYY-MM-DD — when the run was triggered
    target_date: str     # YYYY-MM-DD — the day being briefed about

    stage: AgentRunStage = AgentRunStage.COMPLETE

    context: TomorrowContext
    findings: DeterministicFindings

    run_at: datetime = Field(default_factory=datetime.utcnow)
    duration_ms: int = 0

    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()
