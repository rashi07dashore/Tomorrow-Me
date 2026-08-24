"""Calendar data provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from src.models.calendar_event import CalendarEvent


class CalendarProvider(ABC):
    @abstractmethod
    def get_events(self, user_id: str, target_date: date) -> list[CalendarEvent]: ...


def get_calendar_provider() -> CalendarProvider:
    """
    Return the configured CalendarProvider based on CALENDAR_PROVIDER env var.

    "mock"   → MockCalendarProvider  (default; no credentials required)
    "google" → GoogleCalendarProvider (requires OAuth setup)
    """
    from src.config import get_settings

    settings = get_settings()
    if settings.calendar_provider == "google":
        from src.providers.google_calendar_provider import GoogleCalendarProvider
        from src.providers.user_provider import MockUserProvider

        # Resolve the user's timezone from preferences for accurate day-boundary queries
        user = MockUserProvider().get_user("local")
        return GoogleCalendarProvider(
            client_secrets_file=settings.google_client_secrets_file,
            token_file=settings.google_token_file,
            user_timezone=user.preferences.timezone,
        )

    return MockCalendarProvider()


class MockCalendarProvider(CalendarProvider):
    """
    Returns a realistic day that contains:
    - a back-to-back pair (standup → sprint planning, 5 min gap)
    - an overlapping pair in the afternoon (design review / client demo prep)
    - an early-evening wrap-up
    - enough total meeting time to surface a preparation window
    """

    def get_events(self, user_id: str, target_date: date) -> list[CalendarEvent]:
        d = target_date.isoformat()
        return [
            CalendarEvent(
                event_id="cal-001",
                user_id=user_id,
                title="Team standup",
                start_time=f"{d}T09:00:00",
                end_time=f"{d}T09:30:00",
                source="google_calendar",
                attendees=["alice@example.com", "bob@example.com", "carol@example.com"],
                is_recurring=True,
                recurrence_rule="FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR",
            ),
            CalendarEvent(
                event_id="cal-002",
                user_id=user_id,
                title="Sprint planning",
                start_time=f"{d}T09:35:00",
                end_time=f"{d}T11:00:00",
                source="google_calendar",
                location="Main conference room",
                attendees=["alice@example.com", "bob@example.com", "dave@example.com"],
                description="Plan the upcoming sprint. Review backlog, assign story points.",
            ),
            CalendarEvent(
                event_id="cal-003",
                user_id=user_id,
                title="1:1 with manager",
                start_time=f"{d}T13:00:00",
                end_time=f"{d}T13:30:00",
                source="google_calendar",
                attendees=["alice@example.com", "manager@example.com"],
                is_recurring=True,
                recurrence_rule="FREQ=WEEKLY;BYDAY=MO",
            ),
            CalendarEvent(
                event_id="cal-004",
                user_id=user_id,
                title="Design review",
                start_time=f"{d}T15:00:00",
                end_time=f"{d}T16:30:00",
                source="google_calendar",
                location="Design studio",
                attendees=[
                    "alice@example.com",
                    "designer@example.com",
                    "product@example.com",
                ],
                description="Review mockups for the Tomorrow Me frontend dashboard.",
            ),
            CalendarEvent(
                event_id="cal-005",
                user_id=user_id,
                title="Client demo prep",
                start_time=f"{d}T16:15:00",
                end_time=f"{d}T17:00:00",
                source="google_calendar",
                attendees=["alice@example.com", "sales@example.com"],
                description="Dry run the client demo. Prepare slide deck and live demo env.",
            ),
        ]
