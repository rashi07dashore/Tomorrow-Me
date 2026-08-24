"""
Comprehensive tests for the deterministic AnalysisEngine.

All tests use TARGET = "2026-08-24" (tomorrow) and BRIEFING = "2026-08-23" (today).
"""
from __future__ import annotations

import pytest

from src.models.calendar_event import CalendarEvent
from src.models.context import TomorrowContext
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.user import User
from src.models.weather import Weather
from src.services.analysis_engine import AnalysisEngine

# ─────────────────────────────────────────────────────────────────────────────
# Constants & factories
# ─────────────────────────────────────────────────────────────────────────────

TARGET = "2026-08-24"
BRIEFING = "2026-08-23"


def make_event(
    title: str,
    start_hhmm: str,
    end_hhmm: str,
    event_id: str = "",
    date: str = TARGET,
    is_all_day: bool = False,
    tz_offset: str = "",  # e.g. "+09:00" for JST
) -> CalendarEvent:
    offset = tz_offset
    return CalendarEvent(
        event_id=event_id if event_id else title.lower().replace(" ", "-"),
        title=title,
        start_time=f"{date}T{start_hhmm}:00{offset}",
        end_time=f"{date}T{end_hhmm}:00{offset}",
        is_all_day=is_all_day,
    )


def make_task(
    task_id: str,
    title: str = "Task",
    due_date: str | None = None,
    priority: TaskPriority = TaskPriority.NONE,
    status: TaskStatus = TaskStatus.TODO,
    postponed_count: int = 0,
) -> Task:
    return Task(
        task_id=task_id,
        user_id="u1",
        title=title,
        due_date=due_date,
        priority=priority,
        status=status,
        postponed_count=postponed_count,
    )


def make_ctx(
    events: list[CalendarEvent] | None = None,
    tasks: list[Task] | None = None,
    weather: Weather | None = None,
) -> TomorrowContext:
    return TomorrowContext(
        user=User(user_id="u1", email="test@example.com"),
        timezone="UTC",
        briefing_date=BRIEFING,
        target_date=TARGET,
        calendar_events=events or [],
        tasks=tasks or [],
        weather=weather,
    )


def make_weather(**kwargs) -> Weather:
    defaults = dict(
        date=TARGET,
        condition="Sunny",
        temperature_high=20.0,
        temperature_low=10.0,
    )
    defaults.update(kwargs)
    return Weather(**defaults)


engine = AnalysisEngine()


# ─────────────────────────────────────────────────────────────────────────────
# Empty / trivial contexts
# ─────────────────────────────────────────────────────────────────────────────

class TestEmptyContext:
    def test_no_events_no_tasks(self):
        f = engine.analyse(make_ctx())
        assert f.overdue_tasks == []
        assert f.tasks_due_tomorrow == []
        assert f.high_priority_tasks == []
        assert f.repeatedly_postponed_tasks == []
        assert f.task_completion_rate is None
        assert f.early_morning_events == []
        assert f.overlapping_event_pairs == []
        assert f.back_to_back_events == []
        assert f.busy_periods == []
        assert f.total_meeting_minutes == 0
        assert f.long_day is False
        # No events → entire work day (06:00–22:00) is one free block
        assert len(f.free_time_blocks) == 1
        assert f.free_time_blocks[0].duration_minutes == 960
        assert len(f.preparation_windows) == 1
        assert f.has_weather_warning is False
        assert f.weather_summary == ""

    def test_events_on_other_dates_are_ignored(self):
        wrong_day = make_event("Past event", "09:00", "10:00", date="2026-08-22")
        future_day = make_event("Future event", "09:00", "10:00", date="2026-08-26")
        f = engine.analyse(make_ctx(events=[wrong_day, future_day]))
        assert f.busy_periods == []
        assert f.total_meeting_minutes == 0

    def test_all_day_events_are_ignored_for_time_analysis(self):
        all_day = make_event("Company holiday", "00:00", "23:59", is_all_day=True)
        f = engine.analyse(make_ctx(events=[all_day]))
        assert f.busy_periods == []
        assert f.early_morning_events == []


# ─────────────────────────────────────────────────────────────────────────────
# Overlapping events
# ─────────────────────────────────────────────────────────────────────────────

