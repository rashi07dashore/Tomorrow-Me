"""Request and response schemas for the Tomorrow Me REST API."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from src.models.task import TaskPriority, TaskStatus


# ── Task schemas ──────────────────────────────────────────────────────────────

class CreateTaskRequest(BaseModel):
    title: str
    description: str = ""
    priority: TaskPriority = TaskPriority.NONE
    due_date: Optional[str] = None      # YYYY-MM-DD
    due_time: Optional[str] = None      # HH:MM
    tags: list[str] = Field(default_factory=list)
    user_id: str = "local-user-001"


class UpdateTaskRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    due_date: Optional[str] = None
    due_time: Optional[str] = None
    tags: Optional[list[str]] = None


class TaskResponse(BaseModel):
    task_id: str
    user_id: str
    title: str
    description: str
    priority: str
    status: str
    due_date: Optional[str]
    due_time: Optional[str]
    postponed_count: int
    tags: list[str]
    created_at: str
    updated_at: str
    completed_at: Optional[str]


# ── Feedback schemas ──────────────────────────────────────────────────────────

class CreateFeedbackRequest(BaseModel):
    briefing_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = ""
    was_accurate: Optional[bool] = None
    was_useful: Optional[bool] = None
    was_well_timed: Optional[bool] = None
    categories: list[str] = Field(default_factory=list)
    user_id: str = "local-user-001"


# ── Briefing schemas ──────────────────────────────────────────────────────────

class BriefingResponse(BaseModel):
    briefing_id: str
    briefing_date: str
    target_date: str
    status: str
    summary: str
    sections: list[dict[str, Any]]
    model_id: str
    prompt_tokens: int
    completion_tokens: int
    created_at: str


# ── Agent run schemas ─────────────────────────────────────────────────────────

class RunAgentRequest(BaseModel):
    user_id: str = "local-user-001"
    target_date: Optional[str] = None   # YYYY-MM-DD; defaults to tomorrow
    enable_reasoning: bool = False      # True = call Bedrock


class RunAgentResponse(BaseModel):
    run_id: str
    user_id: str
    briefing_date: str
    target_date: str
    stage: str
    duration_ms: int
    findings_summary: dict[str, Any]
    briefing: Optional[dict[str, Any]] = None
    error: str = ""


# ── Settings schemas ──────────────────────────────────────────────────────────

class SettingsResponse(BaseModel):
    """Sanitised settings — never exposes secrets or credentials."""
    environment: str
    calendar_provider: str
    task_provider: str
    memory_provider: str
    weather_provider: str
    weather_location: str
    bedrock_provider: str
    bedrock_model_id: str
    aws_region: str


class UpdateSettingsRequest(BaseModel):
    """Only non-sensitive, runtime-adjustable settings."""
    weather_location: Optional[str] = None
    weather_provider: Optional[str] = None
    calendar_provider: Optional[str] = None
    task_provider: Optional[str] = None
    memory_provider: Optional[str] = None


# ── Shared response helpers ───────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error: str
    detail: str = ""
