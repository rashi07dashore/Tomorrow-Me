"""
Local CLI — run the full agent pipeline with mock or real Google Calendar data.

Usage:
    python -m src.run_agent                       # mock data, briefing for tomorrow
    python -m src.run_agent --date 2026-09-01     # specific target date
    python -m src.run_agent --calendar google     # use real Google Calendar (OAuth)
    python -m src.run_agent --calendar mock       # force mock calendar
    python -m src.run_agent --json                # machine-readable JSON output

Calendar provider is selected via CALENDAR_PROVIDER env var or --calendar flag.
No AWS credentials required in mock mode.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Optional

from src.agents.orchestrator import AgentOrchestrator
from src.config import get_settings
from src.providers.calendar_provider import (
    CalendarProvider,
    MockCalendarProvider,
    get_calendar_provider,
)
from src.providers.memory_provider import MockMemoryProvider
from src.providers.task_provider import MockTaskProvider
from src.providers.user_provider import MockUserProvider
from src.providers.weather_provider import MockWeatherProvider, get_weather_provider

# ── Default local user ────────────────────────────────────────────────────────
LOCAL_USER_ID = "local-user-001"

# ── ANSI colours (disabled on non-TTY) ────────────────────────────────────────
_TTY = sys.stdout.isatty()
_BOLD = "\033[1m" if _TTY else ""
_CYAN = "\033[36m" if _TTY else ""
_GREEN = "\033[32m" if _TTY else ""
_YELLOW = "\033[33m" if _TTY else ""
_RED = "\033[31m" if _TTY else ""
_DIM = "\033[2m" if _TTY else ""
_RESET = "\033[0m" if _TTY else ""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _header(text: str) -> None:
    print(f"\n{_BOLD}{_CYAN}{'─' * 60}{_RESET}")
    print(f"{_BOLD}{_CYAN}  {text}{_RESET}")
    print(f"{_BOLD}{_CYAN}{'─' * 60}{_RESET}")


def _section(title: str) -> None:
    print(f"\n{_BOLD}{_GREEN}▶ {title}{_RESET}")


def _bullet(text: str, indent: int = 2) -> None:
    print(" " * indent + f"• {text}")


def _dim(text: str) -> None:
    print(f"{_DIM}{text}{_RESET}")


def _warn(text: str) -> None:
    print(f"{_YELLOW}⚠ {text}{_RESET}")


def _error(text: str) -> None:
    print(f"{_RED}✗ {text}{_RESET}", file=sys.stderr)


# ── Pretty printer ─────────────────────────────────────────────────────────────

def print_run_result(result) -> None:  # type: ignore[no-untyped-def]
    ctx = result.context
    f = result.findings

    _header(f"Tomorrow Me — agent run {result.run_id[:8]}…")
    print(f"  User      : {ctx.user.name} ({ctx.user.email})")
    print(f"  Timezone  : {ctx.timezone}")
    print(f"  Run at    : {result.run_at.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print(f"  Duration  : {result.duration_ms} ms")
    print(f"  Briefing  : {result.briefing_date} → {result.target_date}")

    # ── Context: Calendar ─────────────────────────────────────────────────────
    _section(f"Calendar ({len(ctx.calendar_events)} events on {result.target_date})")
    for e in ctx.calendar_events:
        loc = f" @ {e.location}" if e.location else ""
        recur = " ↻" if e.is_recurring else ""
        _bullet(f"{e.start_time[11:16]}–{e.end_time[11:16]}  {e.title}{loc}{recur}")

    # ── Context: Tasks ────────────────────────────────────────────────────────
    _section(f"Tasks ({len(ctx.tasks)} total)")
    for t in ctx.tasks:
        due = f"  due {t.due_date}" if t.due_date else ""
        postponed = f"  ↩×{t.postponed_count}" if t.postponed_count else ""
        _bullet(f"[{t.priority.upper():6}] [{t.status:11}] {t.title}{due}{postponed}")

    # ── Context: Weather ──────────────────────────────────────────────────────
    _section("Weather")
    if ctx.weather:
        w = ctx.weather
        rain = f"  {int(w.precipitation_chance * 100)}% rain" if w.precipitation_chance else ""
        _bullet(f"{w.condition}{rain}")
        _bullet(f"{w.temperature_low}–{w.temperature_high}°{w.temperature_unit}  💨 {w.wind_speed} {w.wind_unit} {w.wind_direction}")
        if w.sunrise:
            _bullet(f"🌅 {w.sunrise}  🌇 {w.sunset}")
        if w.alerts:
            for a in w.alerts:
                _warn(a)
    else:
        _dim("  (no weather data)")

    # ── Context: Agent Memory ─────────────────────────────────────────────────
    _section(f"Agent Memory ({len(ctx.agent_memory)} items)")
    for m in ctx.agent_memory:
        _bullet(f"[{m.memory_type.upper():10}] {m.content[:80]}…" if len(m.content) > 80 else f"[{m.memory_type.upper():10}] {m.content}")

    # ── Findings: Calendar Analysis ───────────────────────────────────────────
    _section("Deterministic Findings — Calendar")
    print(f"  Busy periods       : {len(f.busy_periods)}")
    for bp in f.busy_periods:
        _bullet(f"{bp.start_time}–{bp.end_time} ({bp.duration_minutes} min)", 4)
    print(f"  Total meeting time : {f.total_meeting_minutes} min")
    print(f"  Long day           : {'yes ⚠' if f.long_day else 'no'}")

    if f.overlapping_event_pairs:
        print(f"  Overlapping pairs  : {len(f.overlapping_event_pairs)}")
        for pair in f.overlapping_event_pairs:
            _bullet(f"{pair[0]}  ↔  {pair[1]}", 4)

    if f.back_to_back_events:
        print(f"  Back-to-back pairs : {len(f.back_to_back_events)}")
        for pair in f.back_to_back_events:
            _bullet(f"{pair[0]}  →  {pair[1]}", 4)

    if f.early_morning_events:
        print(f"  Early morning      : {len(f.early_morning_events)}")
        for e in f.early_morning_events:
            _bullet(e.title, 4)

    # ── Findings: Preparation Windows ─────────────────────────────────────────
    _section(f"Preparation Windows ({len(f.preparation_windows)})")
    if f.preparation_windows:
        for pw in f.preparation_windows:
            _bullet(f"{pw.start_time}–{pw.end_time} ({pw.duration_minutes} min) — {pw.label}")
    else:
        _dim("  (no free blocks ≥ 30 min)")

    # ── Findings: Tasks ───────────────────────────────────────────────────────
    _section("Deterministic Findings — Tasks")
    _field = lambda label, items: print(f"  {label:<26}: {len(items)}")
    _field("Overdue", f.overdue_tasks)
    for t in f.overdue_tasks:
        _bullet(f"{t.title} (due {t.due_date})", 4)

    _field("Due tomorrow", f.tasks_due_tomorrow)
    for t in f.tasks_due_tomorrow:
        _bullet(f"{t.title}", 4)

    _field("High priority", f.high_priority_tasks)
    for t in f.high_priority_tasks:
        _bullet(f"{t.title}", 4)

    _field("Repeatedly postponed", f.repeatedly_postponed_tasks)
    for t in f.repeatedly_postponed_tasks:
        _bullet(f"{t.title} (×{t.postponed_count})", 4)

    rate = f.task_completion_rate
    print(f"  {'Completion rate':<26}: {f'{rate:.0%}' if rate is not None else 'N/A'}")

    # ── Findings: Weather ─────────────────────────────────────────────────────
    if f.weather_summary:
        _section("Deterministic Findings — Weather")
        _bullet(f.weather_summary)
        if f.has_weather_warning:
            _warn("Weather warning active")

    print()


# ── Main ──────────────────────────────────────────────────────────────────────

def _resolve_task_provider():
    from src.providers.task_provider import MockTaskProvider
    s = get_settings()
    if s.task_provider == "sqlite":
        from src.repositories.sqlite.task_repository import SQLiteTaskRepository
        from src.providers.sqlite_task_provider import SQLiteTaskProvider
        return SQLiteTaskProvider(SQLiteTaskRepository(s.database_path))
    return MockTaskProvider()


def _resolve_memory_provider():
    from src.providers.memory_provider import MockMemoryProvider
    s = get_settings()
    if s.memory_provider == "sqlite":
        from src.repositories.sqlite.memory_repository import SQLiteAgentMemoryRepository
        from src.providers.sqlite_memory_provider import SQLiteMemoryProvider
        return SQLiteMemoryProvider(SQLiteAgentMemoryRepository(s.database_path))
    return MockMemoryProvider()


def build_orchestrator(
    calendar_override: Optional[str] = None,
    weather_override: Optional[str] = None,
    enable_reasoning: bool = False,
) -> AgentOrchestrator:
    """
    Build the orchestrator using factory functions for all providers.
    CLI overrides take precedence over env-var settings.
    """
    s = get_settings()

    # Calendar
    if calendar_override == "mock":
        cal: CalendarProvider = MockCalendarProvider()
    elif calendar_override == "google":
        from src.providers.google_calendar_provider import GoogleCalendarProvider
        user = MockUserProvider().get_user(LOCAL_USER_ID)
        cal = GoogleCalendarProvider(
            client_secrets_file=s.google_client_secrets_file,
            token_file=s.google_token_file,
            user_timezone=user.preferences.timezone,
        )
    else:
        cal = get_calendar_provider()

    # Weather
    if weather_override == "mock":
        weather = MockWeatherProvider()
    elif weather_override == "openmeteo":
        from src.providers.open_meteo_weather_provider import OpenMeteoWeatherProvider
        weather = OpenMeteoWeatherProvider(location=s.weather_location or "Tokyo")
    else:
        weather = get_weather_provider()

    # Bedrock service (only wired when reasoning is requested)
    bedrock_service = None
    if enable_reasoning:
        from src.services.bedrock_service import get_bedrock_service
        bedrock_service = get_bedrock_service()

    # Briefing repository for persistence
    from src.repositories.sqlite.briefing_repository import SQLiteBriefingRepository
    briefing_repo = SQLiteBriefingRepository(s.database_path)

    return AgentOrchestrator(
        user_provider=MockUserProvider(),
        calendar_provider=cal,
        task_provider=_resolve_task_provider(),
        weather_provider=weather,
        memory_provider=_resolve_memory_provider(),
        bedrock_service=bedrock_service,
        briefing_repo=briefing_repo,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the Tomorrow Me agent locally."
    )
    parser.add_argument(
        "--date",
        metavar="YYYY-MM-DD",
        help="Target date to generate briefing for (default: tomorrow)",
    )
    parser.add_argument(
        "--user",
        default=LOCAL_USER_ID,
        help=f"User ID (default: {LOCAL_USER_ID})",
    )
    parser.add_argument(
        "--calendar",
        choices=["mock", "google"],
        default=None,
        help="Calendar provider: 'mock' (default) or 'google' (requires OAuth)",
    )
    parser.add_argument(
        "--weather",
        choices=["mock", "openmeteo"],
        default=None,
        help="Weather provider: 'mock' (default) or 'openmeteo' (free, no key)",
    )
    parser.add_argument(
        "--reason",
        action="store_true",
        help="Enable Bedrock reasoning stage (uses BEDROCK_PROVIDER setting)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output machine-readable JSON instead of formatted text",
    )
    args = parser.parse_args(argv)

    target: date | None = None
    if args.date:
        try:
            target = date.fromisoformat(args.date)
        except ValueError:
            _error(f"Invalid date format: {args.date!r}. Expected YYYY-MM-DD.")
            return 1

    enable_reasoning = getattr(args, "reason", False)

    orchestrator = build_orchestrator(
        calendar_override=args.calendar,
        weather_override=getattr(args, "weather", None),
        enable_reasoning=enable_reasoning,
    )

    try:
        result = orchestrator.run(
            user_id=args.user,
            target_date=target,
            enable_reasoning=enable_reasoning,
        )
    except Exception as exc:
        _error(f"Agent run failed: {exc}")
        return 1

    if args.as_json:
        print(json.dumps(result.to_dict(), indent=2, default=str))
    else:
        print_run_result(result)
        if result.briefing and result.briefing.summary:
            _section("Generated Briefing")
            print(result.briefing.summary)
            print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
