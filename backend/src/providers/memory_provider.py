"""Agent memory provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from src.models.agent_memory import AgentMemory, AgentMemoryType


class MemoryProvider(ABC):
    @abstractmethod
    def get_memories(self, user_id: str) -> list[AgentMemory]: ...

    @abstractmethod
    def save_memory(self, memory: AgentMemory) -> None: ...


class MockMemoryProvider(MemoryProvider):
    """In-memory store, pre-seeded with realistic sample memories."""

    def __init__(self) -> None:
        self._store: dict[str, list[AgentMemory]] = {}

    def get_memories(self, user_id: str) -> list[AgentMemory]:
        if user_id not in self._store:
            return self._seed(user_id)
        return [m for m in self._store[user_id] if not m.is_expired()]

    def save_memory(self, memory: AgentMemory) -> None:
        self._store.setdefault(memory.user_id, []).append(memory)

    def _seed(self, user_id: str) -> list[AgentMemory]:
        now = datetime.utcnow()
        memories = [
            AgentMemory(
                memory_id="mem-001",
                user_id=user_id,
                memory_type=AgentMemoryType.PREFERENCE,
                content=(
                    "User prefers concise bullet-point summaries over long paragraphs. "
                    "Keep each section under 5 bullets."
                ),
                relevance_score=0.95,
                reinforcement_count=5,
                created_at=now - timedelta(days=30),
                updated_at=now - timedelta(days=2),
            ),
            AgentMemory(
                memory_id="mem-002",
                user_id=user_id,
                memory_type=AgentMemoryType.PATTERN,
                content=(
                    "User frequently skips the weather section in briefings unless "
                    "precipitation is forecast (>20% chance) or there is an alert."
                ),
                relevance_score=0.80,
                reinforcement_count=3,
                created_at=now - timedelta(days=14),
                updated_at=now - timedelta(days=1),
            ),
            AgentMemory(
                memory_id="mem-003",
                user_id=user_id,
                memory_type=AgentMemoryType.CONTEXT,
                content=(
                    "User is preparing a client demo this week. "
                    "Prioritise demo-related tasks and flag any scheduling conflicts."
                ),
                relevance_score=1.0,
                reinforcement_count=1,
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(days=2),
                expires_at=now + timedelta(days=5),
            ),
            AgentMemory(
                memory_id="mem-004",
                user_id=user_id,
                memory_type=AgentMemoryType.FEEDBACK,
                content=(
                    "User gave 5-star feedback when the briefing highlighted back-to-back "
                    "meetings and suggested preparation windows."
                ),
                relevance_score=0.75,
                reinforcement_count=2,
                created_at=now - timedelta(days=7),
                updated_at=now - timedelta(days=7),
            ),
        ]
        self._store[user_id] = memories
        return memories
