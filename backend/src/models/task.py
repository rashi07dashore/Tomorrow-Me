from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class TaskPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"
    POSTPONED = "postponed"


class Task(BaseModel):
    task_id: str
    user_id: str
    title: str
    description: str = ""
    priority: TaskPriority = TaskPriority.NONE
    status: TaskStatus = TaskStatus.TODO

    # Scheduling — stored as ISO strings to avoid timezone ambiguity in DynamoDB
    due_date: Optional[str] = None      # YYYY-MM-DD
    due_time: Optional[str] = None      # HH:MM (local time)
    timezone: str = "UTC"               # IANA timezone for due_time interpretation

    # Recurrence / deferrals
    postponed_count: int = Field(default=0, ge=0)

    # Source integration
    source: str = "manual"              # e.g. "todoist", "notion", "manual"
    external_id: str = ""               # ID in the source system

    tags: list[str] = Field(default_factory=list)

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        # Expect YYYY-MM-DD
        from datetime import date
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError(f"due_date must be YYYY-MM-DD, got {v!r}") from exc
        return v

    @field_validator("due_time")
    @classmethod
    def validate_due_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        parts = v.split(":")
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            raise ValueError(f"due_time must be HH:MM, got {v!r}")
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError(f"due_time out of range: {v!r}")
        return v

    def is_overdue(self, reference_date: Optional[str] = None) -> bool:
        if self.due_date is None or self.status in (TaskStatus.DONE, TaskStatus.CANCELLED):
            return False
        from datetime import date
        ref = date.fromisoformat(reference_date) if reference_date else date.today()
        return date.fromisoformat(self.due_date) < ref

    def is_due_on(self, target_date: str) -> bool:
        return self.due_date == target_date

    def to_dynamo(self) -> dict[str, Any]:
        data = self.model_dump()
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        if self.completed_at:
            data["completed_at"] = self.completed_at.isoformat()
        return data

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> Task:
        return cls.model_validate(item)
