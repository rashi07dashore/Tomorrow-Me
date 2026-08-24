"""
Deterministic analysis engine — no LLM calls.

Analyses a TomorrowContext and returns a DeterministicFindings object that
summarises every structurally detectable fact about the user's next day.
The findings are later handed to the AI layer as grounding context.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

from src.models.calendar_event import CalendarEvent
from src.models.context import TomorrowContext
from src.models.findings import DeterministicFindings, PrepWindow, TimeBlock
from src.models.task import Task, TaskPriority, TaskStatus
from src.models.weather import Weather


class AnalysisEngine:
    """
    Pure-Python, deterministic analysis of a TomorrowContext.

    All tunable thresholds are class-level constants so they can be overridden
    in tests or configuration without subclassing.
    """

    # ── Thresholds ────────────────────────────────────────────────────────────
    # Gap (minutes) between consecutive events that counts as "back-to-back"
    BACK_TO_BACK_GAP_MINUTES: int = 15

    # Events starting before this hour (local) are "early morning"
    EARLY_MORNING_HOUR: int = 8

    # Total merged meeting minutes that makes a day "long"
    LONG_DAY_MINUTES: int = 360  # 6 hours

    # Minimum free-block size to qualify as a preparation window
    MIN_PREP_WINDOW_MINUTES: int = 30

    # Working-day boundaries (hour, 24-h) within which free blocks are reported
    WORK_DAY_START_HOUR: int = 6
    WORK_DAY_END_HOUR: int = 22

    # Threshold for "repeatedly postponed"
    POSTPONED_THRESHOLD: int = 3

    # ─────────────────────────────────────────────────────────────────────────

    def analyse(self, ctx: TomorrowContext) -> DeterministicFindings:
        """Entry point — analyse ctx and return structured findings."""
        target_date = date.fromisoformat(ctx.target_date)

        # ── Calendar analysis ─────────────────────────────────────────────
        target_events = self._events_on_date(ctx.calendar_events, target_date)
        sorted_events = sorted(target_events, key=self._event_start)

        overlapping_pairs = self._find_overlapping_pairs(sorted_events)
        back_to_back_pairs = self._find_back_to_back(sorted_events)
        busy_periods = self._merge_to_busy_periods(sorted_events)
        total_meeting_minutes = sum(b.duration_minutes for b in busy_periods)
        early_events = self._find_early_morning_events(sorted_events)
        free_blocks = self._find_free_blocks(busy_periods, target_date)
        prep_windows = self._build_prep_windows(free_blocks, sorted_events)

        # ── Task analysis ─────────────────────────────────────────────────
        overdue = [t for t in ctx.tasks if t.is_overdue(ctx.briefing_date)]
        due_tomorrow = [t for t in ctx.tasks if t.is_due_on(ctx.target_date)]
        high_priority = [
            t for t in ctx.tasks
            if t.priority == TaskPriority.HIGH
            and t.status not in (TaskStatus.DONE, TaskStatus.CANCELLED)
        ]
        repeatedly_postponed = [
            t for t in ctx.tasks if t.postponed_count >= self.POSTPONED_THRESHOLD
        ]
        completion_rate = self._task_completion_rate(ctx.tasks)

        # ── Weather analysis ──────────────────────────────────────────────
        has_warning, weather_summary = self._analyse_weather(ctx.weather)

        return DeterministicFindings(
            # Tasks
            overdue_tasks=overdue,
            tasks_due_tomorrow=due_tomorrow,
            high_priority_tasks=high_priority,
            repeatedly_postponed_tasks=repeatedly_postponed,
            task_completion_rate=completion_rate,
            # Calendar
            early_morning_events=early_events,
            overlapping_event_pairs=overlapping_pairs,
            back_to_back_events=back_to_back_pairs,
            busy_periods=busy_periods,
            total_meeting_minutes=total_meeting_minutes,
            long_day=total_meeting_minutes >= self.LONG_DAY_MINUTES,
            free_time_blocks=free_blocks,
            preparation_windows=prep_windows,
            # Weather
            has_weather_warning=has_warning,
            weather_summary=weather_summary,
        )

    # ── Calendar helpers ──────────────────────────────────────────────────────

    def _events_on_date(
        self, events: list[CalendarEvent], target: date
    ) -> list[CalendarEvent]:
        """
        Return timed (non-all-day) events whose start falls on target.
        Strips timezone offset from the ISO string so comparison is by wall-clock
        date — appropriate because all events should already be in the user's
        local timezone when stored.
        """
        target_str = target.isoformat()
        result = []
        for event in events:
            if event.is_all_day:
                continue
            # Naive date of start_time (first 10 chars of ISO string)
            event_date = self._event_start(event).date()
            if event_date == target:
                result.append(event)
        return result

    @staticmethod
    def _event_id_or_title(event: CalendarEvent) -> str:
        return event.event_id if event.event_id else event.title

    @staticmethod
    def _to_naive(dt_str: str) -> datetime:
        """
        Parse an ISO datetime string to a naive datetime (wall-clock local time).
        If the string contains a UTC offset the offset digits are stripped so the
        wall-clock time is preserved.  E.g. "2026-08-24T09:00:00+09:00" → 09:00.
        This is the correct interpretation when the string was already stored in
        the user's local timezone.
        """
        dt = datetime.fromisoformat(dt_str)
        return dt.replace(tzinfo=None)

    def _event_start(self, event: CalendarEvent) -> datetime:
        return self._to_naive(event.start_time)

    def _event_end(self, event: CalendarEvent) -> datetime:
        return self._to_naive(event.end_time)

    def _find_overlapping_pairs(
        self, sorted_events: list[CalendarEvent]
    ) -> list[list[str]]:
        """
        Return all pairs of events that overlap in time.
        O(n²) — fine for typical calendar sizes (< 50 events per day).
        """
        pairs: list[list[str]] = []
        for i, a in enumerate(sorted_events):
            a_end = self._event_end(a)
            for b in sorted_events[i + 1 :]:
                b_start = self._event_start(b)
                # Since sorted by start, once b starts >= a ends there are no more overlaps
                if b_start >= a_end:
                    break
                pairs.append(
                    [self._event_id_or_title(a), self._event_id_or_title(b)]
                )
        return pairs

    def _find_back_to_back(
        self, sorted_events: list[CalendarEvent]
    ) -> list[list[str]]:
        """
        Return pairs of consecutive events where the gap between them is
        > 0 and ≤ BACK_TO_BACK_GAP_MINUTES.

        Works on the sorted sequence; for groups of overlapping events it picks
        the latest-ending event as the reference for the next group.
        """
        if not sorted_events:
            return []

        pairs: list[list[str]] = []
        # Build a "timeline cursor" — track the latest end time seen so far
        cursor_end = self._event_end(sorted_events[0])
        cursor_event = sorted_events[0]

        for event in sorted_events[1:]:
            e_start = self._event_start(event)
            e_end = self._event_end(event)

            gap = (e_start - cursor_end).total_seconds() / 60

            if gap <= 0:
                # Overlapping — extend cursor if this event ends later
                if e_end > cursor_end:
                    cursor_end = e_end
                    cursor_event = event
            elif 0 < gap <= self.BACK_TO_BACK_GAP_MINUTES:
                pairs.append(
                    [self._event_id_or_title(cursor_event), self._event_id_or_title(event)]
                )
                cursor_end = e_end
                cursor_event = event
            else:
                # Gap > threshold — fresh start
                cursor_end = e_end
                cursor_event = event

        return pairs

    def _merge_to_busy_periods(
        self, sorted_events: list[CalendarEvent]
    ) -> list[TimeBlock]:
        """Merge overlapping/touching events into contiguous busy blocks."""
        if not sorted_events:
            return []

        merged: list[TimeBlock] = []
        start = self._event_start(sorted_events[0])
        end = self._event_end(sorted_events[0])

        for event in sorted_events[1:]:
            e_start = self._event_start(event)
            e_end = self._event_end(event)
            if e_start <= end:
                # Overlapping or touching — extend
                end = max(end, e_end)
            else:
                merged.append(self._make_time_block(start, end))
                start = e_start
                end = e_end

        merged.append(self._make_time_block(start, end))
        return merged

    @staticmethod
    def _make_time_block(start: datetime, end: datetime) -> TimeBlock:
        duration = max(0, int((end - start).total_seconds() // 60))
        return TimeBlock(
            start_time=start.strftime("%H:%M"),
            end_time=end.strftime("%H:%M"),
            duration_minutes=duration,
        )

    def _find_early_morning_events(
        self, sorted_events: list[CalendarEvent]
    ) -> list[CalendarEvent]:
        return [
            e for e in sorted_events
            if self._event_start(e).hour < self.EARLY_MORNING_HOUR
        ]

    def _find_free_blocks(
        self, busy_periods: list[TimeBlock], target: date
    ) -> list[TimeBlock]:
        """
        Return free blocks ≥ MIN_PREP_WINDOW_MINUTES within the working day.
        Clips busy blocks that extend outside the work-day window.
        """
        work_start = datetime(
            target.year, target.month, target.day, self.WORK_DAY_START_HOUR, 0
        )
        work_end = datetime(
            target.year, target.month, target.day, self.WORK_DAY_END_HOUR, 0
        )

        cursor = work_start
        free: list[TimeBlock] = []

        for busy in busy_periods:
            b_start = self._hhmm_on_date(busy.start_time, target)
            b_end = self._hhmm_on_date(busy.end_time, target)

            # Handle events that extend past midnight (end < start numerically)
            if b_end < b_start:
                b_end += timedelta(days=1)

            # Clamp to work day
            b_start = max(b_start, work_start)
            b_end = min(b_end, work_end)

            if b_start <= cursor:
                # Busy period starts before or at cursor — advance cursor only
                cursor = max(cursor, b_end)
                continue

            # There is a free gap between cursor and b_start
            gap_minutes = int((b_start - cursor).total_seconds() // 60)
            if gap_minutes >= self.MIN_PREP_WINDOW_MINUTES:
                free.append(self._make_time_block(cursor, b_start))

            cursor = max(cursor, b_end)

        # Trailing free time after last busy block
        if cursor < work_end:
            gap_minutes = int((work_end - cursor).total_seconds() // 60)
            if gap_minutes >= self.MIN_PREP_WINDOW_MINUTES:
                free.append(self._make_time_block(cursor, work_end))

        return free

    @staticmethod
    def _hhmm_on_date(hhmm: str, target: date) -> datetime:
        h, m = map(int, hhmm.split(":"))
        return datetime(target.year, target.month, target.day, h, m)

    def _build_prep_windows(
        self, free_blocks: list[TimeBlock], sorted_events: list[CalendarEvent]
    ) -> list[PrepWindow]:
        """
        Label each free block with the most useful preparation context:
        - "Before HH:MM <title>" when a meeting follows immediately
        - "Available buffer time" otherwise
        """
        windows: list[PrepWindow] = []
        for block in free_blocks:
            next_event = self._next_event_after(block.end_time, sorted_events)
            if next_event:
                label = f"Before {self._event_start(next_event).strftime('%H:%M')} {next_event.title}"
            else:
                label = "Available buffer time"
            windows.append(
                PrepWindow(
                    start_time=block.start_time,
                    end_time=block.end_time,
                    duration_minutes=block.duration_minutes,
                    label=label,
                )
            )
        return windows

    def _next_event_after(
        self, hhmm: str, sorted_events: list[CalendarEvent]
    ) -> Optional[CalendarEvent]:
        """Return the first event starting at or after hhmm."""
        h, m = map(int, hhmm.split(":"))
        for event in sorted_events:
            es = self._event_start(event)
            if (es.hour, es.minute) >= (h, m):
                return event
        return None

    # ── Task helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _task_completion_rate(tasks: list[Task]) -> Optional[float]:
        if not tasks:
            return None
        active = [t for t in tasks if t.status != TaskStatus.CANCELLED]
        if not active:
            return None
        done = sum(1 for t in active if t.status == TaskStatus.DONE)
        return round(done / len(active), 4)

    # ── Weather helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _analyse_weather(weather: Optional[Weather]) -> tuple[bool, str]:
        if weather is None:
            return False, ""

        has_warning = weather.has_weather_warning
        parts = [f"{weather.condition}"]
        parts.append(
            f"{weather.temperature_low}–{weather.temperature_high}°{weather.temperature_unit}"
        )
        if weather.precipitation_chance > 0:
            parts.append(f"{int(weather.precipitation_chance * 100)}% rain")
        if weather.alerts:
            parts.append(f"⚠ {'; '.join(weather.alerts)}")

        return has_warning, ", ".join(parts)
