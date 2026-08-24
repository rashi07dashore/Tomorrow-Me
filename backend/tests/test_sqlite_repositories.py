"""
Tests for SQLite repository implementations.
Each test gets a fresh in-memory or temp-file database.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from src.models.agent_memory import AgentMemory, AgentMemoryType
from src.models.briefing import Briefing, BriefingStatus
from src.models.feedback import Feedback, FeedbackCategory
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.user import User, UserPreferences
import os
import tempfile

from src.repositories.sqlite.briefing_repository import SQLiteBriefingRepository
from src.repositories.sqlite.feedback_repository import SQLiteFeedbackRepository
from src.repositories.sqlite.memory_repository import SQLiteAgentMemoryRepository
from src.repositories.sqlite.task_repository import SQLiteTaskRepository
from src.repositories.sqlite.user_repository import SQLiteUserRepository


def _tmp_db() -> str:
    """Create an isolated temporary SQLite file and return its path."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return path


# ─────────────────────────────────────────────────────────────────────────────
# User repository
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteUserRepository:
    def setup_method(self):
        self._db = _tmp_db()
        self.repo = SQLiteUserRepository(self._db)

    def teardown_method(self):
        os.unlink(self._db)

    def test_save_and_get(self):
        user = User(user_id="u1", email="alice@example.com", name="Alice")
        self.repo.save(user)
        result = self.repo.get("u1")
        assert result is not None
        assert result.email == "alice@example.com"
        assert result.name == "Alice"

    def test_get_missing_returns_none(self):
        assert self.repo.get("nonexistent") is None

    def test_update_on_conflict(self):
        user = User(user_id="u1", email="alice@example.com")
        self.repo.save(user)
        updated = user.model_copy(update={"name": "Alice Updated"})
        self.repo.save(updated)
        result = self.repo.get("u1")
        assert result is not None
        assert result.name == "Alice Updated"

    def test_preferences_roundtrip(self):
        prefs = UserPreferences(timezone="Asia/Tokyo", briefing_time="21:00")
        user = User(user_id="u1", email="a@b.com", preferences=prefs)
        self.repo.save(user)
        result = self.repo.get("u1")
        assert result is not None
        assert result.preferences.timezone == "Asia/Tokyo"
        assert result.preferences.briefing_time == "21:00"

    def test_active_flag_persisted(self):
        user = User(user_id="u2", email="b@b.com", active=False)
        self.repo.save(user)
        result = self.repo.get("u2")
        assert result is not None
        assert result.active is False


# ─────────────────────────────────────────────────────────────────────────────
# Task repository
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteTaskRepository:
    def setup_method(self):
        self._db = _tmp_db()
        self.repo = SQLiteTaskRepository(self._db)

    def teardown_method(self):
        os.unlink(self._db)

    def _task(self, task_id="t1", **kwargs) -> Task:
        return Task(task_id=task_id, user_id="u1", title="Write tests", **kwargs)

    def test_save_and_get(self):
        task = self._task()
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.title == "Write tests"

    def test_get_missing_returns_none(self):
        assert self.repo.get("nonexistent") is None

    def test_list_for_user(self):
        self.repo.save(self._task("t1"))
        self.repo.save(self._task("t2"))
        self.repo.save(Task(task_id="t3", user_id="u2", title="Other"))
        results = self.repo.list_for_user("u1")
        assert len(results) == 2

    def test_update_on_save(self):
        task = self._task()
        self.repo.save(task)
        updated = task.model_copy(update={"title": "Updated title", "priority": TaskPriority.HIGH})
        self.repo.save(updated)
        result = self.repo.get("t1")
        assert result is not None
        assert result.title == "Updated title"
        assert result.priority == TaskPriority.HIGH

    def test_delete(self):
        self.repo.save(self._task())
        self.repo.delete("t1")
        assert self.repo.get("t1") is None

    def test_mark_complete(self):
        task = self._task()
        self.repo.save(task)
        done = task.model_copy(
            update={"status": TaskStatus.DONE, "completed_at": datetime.utcnow()}
        )
        self.repo.save(done)
        result = self.repo.get("t1")
        assert result is not None
        assert result.status == TaskStatus.DONE
        assert result.completed_at is not None

    def test_list_active_excludes_done(self):
        self.repo.save(self._task("t1", status=TaskStatus.TODO))
        self.repo.save(self._task("t2", status=TaskStatus.DONE))
        self.repo.save(self._task("t3", status=TaskStatus.CANCELLED))
        active = self.repo.list_active_for_user("u1")
        ids = {t.task_id for t in active}
        assert "t1" in ids
        assert "t2" not in ids
        assert "t3" not in ids

    def test_due_date_persisted(self):
        task = self._task(due_date="2026-09-01")
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.due_date == "2026-09-01"

    def test_priority_persisted(self):
        task = self._task(priority=TaskPriority.HIGH)
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.priority == TaskPriority.HIGH

    def test_postponed_count_persisted(self):
        task = self._task(postponed_count=3)
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.postponed_count == 3

    def test_tags_persisted(self):
        task = self._task(tags=["work", "urgent"])
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.tags == ["work", "urgent"]

    def test_created_at_updated_at_persisted(self):
        task = self._task()
        self.repo.save(task)
        result = self.repo.get("t1")
        assert result is not None
        assert result.created_at is not None
        assert result.updated_at is not None


