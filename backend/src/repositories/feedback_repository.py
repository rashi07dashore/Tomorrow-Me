from __future__ import annotations

from abc import abstractmethod
from typing import Optional

from src.models.feedback import Feedback
from src.repositories.base import BaseRepository


class FeedbackRepository(BaseRepository):
    """Abstract repository for Feedback persistence."""

    @abstractmethod
    def get(self, feedback_id: str) -> Optional[Feedback]: ...

    @abstractmethod
    def save(self, feedback: Feedback) -> None: ...

    @abstractmethod
    def list_for_user(self, user_id: str, limit: int = 20) -> list[Feedback]: ...

    @abstractmethod
    def list_for_briefing(self, briefing_id: str) -> list[Feedback]: ...


class MockFeedbackRepository(FeedbackRepository):
    """In-memory repository for tests."""

    def __init__(self) -> None:
        self._store: dict[str, Feedback] = {}

    def get(self, feedback_id: str) -> Optional[Feedback]:
        return self._store.get(feedback_id)

    def save(self, feedback: Feedback) -> None:
        self._store[feedback.feedback_id] = feedback

    def list_for_user(self, user_id: str, limit: int = 20) -> list[Feedback]:
        return [f for f in self._store.values() if f.user_id == user_id][:limit]

    def list_for_briefing(self, briefing_id: str) -> list[Feedback]:
        return [f for f in self._store.values() if f.briefing_id == briefing_id]
