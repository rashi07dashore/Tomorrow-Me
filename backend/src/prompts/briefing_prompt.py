"""Prompt builders for the briefing agent."""
from __future__ import annotations

from datetime import date

from src.models.calendar_event import CalendarEvent
from src.models.weather import Weather

SYSTEM_PROMPT = """\
You are Tomorrow Me, a personal AI assistant that prepares the user for their next day.
Your tone is warm, concise, and actionable. Produce a structured evening briefing in Markdown.
Focus on what matters most for the user's day ahead.
"""


def build_briefing_prompt(
    target_date: date,
    events: list[CalendarEvent],
    forecast: Weather,
) -> tuple[str, str]:
    """Return (system_prompt, user_message) tuple."""
    event_lines = "\n".join(
        f"- {e.start_time[11:16]} {e.title}" + (f" @ {e.location}" if e.location else "")
        for e in events
    ) or "No events scheduled."

    weather_line = (
        f"{forecast.condition}, "
        f"high {forecast.temperature_high}°{forecast.temperature_unit}, "
        f"low {forecast.temperature_low}°{forecast.temperature_unit}"
    )
    if forecast.precipitation_chance > 0:
        weather_line += f", {int(forecast.precipitation_chance * 100)}% chance of rain"

    user_message = f"""\
Please prepare my evening briefing for {target_date.strftime('%A, %d %B %Y')}.

**Calendar:**
{event_lines}

**Weather:**
{weather_line}

Summarise what I need to know and do to be ready for tomorrow.
"""
    return SYSTEM_PROMPT, user_message
