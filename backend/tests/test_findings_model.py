"""Tests for DeterministicFindings and TimeBlock."""
from src.models.findings import DeterministicFindings, TimeBlock
from src.models.task import Task, TaskPriority, TaskStatus


def test_findings_defaults():
    f = DeterministicFindings()
    assert f.overdue_tasks == []
    assert f.tasks_due_tomorrow == []
    assert f.long_day is False
    assert f.has_weather_warning is False
    assert f.task_completion_rate is None
    assert f.free_time_blocks == []


def test_time_block():
    tb = TimeBlock(start_time="09:30", end_time="11:00", duration_minutes=90)
    assert tb.start_time == "09:30"
    assert tb.duration_minutes == 90


def test_findings_with_tasks():
    overdue = Task(task_id="t1", user_id="u1", title="Overdue", due_date="2026-08-01")
    high_pri = Task(task_id="t2", user_id="u1", title="Urgent", priority=TaskPriority.HIGH)
    f = DeterministicFindings(
        overdue_tasks=[overdue],
        high_priority_tasks=[high_pri],
        total_meeting_minutes=390,
        long_day=True,
        task_completion_rate=0.6,
    )
    assert len(f.overdue_tasks) == 1
    assert f.long_day is True
    assert f.task_completion_rate == 0.6


def test_to_dict():
    f = DeterministicFindings(has_weather_warning=True, weather_summary="Heavy rain")
    d = f.to_dict()
    assert d["has_weather_warning"] is True
    assert d["weather_summary"] == "Heavy rain"
