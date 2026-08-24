from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from src.models.calendar_event import CalendarEvent
from src.models.task import Task


class TimeBlock(BaseModel):
    """A contiguous time window (free or busy)."""

    start_time: str   # HH:MM
    end_time: str     # HH:MM
    duration_minutes: int


class PrepWindow(BaseModel):
    """A free-time block large enough for meaningful preparation."""

    start_time: str         # HH:MM
    end_time: str           # HH:MM
    duration_minutes: int
    label: str = ""         # e.g. "Before 09:00 Team standup"


class DeterministicFindings(BaseModel):
    """
    Rule-based analysis of the TomorrowContext.
    Computed deterministically (no LLM) and passed to the AI layer as
    structured input to ground the briefing in verifiable facts.
    """

    # ── Task findings ───────────────────────────────────────────────────────
    overdue_tasks: list[Task] = Field(default_factory=list)
    tasks_due_tomorrow: list[Task] = Field(default_factory=list)
    high_priority_tasks: list[Task] = Field(default_factory=list)
    repeatedly_postponed_tasks: list[Task] = Field(default_factory=list)
    task_completion_rate: Optional[float] = None  # None when no tasks

    # ── Calendar findings ───────────────────────────────────────────────────
    early_morning_events: list[CalendarEvent] = Field(default_factory=list)

    # Each inner list is [event_id_a, event_id_b] — or titles if IDs are absent
    overlapping_event_pairs: list[list[str]] = Field(default_factory=list)
    back_to_back_events: list[list[str]] = Field(default_factory=list)

    # Merged calendar intervals (busy blocks)
    busy_periods: list[TimeBlock] = Field(default_factory=list)

    total_meeting_minutes: int = 0
    long_day: bool = False   # True when ≥ 6 hours of meetings

    # ── Free time ───────────────────────────────────────────────────────────
    # All free blocks ≥ MIN_PREP_WINDOW_MINUTES within the work day
    free_time_blocks: list[TimeBlock] = Field(default_factory=list)
    # Labelled preparation opportunities
    preparation_windows: list[PrepWindow] = Field(default_factory=list)

    # ── Weather findings ────────────────────────────────────────────────────
    has_weather_warning: bool = False
    weather_summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()
