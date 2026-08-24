from __future__ import annotations

from abc import abstractmethod
from datetime import datetime
from typing import Optional

from src.models.agent_memory import AgentMemory
from src.repositories.base import BaseRepository


class AgentMemoryRepository(BaseRepository):
    """Abstract repository for AgentMemory persistence."""

    @abstractmethod
    def get(self, memory_id: str) -> Optional[AgentMemory]: ...

    @abstractmethod
    def save(self, memory: AgentMemory) -> None: ...  # create or update

    @abstractmethod
    def list_for_user(
        self,
        user_id: str,
        include_expired: bool = False,
    ) -> list[AgentMemory]: ...

    @abstractmethod
    def delete(self, memory_id: str) -> None: ...


class MockAgentMemoryRepository(AgentMemoryRepository):
    """In-memory repository for tests."""

    def __init__(self) -> None:
        self._store: dict[str, AgentMemory] = {}

    def get(self, memory_id: str) -> Optional[AgentMemory]:
        return self._store.get(memory_id)

    def save(self, memory: AgentMemory) -> None:
        self._store[memory.memory_id] = memory

    def list_for_user(
        self,
        user_id: str,
        include_expired: bool = False,
    ) -> list[AgentMemory]:
        now = datetime.utcnow()
        return [
            m for m in self._store.values()
            if m.user_id == user_id
            and (include_expired or not m.is_expired(now))
        ]

    def delete(self, memory_id: str) -> None:
        self._store.pop(memory_id, None)
