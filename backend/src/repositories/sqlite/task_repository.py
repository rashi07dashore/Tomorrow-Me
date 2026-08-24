from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from src.models.task import Task, TaskPriority, TaskStatus
from src.repositories.sqlite.db import get_connection, init_db
from src.repositories.task_repository import TaskRepository
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteTaskRepository(TaskRepository):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        init_db(db_path)

    def get(self, task_id: str) -> Optional[Task]:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
        return self._row_to_task(row) if row else None

    def save(self, task: Task) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    task_id, user_id, title, description, priority, status,
                    due_date, due_time, timezone, postponed_count,
                    source, external_id, tags, created_at, updated_at, completed_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(task_id) DO UPDATE SET
                    title           = excluded.title,
                    description     = excluded.description,
                    priority        = excluded.priority,
                    status          = excluded.status,
                    due_date        = excluded.due_date,
                    due_time        = excluded.due_time,
                    timezone        = excluded.timezone,
                    postponed_count = excluded.postponed_count,
                    source          = excluded.source,
                    external_id     = excluded.external_id,
                    tags            = excluded.tags,
                    updated_at      = excluded.updated_at,
                    completed_at    = excluded.completed_at
                """,
                (
                    task.task_id,
                    task.user_id,
                    task.title,
                    task.description,
                    task.priority.value,
                    task.status.value,
                    task.due_date,
                    task.due_time,
                    task.timezone,
                    task.postponed_count,
                    task.source,
                    task.external_id,
                    json.dumps(task.tags),
                    task.created_at.isoformat(),
                    task.updated_at.isoformat(),
                    task.completed_at.isoformat() if task.completed_at else None,
                ),
            )

    def list_for_user(self, user_id: str) -> list[Task]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def list_active_for_user(self, user_id: str) -> list[Task]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                WHERE user_id = ?
                  AND status NOT IN ('done', 'cancelled')
                ORDER BY due_date ASC NULLS LAST, priority DESC, created_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [self._row_to_task(r) for r in rows]

    def delete(self, task_id: str) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))

    @staticmethod
    def _row_to_task(row) -> Task:
        return Task.model_validate(
            {
                "task_id": row["task_id"],
                "user_id": row["user_id"],
                "title": row["title"],
                "description": row["description"],
                "priority": row["priority"],
                "status": row["status"],
                "due_date": row["due_date"],
                "due_time": row["due_time"],
                "timezone": row["timezone"],
                "postponed_count": row["postponed_count"],
                "source": row["source"],
                "external_id": row["external_id"],
                "tags": json.loads(row["tags"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "completed_at": row["completed_at"],
            }
        )
