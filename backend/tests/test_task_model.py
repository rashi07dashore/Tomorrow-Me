"""Tests for the Task domain model."""
import pytest

from src.models.task import Task, TaskPriority, TaskStatus


def _task(**kwargs) -> Task:
    defaults = dict(task_id="t1", user_id="u1", title="Write tests")
    defaults.update(kwargs)
    return Task(**defaults)


# ── Construction & defaults ───────────────────────────────────────────────────

def test_task_defaults():
    t = _task()
    assert t.priority == TaskPriority.NONE
    assert t.status == TaskStatus.TODO
    assert t.postponed_count == 0
    assert t.timezone == "UTC"
    assert t.tags == []


def test_task_priority_enum_values():
    assert TaskPriority.HIGH == "high"
    assert TaskPriority.MEDIUM == "medium"
    assert TaskPriority.LOW == "low"
    assert TaskPriority.NONE == "none"


def test_task_status_enum_values():
    assert TaskStatus.TODO == "todo"
    assert TaskStatus.IN_PROGRESS == "in_progress"
    assert TaskStatus.DONE == "done"
    assert TaskStatus.CANCELLED == "cancelled"
    assert TaskStatus.POSTPONED == "postponed"


# ── Field validation ──────────────────────────────────────────────────────────

def test_valid_due_date():
    t = _task(due_date="2026-08-24")
    assert t.due_date == "2026-08-24"


def test_invalid_due_date_format():
    with pytest.raises(Exception):
        _task(due_date="24-08-2026")


def test_valid_due_time():
    t = _task(due_time="09:30")
    assert t.due_time == "09:30"


def test_invalid_due_time_format():
    with pytest.raises(Exception):
        _task(due_time="9am")


def test_due_time_out_of_range():
    with pytest.raises(Exception):
        _task(due_time="25:00")


def test_postponed_count_cannot_be_negative():
    with pytest.raises(Exception):
        _task(postponed_count=-1)


# ── Business logic ─────────────────────────────────────────────────────────────

def test_is_overdue_when_past_due():
    t = _task(due_date="2026-08-01")
    assert t.is_overdue(reference_date="2026-08-23") is True


def test_is_overdue_when_due_today():
    t = _task(due_date="2026-08-23")
    assert t.is_overdue(reference_date="2026-08-23") is False


def test_is_overdue_future_date():
    t = _task(due_date="2026-08-30")
    assert t.is_overdue(reference_date="2026-08-23") is False


def test_is_overdue_no_due_date():
    t = _task()
    assert t.is_overdue(reference_date="2026-08-23") is False


def test_is_overdue_done_task_not_overdue():
    t = _task(due_date="2026-08-01", status=TaskStatus.DONE)
    assert t.is_overdue(reference_date="2026-08-23") is False


def test_is_due_on_matching_date():
    t = _task(due_date="2026-08-24")
    assert t.is_due_on("2026-08-24") is True


def test_is_due_on_wrong_date():
    t = _task(due_date="2026-08-24")
    assert t.is_due_on("2026-08-25") is False


# ── Serialisation ─────────────────────────────────────────────────────────────

def test_dynamo_roundtrip():
    t = _task(
        due_date="2026-08-24",
        due_time="10:00",
        priority=TaskPriority.HIGH,
        status=TaskStatus.IN_PROGRESS,
        postponed_count=2,
        tags=["work", "urgent"],
    )
    item = t.to_dynamo()
    restored = Task.from_dynamo(item)
    assert restored.task_id == t.task_id
    assert restored.priority == TaskPriority.HIGH
    assert restored.postponed_count == 2
    assert restored.tags == ["work", "urgent"]
