"""SQLite-backed TaskProvider — reads persisted tasks from the local database."""
from __future__ import annotations

from datetime import date

from src.models.task import Task
from src.providers.task_provider import TaskProvider
from src.repositories.task_repository import TaskRepository


class SQLiteTaskProvider(TaskProvider):
    """
    TaskProvider backed by a TaskRepository (SQLite in practice).
    Returns all tasks for the user so the analysis engine can see
    every status and compute completion rate.
    """

    def __init__(self, repo: TaskRepository) -> None:
        self._repo = repo

    def get_tasks(self, user_id: str) -> list[Task]:
        return self._repo.list_for_user(user_id)