class TestOverlappingEvents:
    def test_two_overlapping_events(self):
        a = make_event("Meeting A", "09:00", "10:30", event_id="a")
        b = make_event("Meeting B", "10:00", "11:00", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.overlapping_event_pairs) == 1
        pair = f.overlapping_event_pairs[0]
        assert "a" in pair and "b" in pair

    def test_non_overlapping_events_no_pairs(self):
        a = make_event("Standup", "09:00", "09:30", event_id="a")
        b = make_event("Review", "14:00", "15:00", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert f.overlapping_event_pairs == []

    def test_three_overlapping_events(self):
        a = make_event("A", "09:00", "11:00", event_id="a")
        b = make_event("B", "09:30", "10:30", event_id="b")
        c = make_event("C", "10:00", "11:30", event_id="c")
        f = engine.analyse(make_ctx(events=[a, b, c]))
        # Should detect: (a,b), (a,c), (b,c)
        assert len(f.overlapping_event_pairs) == 3

    def test_adjacent_touching_events_not_overlapping(self):
        # End of A == start of B — touching but not overlapping
        a = make_event("A", "09:00", "10:00", event_id="a")
        b = make_event("B", "10:00", "11:00", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert f.overlapping_event_pairs == []

    def test_overlapping_busy_period_is_merged(self):
        a = make_event("A", "09:00", "10:30", event_id="a")
        b = make_event("B", "10:00", "11:00", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.busy_periods) == 1
        bp = f.busy_periods[0]
        assert bp.start_time == "09:00"
        assert bp.end_time == "11:00"
        assert bp.duration_minutes == 120


# ─────────────────────────────────────────────────────────────────────────────
# Back-to-back meetings
# ─────────────────────────────────────────────────────────────────────────────

class TestBackToBackMeetings:
    def test_10_min_gap_is_back_to_back(self):
        a = make_event("Standup", "09:00", "09:30", event_id="a")
        b = make_event("Review", "09:40", "10:30", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.back_to_back_events) == 1
        assert "a" in f.back_to_back_events[0]
        assert "b" in f.back_to_back_events[0]

    def test_exactly_15_min_gap_is_back_to_back(self):
        a = make_event("A", "09:00", "09:30", event_id="a")
        b = make_event("B", "09:45", "10:30", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.back_to_back_events) == 1

    def test_16_min_gap_is_not_back_to_back(self):
        a = make_event("A", "09:00", "09:30", event_id="a")
        b = make_event("B", "09:46", "10:30", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert f.back_to_back_events == []

    def test_60_min_gap_is_not_back_to_back(self):
        a = make_event("Morning", "09:00", "10:00", event_id="a")
        b = make_event("Afternoon", "11:00", "12:00", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert f.back_to_back_events == []

    def test_chain_of_three_back_to_back(self):
        a = make_event("A", "09:00", "10:00", event_id="a")
        b = make_event("B", "10:10", "11:00", event_id="b")
        c = make_event("C", "11:05", "12:00", event_id="c")
        f = engine.analyse(make_ctx(events=[a, b, c]))
        assert len(f.back_to_back_events) == 2

    def test_overlapping_then_back_to_back(self):
        # A and B overlap; the merged block is then back-to-back with C
        a = make_event("A", "09:00", "10:30", event_id="a")
        b = make_event("B", "09:30", "10:30", event_id="b")  # overlaps A
        c = make_event("C", "10:40", "11:30", event_id="c")  # 10 min after merged A/B
        f = engine.analyse(make_ctx(events=[a, b, c]))
        assert len(f.back_to_back_events) == 1
        pair = f.back_to_back_events[0]
        # pair should reference the "cursor" event (b, since it was last in the overlap group) and c
        assert "c" in pair


# ─────────────────────────────────────────────────────────────────────────────
# Busy periods & meeting duration
# ─────────────────────────────────────────────────────────────────────────────

class TestBusyPeriods:
    def test_single_event_one_busy_period(self):
        e = make_event("Standup", "09:00", "09:30")
        f = engine.analyse(make_ctx(events=[e]))
        assert len(f.busy_periods) == 1
        assert f.busy_periods[0].duration_minutes == 30

    def test_two_separate_events_two_busy_periods(self):
        a = make_event("Morning", "09:00", "10:00")
        b = make_event("Afternoon", "14:00", "15:00")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.busy_periods) == 2
        assert f.total_meeting_minutes == 120

    def test_three_separate_periods(self):
        a = make_event("A", "08:00", "09:00")
        b = make_event("B", "11:00", "12:30")
        c = make_event("C", "15:00", "16:00")
        f = engine.analyse(make_ctx(events=[a, b, c]))
        assert len(f.busy_periods) == 3
        assert f.total_meeting_minutes == 210

    def test_overlapping_events_total_minutes_not_double_counted(self):
        a = make_event("A", "09:00", "10:30")  # 90 min
        b = make_event("B", "10:00", "11:00")  # overlaps — merged to 120 min
        f = engine.analyse(make_ctx(events=[a, b]))
        assert f.total_meeting_minutes == 120

    def test_long_day_flag_true(self):
        # 6 h 30 min of meetings
        events = [
            make_event("A", "08:00", "10:00", event_id="a"),
            make_event("B", "10:30", "12:30", event_id="b"),
            make_event("C", "13:30", "16:00", event_id="c"),
        ]
        f = engine.analyse(make_ctx(events=events))
        assert f.total_meeting_minutes >= 360
        assert f.long_day is True

    def test_long_day_flag_false_just_under(self):
        # 5 h 55 min of meetings
        events = [
            make_event("A", "09:00", "11:00", event_id="a"),
            make_event("B", "12:00", "14:00", event_id="b"),
            make_event("C", "15:00", "16:55", event_id="c"),
        ]
        f = engine.analyse(make_ctx(events=events))
        assert f.total_meeting_minutes < 360
        assert f.long_day is False


# ─────────────────────────────────────────────────────────────────────────────
# Early morning events
# ─────────────────────────────────────────────────────────────────────────────

class TestEarlyMorningEvents:
    def test_event_before_8am_flagged(self):
        early = make_event("Dawn call", "07:00", "07:30", event_id="early")
        normal = make_event("Standup", "09:00", "09:30", event_id="normal")
        f = engine.analyse(make_ctx(events=[early, normal]))
        assert len(f.early_morning_events) == 1
        assert f.early_morning_events[0].event_id == "early"

    def test_event_at_8am_not_early(self):
        e = make_event("Meeting", "08:00", "09:00")
        f = engine.analyse(make_ctx(events=[e]))
        assert f.early_morning_events == []

    def test_event_at_700_is_early(self):
        e = make_event("Sync", "07:59", "08:30")
        f = engine.analyse(make_ctx(events=[e]))
        assert len(f.early_morning_events) == 1


# ─────────────────────────────────────────────────────────────────────────────
# Preparation windows & free blocks
# ─────────────────────────────────────────────────────────────────────────────

class TestPreparationWindows:
    def test_no_events_creates_full_day_free_block(self):
        f = engine.analyse(make_ctx(events=[]))
        # One free block: 06:00 – 22:00 = 960 min
        assert len(f.free_time_blocks) == 1
        assert f.free_time_blocks[0].duration_minutes == 960

    def test_morning_event_leaves_afternoon_free(self):
        e = make_event("Standup", "09:00", "10:00")
        f = engine.analyse(make_ctx(events=[e]))
        # Free: 06:00–09:00 (180 min) + 10:00–22:00 (720 min)
        assert len(f.free_time_blocks) == 2
        durations = sorted(b.duration_minutes for b in f.free_time_blocks)
        assert 180 in durations
        assert 720 in durations

    def test_small_gap_below_30_min_not_a_free_block(self):
        a = make_event("A", "09:00", "10:00", event_id="a")
        b = make_event("B", "10:20", "11:00", event_id="b")  # 20 min gap
        f = engine.analyse(make_ctx(events=[a, b]))
        # The 20 min gap is too small; only 06:00–09:00 and 11:00–22:00 counted
        gap_durations = [b.duration_minutes for b in f.free_time_blocks]
        assert 20 not in gap_durations

    def test_preparation_windows_labelled_before_next_event(self):
        standup = make_event("Team standup", "09:00", "09:30", event_id="standup")
        f = engine.analyse(make_ctx(events=[standup]))
        # The 06:00–09:00 block should be labelled "Before 09:00 Team standup"
        labels = [w.label for w in f.preparation_windows]
        assert any("Team standup" in lbl for lbl in labels)
        assert any("09:00" in lbl for lbl in labels)

    def test_trailing_free_block_labelled_available_buffer(self):
        e = make_event("Meeting", "09:00", "17:00")
        f = engine.analyse(make_ctx(events=[e]))
        labels = [w.label for w in f.preparation_windows]
        # 17:00–22:00 = 300 min trailing block
        assert any("buffer" in lbl.lower() for lbl in labels)

    def test_fully_booked_day_no_free_blocks(self):
        # Cover the entire 06:00–22:00 window
        events = [
            make_event("Morning", "06:00", "12:00", event_id="m"),
            make_event("Afternoon", "12:00", "22:00", event_id="a"),
        ]
        f = engine.analyse(make_ctx(events=events))
        assert f.free_time_blocks == []
        assert f.preparation_windows == []

    def test_event_before_work_day_doesnt_create_negative_free_block(self):
        e = make_event("Early call", "04:00", "05:00")  # before work day
        f = engine.analyse(make_ctx(events=[e]))
        # 06:00–22:00 should still be one free block of 960 min
        assert len(f.free_time_blocks) == 1
        assert f.free_time_blocks[0].start_time == "06:00"

    def test_event_partially_before_work_day(self):
        # Starts at 05:00, ends at 07:00 — 06:00–07:00 is busy
        e = make_event("Early overlap", "05:00", "07:00")
        f = engine.analyse(make_ctx(events=[e]))
        # Free: 07:00–22:00 = 900 min
        assert len(f.free_time_blocks) == 1
        assert f.free_time_blocks[0].start_time == "07:00"
        assert f.free_time_blocks[0].duration_minutes == 900


# ─────────────────────────────────────────────────────────────────────────────
# Task findings
# ─────────────────────────────────────────────────────────────────────────────

class TestTaskFindings:
    def test_overdue_task_detected(self):
        t = make_task("t1", due_date="2026-08-01")
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.overdue_tasks) == 1
        assert f.overdue_tasks[0].task_id == "t1"

    def test_future_task_not_overdue(self):
        t = make_task("t1", due_date="2026-08-30")
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.overdue_tasks == []

    def test_task_due_tomorrow_detected(self):
        t = make_task("t1", due_date=TARGET)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.tasks_due_tomorrow) == 1

    def test_overdue_done_task_not_overdue(self):
        t = make_task("t1", due_date="2026-08-01", status=TaskStatus.DONE)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.overdue_tasks == []

    def test_overdue_cancelled_task_not_overdue(self):
        t = make_task("t1", due_date="2026-08-01", status=TaskStatus.CANCELLED)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.overdue_tasks == []

    def test_high_priority_active_task(self):
        t = make_task("t1", priority=TaskPriority.HIGH, status=TaskStatus.TODO)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.high_priority_tasks) == 1

    def test_high_priority_done_task_excluded(self):
        t = make_task("t1", priority=TaskPriority.HIGH, status=TaskStatus.DONE)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.high_priority_tasks == []

    def test_high_priority_in_progress_included(self):
        t = make_task("t1", priority=TaskPriority.HIGH, status=TaskStatus.IN_PROGRESS)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.high_priority_tasks) == 1

    def test_medium_priority_not_in_high_list(self):
        t = make_task("t1", priority=TaskPriority.MEDIUM)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.high_priority_tasks == []

    def test_repeatedly_postponed_at_threshold(self):
        t = make_task("t1", postponed_count=3)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.repeatedly_postponed_tasks) == 1

    def test_twice_postponed_not_repeated(self):
        t = make_task("t1", postponed_count=2)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert f.repeatedly_postponed_tasks == []

    def test_five_times_postponed_included(self):
        t = make_task("t1", postponed_count=5)
        f = engine.analyse(make_ctx(tasks=[t]))
        assert len(f.repeatedly_postponed_tasks) == 1

    def test_multiple_task_categories_simultaneously(self):
        overdue = make_task("t1", due_date="2026-08-01", priority=TaskPriority.HIGH)
        due_tmrw = make_task("t2", due_date=TARGET)
        postponed = make_task("t3", postponed_count=4)
        f = engine.analyse(make_ctx(tasks=[overdue, due_tmrw, postponed]))
        assert len(f.overdue_tasks) == 1
        assert len(f.tasks_due_tomorrow) == 1
        assert len(f.high_priority_tasks) == 1
        assert len(f.repeatedly_postponed_tasks) == 1


