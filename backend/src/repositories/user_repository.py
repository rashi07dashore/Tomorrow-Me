from __future__ import annotations

from abc import abstractmethod

import boto3

from src.config import get_settings
from src.models.user import User
from src.repositories.base import BaseRepository
from src.utils.logger import get_logger

logger = get_logger(__name__)


class UserRepository(BaseRepository):
    @abstractmethod
    def get(self, user_id: str) -> User | None: ...

    @abstractmethod
    def save(self, user: User) -> None: ...


class DynamoUserRepository(UserRepository):
    def __init__(self) -> None:
        settings = get_settings()
        kwargs: dict = {"region_name": settings.aws_region}
        if settings.dynamodb_endpoint_url:
            kwargs["endpoint_url"] = settings.dynamodb_endpoint_url
        self._table = boto3.resource("dynamodb", **kwargs).Table(settings.users_table)

    def get(self, user_id: str) -> User | None:
        response = self._table.get_item(Key={"user_id": user_id})
        item = response.get("Item")
        return User.from_dynamo(item) if item else None

    def save(self, user: User) -> None:
        self._table.put_item(Item=user.to_dynamo())


class MockUserRepository(UserRepository):
    """In-memory repository for local development and tests."""

    def __init__(self) -> None:
        self._store: dict[str, User] = {}

    def get(self, user_id: str) -> User | None:
        return self._store.get(user_id)

    def save(self, user: User) -> None:
        self._store[user.user_id] = user
