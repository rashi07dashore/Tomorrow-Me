from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from src.models._compat import StrEnum
from src.models.ai_result import AIReasoningResult
from src.models.briefing import Briefing
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings


class AgentRunStage(StrEnum):
    OBSERVE = "observe"
    ANALYSE = "analyse"
    REASON = "reason"
    GENERATE = "generate"
    REFLECT = "reflect"
    COMPLETE = "complete"
    FAILED = "failed"


class AgentRunResult(BaseModel):
    """
    Captures the full output of one agent execution cycle.
    Stages populated depend on enable_reasoning flag:
      - False (default): context + findings only
      - True: context + findings + ai_result + briefing
    """

    run_id: str
    user_id: str
    briefing_date: str   # YYYY-MM-DD — when the run was triggered
    target_date: str     # YYYY-MM-DD — the day being briefed about

    stage: AgentRunStage = AgentRunStage.COMPLETE

    context: TomorrowContext
    findings: DeterministicFindings

    # Populated when enable_reasoning=True
    ai_result: Optional[AIReasoningResult] = None
    briefing: Optional[Briefing] = None

    run_at: datetime = Field(default_factory=datetime.utcnow)
    duration_ms: int = 0

    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()