# ─────────────────────────────────────────────────────────────────────────────
# Task completion rate
# ─────────────────────────────────────────────────────────────────────────────

class TestTaskCompletionRate:
    def test_no_tasks_returns_none(self):
        f = engine.analyse(make_ctx(tasks=[]))
        assert f.task_completion_rate is None

    def test_all_done(self):
        tasks = [make_task(f"t{i}", status=TaskStatus.DONE) for i in range(3)]
        f = engine.analyse(make_ctx(tasks=tasks))
        assert f.task_completion_rate == 1.0

    def test_none_done(self):
        tasks = [make_task(f"t{i}", status=TaskStatus.TODO) for i in range(3)]
        f = engine.analyse(make_ctx(tasks=tasks))
        assert f.task_completion_rate == 0.0

    def test_partial_completion(self):
        tasks = [
            make_task("t1", status=TaskStatus.DONE),
            make_task("t2", status=TaskStatus.DONE),
            make_task("t3", status=TaskStatus.TODO),
            make_task("t4", status=TaskStatus.TODO),
        ]
        f = engine.analyse(make_ctx(tasks=tasks))
        assert f.task_completion_rate == 0.5

    def test_cancelled_tasks_excluded_from_rate(self):
        tasks = [
            make_task("t1", status=TaskStatus.DONE),
            make_task("t2", status=TaskStatus.CANCELLED),  # excluded
            make_task("t3", status=TaskStatus.TODO),
        ]
        f = engine.analyse(make_ctx(tasks=tasks))
        # 1 done / 2 active = 0.5
        assert f.task_completion_rate == 0.5

    def test_only_cancelled_returns_none(self):
        tasks = [make_task("t1", status=TaskStatus.CANCELLED)]
        f = engine.analyse(make_ctx(tasks=tasks))
        assert f.task_completion_rate is None


