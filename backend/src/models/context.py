from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models.agent_memory import AgentMemory
from src.models.calendar_event import CalendarEvent
from src.models.task import Task
from src.models.user import User
from src.models.weather import Weather


class TomorrowContext(BaseModel):
    """
    All context the agent needs to generate a briefing for a single user.
    Assembled by the orchestration layer before the agent runs.
    """

    user: User
    timezone: str  # Resolved from user.preferences.timezone

    # briefing_date: the calendar date on which the briefing is being generated (today)
    briefing_date: str   # YYYY-MM-DD
    # target_date: the calendar date being briefed about (tomorrow)
    target_date: str     # YYYY-MM-DD

    tasks: list[Task] = Field(default_factory=list)
    calendar_events: list[CalendarEvent] = Field(default_factory=list)
    weather: Optional[Weather] = None
    agent_memory: list[AgentMemory] = Field(default_factory=list)

    assembled_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("briefing_date", "target_date")
    @classmethod
    def _validate_date(cls, v: str) -> str:
        from datetime import date
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError(f"Expected YYYY-MM-DD, got {v!r}") from exc
        return v

    @property
    def overdue_tasks(self) -> list[Task]:
        return [t for t in self.tasks if t.is_overdue(self.briefing_date)]

    @property
    def tasks_due_tomorrow(self) -> list[Task]:
        return [t for t in self.tasks if t.is_due_on(self.target_date)]

    @property
    def high_priority_tasks(self) -> list[Task]:
        from src.models.task import TaskPriority, TaskStatus
        return [
            t for t in self.tasks
            if t.priority == TaskPriority.HIGH
            and t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        ]

    @property
    def repeatedly_postponed_tasks(self) -> list[Task]:
        """Tasks deferred 3 or more times — worth surfacing to the user."""
        return [t for t in self.tasks if t.postponed_count >= 3]

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()
