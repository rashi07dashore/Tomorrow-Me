"""SQLite-backed MemoryProvider — persists and retrieves agent memories."""
from __future__ import annotations

from src.models.agent_memory import AgentMemory
from src.providers.memory_provider import MemoryProvider
from src.repositories.memory_repository import AgentMemoryRepository


class SQLiteMemoryProvider(MemoryProvider):
    """
    MemoryProvider backed by an AgentMemoryRepository (SQLite in practice).
    Memories written via save_memory() persist across process restarts.
    """

    def __init__(self, repo: AgentMemoryRepository) -> None:
        self._repo = repo

    def get_memories(self, user_id: str) -> list[AgentMemory]:
        return self._repo.list_for_user(user_id, include_expired=False)

    def save_memory(self, memory: AgentMemory) -> None:
        self._repo.save(memory)
