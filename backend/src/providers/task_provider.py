"""Task data provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta

from src.models.task import Task, TaskPriority, TaskStatus


class TaskProvider(ABC):
    @abstractmethod
    def get_tasks(self, user_id: str) -> list[Task]: ...


class MockTaskProvider(TaskProvider):
    """
    Returns a realistic mix of tasks covering all detection scenarios:
    - overdue
    - due tomorrow
    - repeatedly postponed
    - high priority
    - in-progress
    - done (for completion-rate calculation)
    """

    def get_tasks(self, user_id: str) -> list[Task]:
        today = date.today()
        tomorrow = today + timedelta(days=1)
        two_days_ago = today - timedelta(days=2)
        one_week_ago = today - timedelta(days=7)
        next_week = today + timedelta(days=7)

        return [
            # ── Overdue + high priority ───────────────────────────────────────
            Task(
                task_id="task-001",
                user_id=user_id,
                title="Prepare Q3 stakeholder report",
                description="Compile metrics from all teams and draft the executive summary.",
                priority=TaskPriority.HIGH,
                status=TaskStatus.TODO,
                due_date=two_days_ago.isoformat(),
                source="notion",
                tags=["reporting", "quarterly"],
            ),
            # ── Overdue (older) ───────────────────────────────────────────────
            Task(
                task_id="task-002",
                user_id=user_id,
                title="Update API documentation",
                description="Document the new /briefings endpoint.",
                priority=TaskPriority.MEDIUM,
                status=TaskStatus.TODO,
                due_date=one_week_ago.isoformat(),
                source="notion",
                tags=["documentation"],
            ),
            # ── Due tomorrow, high priority ───────────────────────────────────
            Task(
                task_id="task-003",
                user_id=user_id,
                title="Schedule team retrospective",
                description="Find a time slot and send calendar invite for the sprint retro.",
                priority=TaskPriority.HIGH,
                status=TaskStatus.TODO,
                due_date=tomorrow.isoformat(),
                source="todoist",
                tags=["team", "process"],
            ),
            # ── Due tomorrow, medium priority ────────────────────────────────
            Task(
                task_id="task-004",
                user_id=user_id,
                title="Review open pull requests",
                description="Review and merge or comment on the 3 open PRs in the backend repo.",
                priority=TaskPriority.MEDIUM,
                status=TaskStatus.TODO,
                due_date=tomorrow.isoformat(),
                source="github",
                tags=["code-review", "backend"],
            ),
            # ── Repeatedly postponed ─────────────────────────────────────────
            Task(
                task_id="task-005",
                user_id=user_id,
                title="Update project roadmap slides",
                description="Refresh the roadmap deck with Q4 initiatives.",
                priority=TaskPriority.MEDIUM,
                status=TaskStatus.POSTPONED,
                due_date=tomorrow.isoformat(),
                postponed_count=4,
                source="notion",
                tags=["planning"],
            ),
            # ── Repeatedly postponed (lower count but still >= 3) ─────────────
            Task(
                task_id="task-006",
                user_id=user_id,
                title="Clean up local dev environment",
                description="Remove unused Docker images, prune branches.",
                priority=TaskPriority.LOW,
                status=TaskStatus.POSTPONED,
                postponed_count=3,
                source="manual",
                tags=["maintenance"],
            ),
            # ── Future task (not due yet) ─────────────────────────────────────
            Task(
                task_id="task-007",
                user_id=user_id,
                title="Send weekly engineering newsletter",
                description="Summarise team progress and share learnings.",
                priority=TaskPriority.LOW,
                status=TaskStatus.TODO,
                due_date=next_week.isoformat(),
                source="manual",
                tags=["communication"],
            ),
            # ── Done task (contributes to completion rate) ────────────────────
            Task(
                task_id="task-008",
                user_id=user_id,
                title="Write unit tests for auth module",
                priority=TaskPriority.HIGH,
                status=TaskStatus.DONE,
                completed_at=datetime.utcnow(),
                source="jira",
                tags=["testing", "backend"],
            ),
            # ── In-progress task ──────────────────────────────────────────────
            Task(
                task_id="task-009",
                user_id=user_id,
                title="Implement briefing generation service",
                priority=TaskPriority.HIGH,
                status=TaskStatus.IN_PROGRESS,
                due_date=tomorrow.isoformat(),
                source="jira",
                tags=["backend", "feature"],
            ),
        ]
