"""User / preferences provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from src.models.user import NotificationChannel, User, UserPreferences


class UserProvider(ABC):
    @abstractmethod
    def get_user(self, user_id: str) -> User: ...


class MockUserProvider(UserProvider):
    """
    Returns a realistic sample user with fully populated preferences.
    The same user is returned regardless of user_id (single-user local dev).
    """

    _USER = User(
        user_id="local-user-001",
        email="alice.chen@example.com",
        name="Alice Chen",
        active=True,
        preferences=UserPreferences(
            timezone="Asia/Tokyo",
            briefing_time="21:00",
            sections_enabled=["calendar", "tasks", "weather", "news"],
            language="en",
            notification_channel=NotificationChannel.EMAIL,
        ),
    )

    def get_user(self, user_id: str) -> User:
        # Return the sample user with the requested user_id so IDs stay consistent
        return self._USER.model_copy(update={"user_id": user_id})
