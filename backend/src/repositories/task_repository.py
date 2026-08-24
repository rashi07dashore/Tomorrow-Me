from __future__ import annotations

from abc import abstractmethod
from typing import Optional

from src.models.task import Task, TaskStatus
from src.repositories.base import BaseRepository


class TaskRepository(BaseRepository):
    """Abstract repository for Task persistence."""

    @abstractmethod
    def get(self, task_id: str) -> Optional[Task]: ...

    @abstractmethod
    def save(self, task: Task) -> None: ...  # create or update

    @abstractmethod
    def list_for_user(self, user_id: str) -> list[Task]: ...

    @abstractmethod
    def list_active_for_user(self, user_id: str) -> list[Task]:
        """Return tasks that are not done or cancelled."""
        ...

    @abstractmethod
    def delete(self, task_id: str) -> None: ...


class MockTaskRepository(TaskRepository):
    """In-memory repository for tests."""

    def __init__(self) -> None:
        self._store: dict[str, Task] = {}

    def get(self, task_id: str) -> Optional[Task]:
        return self._store.get(task_id)

    def save(self, task: Task) -> None:
        self._store[task.task_id] = task

    def list_for_user(self, user_id: str) -> list[Task]:
        return [t for t in self._store.values() if t.user_id == user_id]

    def list_active_for_user(self, user_id: str) -> list[Task]:
        return [
            t for t in self._store.values()
            if t.user_id == user_id
            and t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        ]

    def delete(self, task_id: str) -> None:
        self._store.pop(task_id, None)