# ─────────────────────────────────────────────────────────────────────────────
# Briefing repository
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteBriefingRepository:
    def setup_method(self):
        self._db = _tmp_db()
        self.repo = SQLiteBriefingRepository(self._db)

    def teardown_method(self):
        os.unlink(self._db)

    def _briefing(self, briefing_id="b1", **kwargs) -> Briefing:
        return Briefing(
            briefing_id=briefing_id,
            user_id="u1",
            briefing_date="2026-08-24",
            target_date="2026-08-25",
            **kwargs,
        )

    def test_save_and_get(self):
        b = self._briefing()
        self.repo.save(b)
        result = self.repo.get("b1")
        assert result is not None
        assert result.user_id == "u1"
        assert result.status == BriefingStatus.PENDING

    def test_update_status(self):
        b = self._briefing()
        self.repo.save(b)
        updated = b.model_copy(update={"status": BriefingStatus.READY, "summary": "Done!"})
        self.repo.save(updated)
        result = self.repo.get("b1")
        assert result is not None
        assert result.status == BriefingStatus.READY
        assert result.summary == "Done!"

    def test_list_for_user(self):
        self.repo.save(self._briefing("b1"))
        self.repo.save(self._briefing("b2"))
        self.repo.save(
            Briefing(briefing_id="b3", user_id="u2",
                     briefing_date="2026-08-24", target_date="2026-08-25")
        )
        results = self.repo.list_for_user("u1")
        assert len(results) == 2

    def test_get_missing_returns_none(self):
        assert self.repo.get("nonexistent") is None


# ─────────────────────────────────────────────────────────────────────────────
# AgentMemory repository
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteAgentMemoryRepository:
    def setup_method(self):
        self._db = _tmp_db()
        self.repo = SQLiteAgentMemoryRepository(self._db)

    def teardown_method(self):
        os.unlink(self._db)

    def _memory(self, memory_id="m1", **kwargs) -> AgentMemory:
        return AgentMemory(
            memory_id=memory_id,
            user_id="u1",
            memory_type=kwargs.pop("memory_type", AgentMemoryType.PREFERENCE),
            content=kwargs.pop("content", "User likes bullet points."),
            **kwargs,
        )

    def test_save_and_get(self):
        m = self._memory()
        self.repo.save(m)
        result = self.repo.get("m1")
        assert result is not None
        assert result.content == "User likes bullet points."

    def test_list_for_user(self):
        self.repo.save(self._memory("m1"))
        self.repo.save(self._memory("m2", memory_type=AgentMemoryType.PATTERN))
        results = self.repo.list_for_user("u1")
        assert len(results) == 2

    def test_expired_memory_excluded(self):
        past = datetime.utcnow() - timedelta(days=1)
        self.repo.save(self._memory("m1", expires_at=past))
        results = self.repo.list_for_user("u1", include_expired=False)
        assert len(results) == 0

    def test_expired_memory_included_when_requested(self):
        past = datetime.utcnow() - timedelta(days=1)
        self.repo.save(self._memory("m1", expires_at=past))
        results = self.repo.list_for_user("u1", include_expired=True)
        assert len(results) == 1

    def test_non_expired_memory_included(self):
        future = datetime.utcnow() + timedelta(days=30)
        self.repo.save(self._memory("m1", expires_at=future))
        results = self.repo.list_for_user("u1", include_expired=False)
        assert len(results) == 1

    def test_delete(self):
        self.repo.save(self._memory())
        self.repo.delete("m1")
        assert self.repo.get("m1") is None

    def test_update_on_conflict(self):
        m = self._memory()
        self.repo.save(m)
        updated = m.model_copy(
            update={"content": "Updated content", "relevance_score": 0.5}
        )
        self.repo.save(updated)
        result = self.repo.get("m1")
        assert result is not None
        assert result.content == "Updated content"
        assert result.relevance_score == 0.5

    def test_metadata_roundtrip(self):
        m = self._memory(metadata={"source_briefing": "b1", "count": 3})
        self.repo.save(m)
        result = self.repo.get("m1")
        assert result is not None
        assert result.metadata["source_briefing"] == "b1"
        assert result.metadata["count"] == 3