# ─────────────────────────────────────────────────────────────────────────────
# Weather analysis
# ─────────────────────────────────────────────────────────────────────────────

class TestWeatherAnalysis:
    def test_no_weather_no_warning(self):
        f = engine.analyse(make_ctx(weather=None))
        assert f.has_weather_warning is False
        assert f.weather_summary == ""

    def test_clear_weather_no_warning(self):
        w = make_weather(condition="Sunny", precipitation_chance=0.1)
        f = engine.analyse(make_ctx(weather=w))
        assert f.has_weather_warning is False
        assert "Sunny" in f.weather_summary

    def test_high_precipitation_warning(self):
        w = make_weather(precipitation_chance=0.8)
        f = engine.analyse(make_ctx(weather=w))
        assert f.has_weather_warning is True

    def test_explicit_alert_warning(self):
        w = make_weather(alerts=["Severe thunderstorm warning"])
        f = engine.analyse(make_ctx(weather=w))
        assert f.has_weather_warning is True
        assert "Severe thunderstorm warning" in f.weather_summary

    def test_weather_summary_contains_temperature(self):
        w = make_weather(temperature_high=25.0, temperature_low=14.0)
        f = engine.analyse(make_ctx(weather=w))
        assert "25" in f.weather_summary
        assert "14" in f.weather_summary

    def test_weather_summary_contains_precipitation_percent(self):
        w = make_weather(precipitation_chance=0.4)
        f = engine.analyse(make_ctx(weather=w))
        assert "40%" in f.weather_summary

    def test_zero_precipitation_not_in_summary(self):
        w = make_weather(precipitation_chance=0.0)
        f = engine.analyse(make_ctx(weather=w))
        assert "%" not in f.weather_summary


