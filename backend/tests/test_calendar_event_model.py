"""Tests for the CalendarEvent domain model."""
import pytest

from src.models.calendar_event import CalendarEvent


def _event(**kwargs) -> CalendarEvent:
    defaults = dict(
        title="Team standup",
        start_time="2026-08-24T09:00:00",
        end_time="2026-08-24T09:30:00",
    )
    defaults.update(kwargs)
    return CalendarEvent(**defaults)


def test_defaults():
    e = _event()
    assert e.is_all_day is False
    assert e.attendees == []
    assert e.is_recurring is False
    assert e.source == "manual"


def test_invalid_start_time():
    with pytest.raises(Exception):
        _event(start_time="not-a-date")


def test_invalid_end_time():
    with pytest.raises(Exception):
        _event(end_time="25:00:00")


def test_duration_minutes():
    e = _event()
    assert e.duration_minutes == 30


def test_start_datetime_property():
    from datetime import datetime
    e = _event()
    assert isinstance(e.start_datetime, datetime)
    assert e.start_datetime.hour == 9
    assert e.start_datetime.minute == 0


def test_long_event_duration():
    e = _event(
        start_time="2026-08-24T09:00:00",
        end_time="2026-08-24T17:00:00",
    )
    assert e.duration_minutes == 480


def test_all_day_event():
    e = _event(is_all_day=True)
    assert e.is_all_day is True


def test_dynamo_roundtrip():
    e = _event(
        event_id="ev-1",
        user_id="u1",
        location="Room A",
        attendees=["alice@example.com", "bob@example.com"],
        is_recurring=True,
    )
    item = e.to_dynamo()
    restored = CalendarEvent.from_dynamo(item)
    assert restored.event_id == "ev-1"
    assert restored.attendees == ["alice@example.com", "bob@example.com"]
    assert restored.is_recurring is True
