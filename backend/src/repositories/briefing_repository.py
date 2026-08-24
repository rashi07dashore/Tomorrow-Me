from __future__ import annotations

from abc import abstractmethod

import boto3

from src.config import get_settings
from src.models.briefing import Briefing
from src.repositories.base import BaseRepository
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BriefingRepository(BaseRepository):
    @abstractmethod
    def get(self, briefing_id: str) -> Briefing | None: ...

    @abstractmethod
    def save(self, briefing: Briefing) -> None: ...

    @abstractmethod
    def list_for_user(self, user_id: str, limit: int = 10) -> list[Briefing]: ...


class DynamoBriefingRepository(BriefingRepository):
    def __init__(self) -> None:
        settings = get_settings()
        kwargs: dict = {"region_name": settings.aws_region}
        if settings.dynamodb_endpoint_url:
            kwargs["endpoint_url"] = settings.dynamodb_endpoint_url
        self._table = boto3.resource("dynamodb", **kwargs).Table(settings.briefings_table)

    def get(self, briefing_id: str) -> Briefing | None:
        response = self._table.get_item(Key={"briefing_id": briefing_id})
        item = response.get("Item")
        return Briefing.from_dynamo(item) if item else None

    def save(self, briefing: Briefing) -> None:
        self._table.put_item(Item=briefing.to_dynamo())

    def list_for_user(self, user_id: str, limit: int = 10) -> list[Briefing]:
        # Stub — requires a GSI on user_id in the real table
        return []


class MockBriefingRepository(BriefingRepository):
    """In-memory repository for local development and tests."""

    def __init__(self) -> None:
        self._store: dict[str, Briefing] = {}

    def get(self, briefing_id: str) -> Briefing | None:
        return self._store.get(briefing_id)

    def save(self, briefing: Briefing) -> None:
        self._store[briefing.briefing_id] = briefing

    def list_for_user(self, user_id: str, limit: int = 10) -> list[Briefing]:
        return [b for b in self._store.values() if b.user_id == user_id][:limit]
