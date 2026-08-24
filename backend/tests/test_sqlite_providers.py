"""
Tests for SQLite-backed providers (SQLiteTaskProvider, SQLiteMemoryProvider)
and provider-selection factories.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from src.models.agent_memory import AgentMemory, AgentMemoryType
from src.models.task import Task, TaskPriority, TaskStatus
import os
import tempfile

from src.providers.sqlite_memory_provider import SQLiteMemoryProvider
from src.providers.sqlite_task_provider import SQLiteTaskProvider
from src.repositories.sqlite.memory_repository import SQLiteAgentMemoryRepository
from src.repositories.sqlite.task_repository import SQLiteTaskRepository

USER = "u1"


def _tmp_db() -> str:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return path


# ─────────────────────────────────────────────────────────────────────────────
# SQLiteTaskProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteTaskProvider:
    def setup_method(self):
        self._db = _tmp_db()
        repo = SQLiteTaskRepository(self._db)
        self.repo = repo
        self.provider = SQLiteTaskProvider(repo)

    def teardown_method(self):
        os.unlink(self._db)

    def _save(self, task_id, **kwargs) -> Task:
        t = Task(task_id=task_id, user_id=USER, title="T", **kwargs)
        self.repo.save(t)
        return t

    def test_returns_empty_when_no_tasks(self):
        tasks = self.provider.get_tasks(USER)
        assert tasks == []

    def test_returns_persisted_tasks(self):
        self._save("t1")
        self._save("t2")
        tasks = self.provider.get_tasks(USER)
        assert len(tasks) == 2

    def test_returns_all_statuses_for_engine(self):
        # Analysis engine needs all tasks to calculate completion rate
        self._save("t1", status=TaskStatus.TODO)
        self._save("t2", status=TaskStatus.DONE)
        self._save("t3", status=TaskStatus.CANCELLED)
        tasks = self.provider.get_tasks(USER)
        statuses = {t.status for t in tasks}
        assert TaskStatus.TODO in statuses
        assert TaskStatus.DONE in statuses
        assert TaskStatus.CANCELLED in statuses

    def test_only_returns_tasks_for_user(self):
        self._save("t1")
        Task(task_id="t2", user_id="other", title="X")
        tasks = self.provider.get_tasks(USER)
        assert all(t.user_id == USER for t in tasks)

    def test_overdue_tasks_surfaced_by_engine(self):
        from src.services.analysis_engine import AnalysisEngine
        from src.models.context import TomorrowContext
        from src.models.user import User
        from datetime import date

        yesterday = (date.today().replace(day=date.today().day - 1)).isoformat()
        self._save("t1", due_date=yesterday, priority=TaskPriority.HIGH)

        tasks = self.provider.get_tasks(USER)
        ctx = TomorrowContext(
            user=User(user_id=USER, email="x@x.com"),
            timezone="UTC",
            briefing_date=date.today().isoformat(),
            target_date=(date.today()).isoformat(),
            tasks=tasks,
        )
        findings = AnalysisEngine().analyse(ctx)
        assert len(findings.overdue_tasks) >= 1


# ─────────────────────────────────────────────────────────────────────────────
# SQLiteMemoryProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestSQLiteMemoryProvider:
    def setup_method(self):
        self._db = _tmp_db()
        repo = SQLiteAgentMemoryRepository(self._db)
        self.repo = repo
        self.provider = SQLiteMemoryProvider(repo)

    def teardown_method(self):
        os.unlink(self._db)

    def _memory(self, memory_id="m1", **kwargs) -> AgentMemory:
        return AgentMemory(
            memory_id=memory_id,
            user_id=USER,
            memory_type=kwargs.pop("memory_type", AgentMemoryType.PREFERENCE),
            content=kwargs.pop("content", "Likes bullet points."),
            **kwargs,
        )

    def test_returns_empty_for_new_user(self):
        memories = self.provider.get_memories(USER)
        assert memories == []

    def test_save_and_retrieve(self):
        m = self._memory()
        self.provider.save_memory(m)
        memories = self.provider.get_memories(USER)
        assert len(memories) == 1
        assert memories[0].memory_id == "m1"

    def test_memory_persists_across_provider_instances(self):
        # Use a temp file database to verify persistence across objects
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name
        try:
            repo1 = SQLiteAgentMemoryRepository(db_path)
            p1 = SQLiteMemoryProvider(repo1)
            p1.save_memory(self._memory())

            repo2 = SQLiteAgentMemoryRepository(db_path)
            p2 = SQLiteMemoryProvider(repo2)
            memories = p2.get_memories(USER)
            assert len(memories) == 1
        finally:
            os.unlink(db_path)

    def test_expired_memories_not_returned(self):
        past = datetime.utcnow() - timedelta(hours=1)
        self.provider.save_memory(self._memory(expires_at=past))
        memories = self.provider.get_memories(USER)
        assert len(memories) == 0

    def test_multiple_memory_types(self):
        self.provider.save_memory(self._memory("m1", memory_type=AgentMemoryType.PREFERENCE))
        self.provider.save_memory(self._memory("m2", memory_type=AgentMemoryType.PATTERN))
        self.provider.save_memory(self._memory("m3", memory_type=AgentMemoryType.CONTEXT))
        memories = self.provider.get_memories(USER)
        assert len(memories) == 3


# ─────────────────────────────────────────────────────────────────────────────
# Provider selection (from settings)
# ─────────────────────────────────────────────────────────────────────────────

class TestProviderSelection:
    def test_mock_task_provider_by_default(self):
        from src.providers.task_provider import MockTaskProvider
        from src.config import get_settings
        assert get_settings().task_provider == "mock"
        # default env is "mock" (set in conftest)

    def test_mock_memory_provider_by_default(self):
        from src.config import get_settings
        assert get_settings().memory_provider == "mock"

    def test_mock_weather_provider_by_default(self):
        from src.config import get_settings
        assert get_settings().weather_provider == "mock"

    def test_sqlite_task_provider_selected_when_configured(self, monkeypatch, tmp_path):
        db = str(tmp_path / "test.db")
        monkeypatch.setenv("TASK_PROVIDER", "sqlite")
        monkeypatch.setenv("DATABASE_PATH", db)
        from src.config import get_settings
        get_settings.cache_clear()
        s = get_settings()
        assert s.task_provider == "sqlite"
        assert s.database_path == db

    def test_sqlite_memory_provider_selected_when_configured(self, monkeypatch, tmp_path):
        db = str(tmp_path / "test.db")
        monkeypatch.setenv("MEMORY_PROVIDER", "sqlite")
        monkeypatch.setenv("DATABASE_PATH", db)
        from src.config import get_settings
        get_settings.cache_clear()
        s = get_settings()
        assert s.memory_provider == "sqlite"

    def test_database_path_configurable(self, monkeypatch):
        monkeypatch.setenv("DATABASE_PATH", "/tmp/custom.db")
        from src.config import get_settings
        get_settings.cache_clear()
        assert get_settings().database_path == "/tmp/custom.db"
