"""Tests for the TomorrowContext domain model."""
import pytest

from src.models.calendar_event import CalendarEvent
from src.models.context import TomorrowContext
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.user import User


def _user() -> User:
    return User(user_id="u1", email="alice@example.com")


def _ctx(**kwargs) -> TomorrowContext:
    defaults = dict(
        user=_user(),
        timezone="UTC",
        briefing_date="2026-08-23",
        target_date="2026-08-24",
    )
    defaults.update(kwargs)
    return TomorrowContext(**defaults)


def _task(**kwargs) -> Task:
    defaults = dict(task_id="t1", user_id="u1", title="Do something")
    defaults.update(kwargs)
    return Task(**defaults)


def test_defaults():
    ctx = _ctx()
    assert ctx.tasks == []
    assert ctx.calendar_events == []
    assert ctx.weather is None
    assert ctx.agent_memory == []


def test_invalid_briefing_date():
    with pytest.raises(Exception):
        _ctx(briefing_date="23-08-2026")


def test_overdue_tasks_property():
    t_overdue = _task(task_id="t1", due_date="2026-08-01")
    t_future = _task(task_id="t2", due_date="2026-08-30")
    ctx = _ctx(tasks=[t_overdue, t_future])
    overdue = ctx.overdue_tasks
    assert len(overdue) == 1
    assert overdue[0].task_id == "t1"


def test_tasks_due_tomorrow():
    t_tomorrow = _task(task_id="t1", due_date="2026-08-24")
    t_other = _task(task_id="t2", due_date="2026-08-25")
    ctx = _ctx(tasks=[t_tomorrow, t_other])
    due = ctx.tasks_due_tomorrow
    assert len(due) == 1
    assert due[0].task_id == "t1"


def test_high_priority_tasks_excludes_done():
    t_high_active = _task(task_id="t1", priority=TaskPriority.HIGH, status=TaskStatus.TODO)
    t_high_done = _task(task_id="t2", priority=TaskPriority.HIGH, status=TaskStatus.DONE)
    t_low = _task(task_id="t3", priority=TaskPriority.LOW)
    ctx = _ctx(tasks=[t_high_active, t_high_done, t_low])
    hp = ctx.high_priority_tasks
    assert len(hp) == 1
    assert hp[0].task_id == "t1"


def test_repeatedly_postponed_threshold():
    t_once = _task(task_id="t1", postponed_count=1)
    t_twice = _task(task_id="t2", postponed_count=2)
    t_three = _task(task_id="t3", postponed_count=3)
    t_five = _task(task_id="t4", postponed_count=5)
    ctx = _ctx(tasks=[t_once, t_twice, t_three, t_five])
    rp = ctx.repeatedly_postponed_tasks
    ids = {t.task_id for t in rp}
    assert "t3" in ids
    assert "t4" in ids
    assert "t1" not in ids
    assert "t2" not in ids


def test_to_dict_includes_user():
    ctx = _ctx()
    d = ctx.to_dict()
    assert "user" in d
    assert d["user"]["user_id"] == "u1"