# ─────────────────────────────────────────────────────────────────────────────
# Timezone / midnight edge cases
# ─────────────────────────────────────────────────────────────────────────────

class TestTimezoneAndMidnightEdgeCases:
    def test_events_with_utc_offset_are_processed(self):
        # Wall-clock 09:00+09:00 → treated as local 09:00
        a = make_event("JST meeting", "09:00", "10:00", event_id="jst", tz_offset="+09:00")
        f = engine.analyse(make_ctx(events=[a]))
        assert len(f.busy_periods) == 1
        assert f.busy_periods[0].start_time == "09:00"

    def test_overlapping_events_with_tz_offset(self):
        a = make_event("A", "09:00", "10:30", event_id="a", tz_offset="+05:30")
        b = make_event("B", "10:00", "11:00", event_id="b", tz_offset="+05:30")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.overlapping_event_pairs) == 1

    def test_event_starting_at_midnight_is_early_morning(self):
        e = make_event("Midnight call", "00:00", "00:30", event_id="midnight")
        f = engine.analyse(make_ctx(events=[e]))
        assert len(f.early_morning_events) == 1

    def test_event_crossing_midnight_counted_once(self):
        # Event starts on TARGET, ends the next day
        e = CalendarEvent(
            event_id="late",
            title="Late night call",
            start_time=f"{TARGET}T23:00:00",
            end_time="2026-08-25T01:00:00",
        )
        f = engine.analyse(make_ctx(events=[e]))
        # Event starts on TARGET — it should be included
        assert len(f.busy_periods) == 1
        # Busy period should be clipped at work-day end (22:00)
        assert f.busy_periods[0].end_time <= "22:00"

    def test_event_ending_on_target_date_but_starting_earlier_ignored(self):
        # Starts the day before, ends on TARGET — should NOT appear
        e = CalendarEvent(
            event_id="prev",
            title="Overnight event",
            start_time="2026-08-23T22:00:00",
            end_time=f"{TARGET}T02:00:00",
        )
        f = engine.analyse(make_ctx(events=[e]))
        assert f.busy_periods == []

    def test_two_events_same_start_time_both_overlap(self):
        a = make_event("A", "10:00", "11:00", event_id="a")
        b = make_event("B", "10:00", "11:30", event_id="b")
        f = engine.analyse(make_ctx(events=[a, b]))
        assert len(f.overlapping_event_pairs) == 1
        assert len(f.busy_periods) == 1
        assert f.busy_periods[0].end_time == "11:30"


