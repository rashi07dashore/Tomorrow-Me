"""Tests for the AgentMemory domain model."""
from datetime import datetime, timedelta

import pytest

from src.models.agent_memory import AgentMemory, AgentMemoryType


def _memory(**kwargs) -> AgentMemory:
    defaults = dict(
        memory_id="m1",
        user_id="u1",
        memory_type=AgentMemoryType.PREFERENCE,
        content="User prefers short, bullet-point briefings.",
    )
    defaults.update(kwargs)
    return AgentMemory(**defaults)


def test_defaults():
    m = _memory()
    assert m.relevance_score == 1.0
    assert m.reinforcement_count == 1
    assert m.expires_at is None


def test_empty_content_rejected():
    with pytest.raises(Exception):
        _memory(content="   ")


def test_content_is_stripped():
    m = _memory(content="  some content  ")
    assert m.content == "some content"


def test_relevance_score_out_of_range():
    with pytest.raises(Exception):
        _memory(relevance_score=1.5)


def test_not_expired_without_expiry():
    m = _memory()
    assert m.is_expired() is False


def test_expired_when_past_expiry():
    past = datetime(2020, 1, 1)
    m = _memory(expires_at=past)
    assert m.is_expired() is True


def test_not_expired_before_expiry():
    future = datetime(2099, 12, 31)
    m = _memory(expires_at=future)
    assert m.is_expired() is False


def test_memory_types():
    for t in AgentMemoryType:
        m = _memory(memory_type=t)
        assert m.memory_type == t


def test_dynamo_roundtrip():
    m = _memory(
        memory_type=AgentMemoryType.PATTERN,
        relevance_score=0.8,
        reinforcement_count=3,
        metadata={"source_briefing_id": "b1"},
    )
    item = m.to_dynamo()
    restored = AgentMemory.from_dynamo(item)
    assert restored.memory_id == "m1"
    assert restored.relevance_score == 0.8
    assert restored.reinforcement_count == 3
    assert restored.metadata["source_briefing_id"] == "b1"