# ─────────────────────────────────────────────────────────────────────────────
# Feedback repository
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteFeedbackRepository:
    def setup_method(self):
        self._db = _tmp_db()
        self.repo = SQLiteFeedbackRepository(self._db)

    def teardown_method(self):
        os.unlink(self._db)

    def _feedback(self, feedback_id="f1", **kwargs) -> Feedback:
        return Feedback(
            feedback_id=feedback_id,
            briefing_id=kwargs.pop("briefing_id", "b1"),
            user_id=kwargs.pop("user_id", "u1"),
            rating=kwargs.pop("rating", 4),
            **kwargs,
        )

    def test_save_and_get(self):
        f = self._feedback()
        self.repo.save(f)
        result = self.repo.get("f1")
        assert result is not None
        assert result.rating == 4

    def test_list_for_user(self):
        self.repo.save(self._feedback("f1"))
        self.repo.save(self._feedback("f2", rating=3))
        self.repo.save(
            Feedback(feedback_id="f3", briefing_id="b1", user_id="u2", rating=5)
        )
        results = self.repo.list_for_user("u1")
        assert len(results) == 2

    def test_list_for_briefing(self):
        self.repo.save(self._feedback("f1", rating=5))
        self.repo.save(
            Feedback(feedback_id="f2", briefing_id="b2", user_id="u1", rating=3)
        )
        results = self.repo.list_for_briefing("b1")
        assert len(results) == 1
        assert results[0].feedback_id == "f1"

    def test_boolean_fields_persisted(self):
        f = self._feedback(was_accurate=True, was_useful=False, was_well_timed=True)
        self.repo.save(f)
        result = self.repo.get("f1")
        assert result is not None
        assert result.was_accurate is True
        assert result.was_useful is False
        assert result.was_well_timed is True

    def test_none_boolean_stays_none(self):
        f = self._feedback()
        self.repo.save(f)
        result = self.repo.get("f1")
        assert result is not None
        assert result.was_accurate is None

    def test_categories_persisted(self):
        f = self._feedback(
            categories=[FeedbackCategory.TOO_LONG, FeedbackCategory.WRONG_INFO]
        )
        self.repo.save(f)
        result = self.repo.get("f1")
        assert result is not None
        assert FeedbackCategory.TOO_LONG in result.categories
        assert FeedbackCategory.WRONG_INFO in result.categories

    def test_comment_persisted(self):
        f = self._feedback(comment="Great briefing!")
        self.repo.save(f)
        result = self.repo.get("f1")
        assert result is not None
        assert result.comment == "Great briefing!"


# ─────────────────────────────────────────────────────────────────────────────
# Auto-creation of the database
# ─────────────────────────────────────────────────────────────────────────────

def test_database_created_automatically_on_first_use(tmp_path):
    db_file = tmp_path / "new_database.db"
    assert not db_file.exists()
    # Instantiating a repository should create the file
    repo = SQLiteTaskRepository(str(db_file))
    assert db_file.exists()
