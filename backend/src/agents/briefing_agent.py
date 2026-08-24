"""Agent that orchestrates multi-source data gathering and AI synthesis (stub)."""
from __future__ import annotations

from src.models.briefing import Briefing, BriefingSection, BriefingStatus
from src.models.calendar_event import CalendarEvent
from src.models.weather import Weather
from src.providers.bedrock_provider import BedrockProvider
from src.providers.calendar_provider import CalendarProvider
from src.providers.weather_provider import WeatherProvider
from src.prompts.briefing_prompt import build_briefing_prompt
from src.repositories.briefing_repository import BriefingRepository
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BriefingAgent:
    """
    Gathers context from all enabled providers and asks Bedrock to synthesise
    an evening briefing for the user.
    """

    def __init__(
        self,
        bedrock: BedrockProvider,
        calendar: CalendarProvider,
        weather: WeatherProvider,
        repo: BriefingRepository,
    ) -> None:
        self._bedrock = bedrock
        self._calendar = calendar
        self._weather = weather
        self._repo = repo

    def run(self, briefing: Briefing, timezone: str = "UTC") -> Briefing:
        from datetime import date
        target = date.fromisoformat(briefing.target_date)

        briefing.status = BriefingStatus.GENERATING
        self._repo.save(briefing)

        try:
            events: list[CalendarEvent] = self._calendar.get_events(briefing.user_id, target)
            forecast: Weather = self._weather.get_forecast(timezone, target)

            system_prompt, user_message = build_briefing_prompt(
                target_date=target,
                events=events,
                forecast=forecast,
            )
            raw_summary = self._bedrock.invoke(system_prompt, user_message)

            briefing.sections = [
                BriefingSection(
                    title="Calendar",
                    content="\n".join(e.title for e in events),
                    source="calendar",
                ),
                BriefingSection(
                    title="Weather",
                    content=f"{forecast.condition}, {forecast.temperature_high}°{forecast.temperature_unit}",
                    source="weather",
                ),
            ]
            briefing.summary = raw_summary
            briefing.status = BriefingStatus.READY
        except Exception as exc:
            logger.exception("Briefing generation failed: %s", exc)
            briefing.status = BriefingStatus.FAILED
            briefing.error = str(exc)

        self._repo.save(briefing)
        return briefing
