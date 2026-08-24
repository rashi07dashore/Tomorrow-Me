"""
Tests for provider interfaces and mock implementations.
Verifies both the abstract contract and the richness of mock data.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.models.agent_memory import AgentMemory, AgentMemoryType
from src.models.calendar_event import CalendarEvent
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.user import User
from src.models.weather import Weather
from src.providers.calendar_provider import CalendarProvider, MockCalendarProvider
from src.providers.memory_provider import MemoryProvider, MockMemoryProvider
from src.providers.task_provider import MockTaskProvider, TaskProvider
from src.providers.user_provider import MockUserProvider, UserProvider
from src.providers.weather_provider import MockWeatherProvider, WeatherProvider

TARGET = date(2026, 8, 24)
USER_ID = "test-user-001"


# ─────────────────────────────────────────────────────────────────────────────
# Provider interface compliance
# ─────────────────────────────────────────────────────────────────────────────

class TestProviderInterfaces:
    """ABC enforcement — direct instantiation of abstract classes must fail."""

    def test_calendar_provider_is_abstract(self):
        with pytest.raises(TypeError):
            CalendarProvider()  # type: ignore[abstract]

    def test_task_provider_is_abstract(self):
        with pytest.raises(TypeError):
            TaskProvider()  # type: ignore[abstract]

    def test_weather_provider_is_abstract(self):
        with pytest.raises(TypeError):
            WeatherProvider()  # type: ignore[abstract]

    def test_user_provider_is_abstract(self):
        with pytest.raises(TypeError):
            UserProvider()  # type: ignore[abstract]

    def test_memory_provider_is_abstract(self):
        with pytest.raises(TypeError):
            MemoryProvider()  # type: ignore[abstract]


# ─────────────────────────────────────────────────────────────────────────────
# CalendarProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestMockCalendarProvider:
    def setup_method(self):
        self.p = MockCalendarProvider()

    def test_returns_list_of_calendar_events(self):
        events = self.p.get_events(USER_ID, TARGET)
        assert isinstance(events, list)
        assert len(events) > 0
        assert all(isinstance(e, CalendarEvent) for e in events)

    def test_events_are_on_target_date(self):
        events = self.p.get_events(USER_ID, TARGET)
        for e in events:
            assert e.start_time.startswith(TARGET.isoformat()), (
                f"Event '{e.title}' start_time {e.start_time!r} not on target date"
            )

    def test_at_least_one_busy_period(self):
        """There must be events close enough together to form a busy period."""
        from src.services.analysis_engine import AnalysisEngine
        events = self.p.get_events(USER_ID, TARGET)
        engine = AnalysisEngine()
        sorted_events = sorted(events, key=engine._event_start)
        busy = engine._merge_to_busy_periods(sorted_events)
        assert len(busy) >= 1

    def test_has_back_to_back_events(self):
        from src.services.analysis_engine import AnalysisEngine
        events = self.p.get_events(USER_ID, TARGET)
        engine = AnalysisEngine()
        sorted_events = sorted(events, key=engine._event_start)
        btb = engine._find_back_to_back(sorted_events)
        assert len(btb) >= 1, "MockCalendarProvider must include at least one back-to-back pair"

    def test_events_have_valid_ids(self):
        events = self.p.get_events(USER_ID, TARGET)
        for e in events:
            assert e.event_id, f"Event '{e.title}' has no event_id"

    def test_events_use_correct_user_id(self):
        events = self.p.get_events(USER_ID, TARGET)
        for e in events:
            assert e.user_id == USER_ID

    def test_several_events_returned(self):
        events = self.p.get_events(USER_ID, TARGET)
        assert len(events) >= 3, "MockCalendarProvider should return several events"

    def test_different_dates_produce_events_on_that_date(self):
        other = date(2026, 9, 1)
        events = self.p.get_events(USER_ID, other)
        for e in events:
            assert e.start_time.startswith(other.isoformat())


# ─────────────────────────────────────────────────────────────────────────────
# TaskProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestMockTaskProvider:
    def setup_method(self):
        self.p = MockTaskProvider()
        self.today = date.today()
        self.tomorrow = self.today + timedelta(days=1)

    def test_returns_list_of_tasks(self):
        tasks = self.p.get_tasks(USER_ID)
        assert isinstance(tasks, list)
        assert len(tasks) > 0
        assert all(isinstance(t, Task) for t in tasks)

    def test_has_overdue_task(self):
        tasks = self.p.get_tasks(USER_ID)
        overdue = [
            t for t in tasks
            if t.due_date and t.due_date < self.today.isoformat()
            and t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        ]
        assert len(overdue) >= 1, "MockTaskProvider must include at least one overdue task"

    def test_has_task_due_tomorrow(self):
        tasks = self.p.get_tasks(USER_ID)
        due_tmrw = [t for t in tasks if t.due_date == self.tomorrow.isoformat()]
        assert len(due_tmrw) >= 1, "MockTaskProvider must include at least one task due tomorrow"

    def test_has_repeatedly_postponed_task(self):
        tasks = self.p.get_tasks(USER_ID)
        postponed = [t for t in tasks if t.postponed_count >= 3]
        assert len(postponed) >= 1, "MockTaskProvider must include at least one repeatedly postponed task"

    def test_has_high_priority_task(self):
        tasks = self.p.get_tasks(USER_ID)
        high = [t for t in tasks if t.priority == TaskPriority.HIGH]
        assert len(high) >= 1, "MockTaskProvider must include at least one HIGH priority task"

    def test_has_done_task_for_completion_rate(self):
        tasks = self.p.get_tasks(USER_ID)
        done = [t for t in tasks if t.status == TaskStatus.DONE]
        assert len(done) >= 1, "MockTaskProvider must include at least one DONE task"

    def test_all_tasks_have_ids(self):
        tasks = self.p.get_tasks(USER_ID)
        for t in tasks:
            assert t.task_id, f"Task '{t.title}' has no task_id"

    def test_all_tasks_belong_to_user(self):
        tasks = self.p.get_tasks(USER_ID)
        for t in tasks:
            assert t.user_id == USER_ID


# ─────────────────────────────────────────────────────────────────────────────
# WeatherProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestMockWeatherProvider:
    def setup_method(self):
        self.p = MockWeatherProvider()

    def test_returns_weather_object(self):
        w = self.p.get_forecast("UTC", TARGET)
        assert isinstance(w, Weather)

    def test_weather_date_matches_target(self):
        w = self.p.get_forecast("UTC", TARGET)
        assert w.date == TARGET.isoformat()

    def test_timezone_stored(self):
        w = self.p.get_forecast("Asia/Tokyo", TARGET)
        assert w.timezone == "Asia/Tokyo"

    def test_has_realistic_temperatures(self):
        w = self.p.get_forecast("UTC", TARGET)
        assert w.temperature_high > w.temperature_low
        assert -20 <= w.temperature_low <= 50
        assert -20 <= w.temperature_high <= 50

    def test_precipitation_chance_in_range(self):
        w = self.p.get_forecast("UTC", TARGET)
        assert 0.0 <= w.precipitation_chance <= 1.0

    def test_has_sunrise_and_sunset(self):
        w = self.p.get_forecast("UTC", TARGET)
        assert w.sunrise is not None
        assert w.sunset is not None


# ─────────────────────────────────────────────────────────────────────────────
# UserProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestMockUserProvider:
    def setup_method(self):
        self.p = MockUserProvider()

    def test_returns_user_object(self):
        u = self.p.get_user(USER_ID)
        assert isinstance(u, User)

    def test_user_id_matches_requested(self):
        u = self.p.get_user(USER_ID)
        assert u.user_id == USER_ID

    def test_user_has_preferences(self):
        u = self.p.get_user(USER_ID)
        assert u.preferences is not None
        assert u.preferences.timezone != ""
        assert u.preferences.briefing_time != ""

    def test_user_is_active(self):
        u = self.p.get_user(USER_ID)
        assert u.active is True

    def test_user_has_email(self):
        u = self.p.get_user(USER_ID)
        assert "@" in u.email

    def test_different_user_ids_return_consistent_prefs(self):
        u1 = self.p.get_user("user-a")
        u2 = self.p.get_user("user-b")
        # Both users should share the same preferences (single user local dev)
        assert u1.preferences.timezone == u2.preferences.timezone


# ─────────────────────────────────────────────────────────────────────────────
# MemoryProvider
# ─────────────────────────────────────────────────────────────────────────────

class TestMockMemoryProvider:
    def setup_method(self):
        self.p = MockMemoryProvider()

    def test_returns_list_of_memories(self):
        memories = self.p.get_memories(USER_ID)
        assert isinstance(memories, list)
        assert len(memories) > 0
        assert all(isinstance(m, AgentMemory) for m in memories)

    def test_has_preference_memory(self):
        memories = self.p.get_memories(USER_ID)
        types = {m.memory_type for m in memories}
        assert AgentMemoryType.PREFERENCE in types

    def test_has_pattern_memory(self):
        memories = self.p.get_memories(USER_ID)
        types = {m.memory_type for m in memories}
        assert AgentMemoryType.PATTERN in types

    def test_has_context_memory(self):
        memories = self.p.get_memories(USER_ID)
        types = {m.memory_type for m in memories}
        assert AgentMemoryType.CONTEXT in types

    def test_memories_belong_to_user(self):
        memories = self.p.get_memories(USER_ID)
        for m in memories:
            assert m.user_id == USER_ID

    def test_memories_have_content(self):
        memories = self.p.get_memories(USER_ID)
        for m in memories:
            assert m.content.strip() != ""

    def test_expired_memories_not_returned(self):
        from datetime import datetime
        p = MockMemoryProvider()
        # Seed an expired memory
        from src.utils.ids import new_id
        expired_mem = AgentMemory(
            memory_id=new_id(),
            user_id=USER_ID,
            memory_type=AgentMemoryType.CONTEXT,
            content="This memory has expired.",
            expires_at=datetime(2020, 1, 1),
        )
        p.save_memory(expired_mem)
        # get_memories returns seeded + saved; expired one should be filtered
        # Force re-fetch to include the saved expired memory
        p._store[USER_ID].append(expired_mem)
        memories = p.get_memories(USER_ID)
        ids = {m.memory_id for m in memories}
        assert expired_mem.memory_id not in ids

    def test_save_and_retrieve_memory(self):
        p = MockMemoryProvider()
        from src.utils.ids import new_id
        mem = AgentMemory(
            memory_id=new_id(),
            user_id=USER_ID,
            memory_type=AgentMemoryType.FEEDBACK,
            content="User appreciated the preparation window suggestions.",
        )
        p.save_memory(mem)
        memories = p.get_memories(USER_ID)
        ids = {m.memory_id for m in memories}
        assert mem.memory_id in ids