# ─────────────────────────────────────────────────────────────────────────────
# Combined scenarios
# ─────────────────────────────────────────────────────────────────────────────

class TestCombinedScenarios:
    def test_busy_morning_with_tasks_and_weather(self):
        events = [
            make_event("Standup", "09:00", "09:30", event_id="standup"),
            make_event("Design review", "09:40", "10:30", event_id="design"),
            make_event("One-on-one", "14:00", "14:30", event_id="ono"),
        ]
        tasks = [
            make_task("t1", due_date=TARGET, priority=TaskPriority.HIGH),
            make_task("t2", due_date="2026-08-10", status=TaskStatus.TODO),  # overdue
            make_task("t3", postponed_count=3),
        ]
        weather = make_weather(precipitation_chance=0.75)

        f = engine.analyse(make_ctx(events=events, tasks=tasks, weather=weather))

        assert len(f.tasks_due_tomorrow) == 1
        assert len(f.overdue_tasks) == 1
        assert len(f.high_priority_tasks) == 1
        assert len(f.repeatedly_postponed_tasks) == 1
        assert len(f.back_to_back_events) == 1
        assert f.has_weather_warning is True
        # Standup + Design review have a 10 min gap — back-to-back but NOT merged,
        # so they are separate busy periods; one-on-one is a third.
        assert len(f.busy_periods) == 3

    def test_findings_to_dict_is_serialisable(self):
        events = [make_event("Meeting", "09:00", "10:00")]
        tasks = [make_task("t1", priority=TaskPriority.HIGH)]
        f = engine.analyse(make_ctx(events=events, tasks=tasks))
        d = f.to_dict()
        assert isinstance(d, dict)
        assert "busy_periods" in d
        assert "overdue_tasks" in d
