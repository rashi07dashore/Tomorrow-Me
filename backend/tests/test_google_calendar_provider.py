"""
Comprehensive tests for GoogleCalendarProvider.

All Google API calls are mocked — no real network calls, no real Google account required.
Tests cover: auth flow, token loading/refresh, event conversion, error handling,
timezone handling, recurring events, all-day events, cancelled events.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from src.models.calendar_event import CalendarEvent
from src.providers.calendar_provider import CalendarProvider
from src.providers.google_calendar_provider import (
    GoogleCalendarAPIError,
    GoogleCalendarConfigError,
    GoogleCalendarProvider,
)

TARGET = date(2026, 8, 24)
USER_ID = "test-user-001"


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _valid_creds() -> MagicMock:
    """Return a mock Credentials object that is valid."""
    creds = MagicMock()
    creds.valid = True
    creds.expired = False
    creds.refresh_token = None
    creds.to_json.return_value = json.dumps({"token": "access_token_xyz"})
    return creds


def _expired_creds(has_refresh: bool = True) -> MagicMock:
    """Return a mock Credentials object that is expired."""
    creds = MagicMock()
    creds.valid = False
    creds.expired = True
    creds.refresh_token = "refresh_token_xyz" if has_refresh else None
    creds.to_json.return_value = json.dumps({"token": "refreshed_token"})
    return creds


def _mock_service(items: list[dict] | None = None) -> MagicMock:
    """Return a mock Google API service that yields `items` from events().list()."""
    service = MagicMock()
    service.events().list().execute.return_value = {"items": items or []}
    return service


def _make_http_error(status_code: int = 403) -> "HttpError":
    from googleapiclient.errors import HttpError
    resp = MagicMock()
    resp.status = status_code
    return HttpError(resp=resp, content=b"Forbidden")


# ── Sample raw Google Calendar event dicts ────────────────────────────────────

TIMED_EVENT = {
    "id": "evt-timed-001",
    "summary": "Team standup",
    "status": "confirmed",
    "start": {"dateTime": "2026-08-24T09:00:00+09:00", "timeZone": "Asia/Tokyo"},
    "end":   {"dateTime": "2026-08-24T09:30:00+09:00", "timeZone": "Asia/Tokyo"},
    "location": "Zoom",
    "description": "Daily sync",
    "attendees": [
        {"email": "alice@example.com"},
        {"email": "bob@example.com"},
    ],
}

ALL_DAY_EVENT = {
    "id": "evt-allday-001",
    "summary": "Company holiday",
    "status": "confirmed",
    "start": {"date": "2026-08-24"},
    "end":   {"date": "2026-08-25"},
}

CANCELLED_EVENT = {
    "id": "evt-cancelled-001",
    "summary": "Cancelled meeting",
    "status": "cancelled",
    "start": {"dateTime": "2026-08-24T10:00:00Z"},
    "end":   {"dateTime": "2026-08-24T11:00:00Z"},
}

RECURRING_INSTANCE = {
    "id": "evt-recurring-inst",
    "summary": "Weekly sync",
    "status": "confirmed",
    "recurringEventId": "evt-recurring-base",
    "start": {"dateTime": "2026-08-24T14:00:00Z", "timeZone": "UTC"},
    "end":   {"dateTime": "2026-08-24T15:00:00Z", "timeZone": "UTC"},
}

RECURRING_DEFINITION = {
    "id": "evt-series-001",
    "summary": "Daily standup",
    "status": "confirmed",
    "recurrence": ["RRULE:FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR"],
    "start": {"dateTime": "2026-08-24T09:00:00Z", "timeZone": "UTC"},
    "end":   {"dateTime": "2026-08-24T09:30:00Z", "timeZone": "UTC"},
}

NO_SUMMARY_EVENT = {
    "id": "evt-nosummary-001",
    "status": "confirmed",
    "start": {"dateTime": "2026-08-24T11:00:00Z"},
    "end":   {"dateTime": "2026-08-24T12:00:00Z"},
}

MISSING_DATETIME_EVENT = {
    "id": "evt-nodatetime-001",
    "summary": "Broken event",
    "status": "confirmed",
    "start": {},
    "end":   {},
}


# ─────────────────────────────────────────────────────────────────────────────
# Provider interface compliance
# ─────────────────────────────────────────────────────────────────────────────

class TestProviderInterface:
    def test_is_subclass_of_calendar_provider(self):
        assert issubclass(GoogleCalendarProvider, CalendarProvider)

    def test_instantiation_requires_no_args(self):
        p = GoogleCalendarProvider()
        assert p is not None

    def test_default_calendar_id_is_primary(self):
        p = GoogleCalendarProvider()
        assert p._calendar_id == "primary"


# ─────────────────────────────────────────────────────────────────────────────
# Authentication — missing / invalid credentials
# ─────────────────────────────────────────────────────────────────────────────

class TestAuthentication:
    def test_no_token_no_secrets_raises_config_error(self, tmp_path):
        """Without a token file OR a secrets file, must raise GoogleCalendarConfigError."""
        provider = GoogleCalendarProvider(
            client_secrets_file="",
            token_file=str(tmp_path / "nonexistent_token.json"),
        )
        with pytest.raises(GoogleCalendarConfigError, match="not configured"):
            provider.get_events(USER_ID, TARGET)

    def test_secrets_file_path_set_but_not_found_raises_config_error(self, tmp_path):
        """Secrets path set but file doesn't exist → clear error."""
        provider = GoogleCalendarProvider(
            client_secrets_file=str(tmp_path / "missing_secret.json"),
            token_file=str(tmp_path / "nonexistent_token.json"),
        )
        with pytest.raises(GoogleCalendarConfigError, match="not found"):
            provider.get_events(USER_ID, TARGET)

    def test_google_libs_unavailable_raises_config_error(self):
        """If google-api-python-client is not installed, raise a clear error."""
        provider = GoogleCalendarProvider()
        with patch(
            "src.providers.google_calendar_provider._GOOGLE_LIBS_AVAILABLE", False
        ):
            with pytest.raises(GoogleCalendarConfigError, match="not installed"):
                provider.get_events(USER_ID, TARGET)

    def test_valid_token_used_no_oauth_flow(self, tmp_path):
        """Existing valid token → credentials loaded, no browser flow triggered."""
        token_file = tmp_path / "token.json"
        token_file.write_text("{}")  # file exists

        creds = _valid_creds()
        service = _mock_service([])

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.build", return_value=service), \
             patch("src.providers.google_calendar_provider.InstalledAppFlow") as MockFlow:

            MockCreds.from_authorized_user_file.return_value = creds

            provider = GoogleCalendarProvider(token_file=str(token_file))
            provider.get_events(USER_ID, TARGET)

            MockCreds.from_authorized_user_file.assert_called_once()
            MockFlow.from_client_secrets_file.assert_not_called()

    def test_expired_token_with_refresh_token_refreshes(self, tmp_path):
        """Expired token with refresh_token → calls creds.refresh(), saves new token."""
        token_file = tmp_path / "token.json"
        token_file.write_text("{}")

        creds = _expired_creds(has_refresh=True)
        service = _mock_service([])

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.build", return_value=service), \
             patch("src.providers.google_calendar_provider.Request") as MockRequest:

            MockCreds.from_authorized_user_file.return_value = creds

            provider = GoogleCalendarProvider(token_file=str(token_file))
            provider.get_events(USER_ID, TARGET)

            creds.refresh.assert_called_once_with(MockRequest())

    def test_expired_token_no_refresh_triggers_oauth_flow(self, tmp_path):
        """Expired token without refresh_token → starts the OAuth flow."""
        token_file = tmp_path / "token.json"
        token_file.write_text("{}")
        secrets_file = tmp_path / "client_secret.json"
        secrets_file.write_text("{}")  # must exist

        expired_creds = _expired_creds(has_refresh=False)
        new_creds = _valid_creds()
        service = _mock_service([])

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.InstalledAppFlow") as MockFlow, \
             patch("src.providers.google_calendar_provider.build", return_value=service):

            MockCreds.from_authorized_user_file.return_value = expired_creds
            mock_flow_instance = MagicMock()
            mock_flow_instance.run_local_server.return_value = new_creds
            MockFlow.from_client_secrets_file.return_value = mock_flow_instance

            provider = GoogleCalendarProvider(
                client_secrets_file=str(secrets_file),
                token_file=str(token_file),
            )
            provider.get_events(USER_ID, TARGET)

            MockFlow.from_client_secrets_file.assert_called_once()
            mock_flow_instance.run_local_server.assert_called_once()

    def test_fresh_oauth_flow_saves_token(self, tmp_path):
        """After the OAuth flow, token must be written to the token_file."""
        token_file = tmp_path / "new_token.json"
        secrets_file = tmp_path / "client_secret.json"
        secrets_file.write_text("{}")

        new_creds = _valid_creds()
        service = _mock_service([])

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.InstalledAppFlow") as MockFlow, \
             patch("src.providers.google_calendar_provider.build", return_value=service):

            # No existing token
            MockCreds.from_authorized_user_file.side_effect = FileNotFoundError
            mock_flow_instance = MagicMock()
            mock_flow_instance.run_local_server.return_value = new_creds
            MockFlow.from_client_secrets_file.return_value = mock_flow_instance

            provider = GoogleCalendarProvider(
                client_secrets_file=str(secrets_file),
                token_file=str(token_file),
            )
            provider.get_events(USER_ID, TARGET)

        assert token_file.exists(), "Token file must be created after OAuth flow"

    def test_corrupt_token_file_falls_back_to_oauth(self, tmp_path):
        """Malformed token file → logs warning and falls back to OAuth flow."""
        token_file = tmp_path / "corrupt_token.json"
        token_file.write_text("this is not valid json {{{{")
        secrets_file = tmp_path / "client_secret.json"
        secrets_file.write_text("{}")

        new_creds = _valid_creds()
        service = _mock_service([])

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.InstalledAppFlow") as MockFlow, \
             patch("src.providers.google_calendar_provider.build", return_value=service):

            MockCreds.from_authorized_user_file.side_effect = ValueError("bad JSON")
            mock_flow_instance = MagicMock()
            mock_flow_instance.run_local_server.return_value = new_creds
            MockFlow.from_client_secrets_file.return_value = mock_flow_instance

            provider = GoogleCalendarProvider(
                client_secrets_file=str(secrets_file),
                token_file=str(token_file),
            )
            provider.get_events(USER_ID, TARGET)

            # Fell back to OAuth flow
            MockFlow.from_client_secrets_file.assert_called_once()

    def test_token_value_not_in_exception_message(self, tmp_path):
        """Token JSON contents must never leak in exception messages."""
        token_file = tmp_path / "token.json"
        token_file.write_text('{"access_token": "SUPER_SECRET_TOKEN_XYZ"}')

        creds = _expired_creds(has_refresh=False)
        # No secrets file → will raise GoogleCalendarConfigError
        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds:
            MockCreds.from_authorized_user_file.return_value = creds
            provider = GoogleCalendarProvider(
                client_secrets_file="",
                token_file=str(token_file),
            )
            with pytest.raises(GoogleCalendarConfigError) as exc_info:
                provider.get_events(USER_ID, TARGET)
            assert "SUPER_SECRET_TOKEN_XYZ" not in str(exc_info.value)


# ─────────────────────────────────────────────────────────────────────────────
# Event retrieval
# ─────────────────────────────────────────────────────────────────────────────

class TestEventRetrieval:
    def _provider_with_events(self, tmp_path: Path, events: list[dict]) -> GoogleCalendarProvider:
        """Helper that creates a provider backed by valid credentials and given events."""
        token_file = tmp_path / "token.json"
        token_file.write_text("{}")

        self._creds = _valid_creds()
        self._service = _mock_service(events)
        self._creds_patcher = patch(
            "src.providers.google_calendar_provider.Credentials"
        )
        self._build_patcher = patch(
            "src.providers.google_calendar_provider.build",
            return_value=self._service,
        )
        MockCreds = self._creds_patcher.start()
        self._build_patcher.start()
        MockCreds.from_authorized_user_file.return_value = self._creds

        return GoogleCalendarProvider(token_file=str(token_file))

    def teardown_method(self):
        if hasattr(self, "_creds_patcher"):
            self._creds_patcher.stop()
        if hasattr(self, "_build_patcher"):
            self._build_patcher.stop()

    def test_returns_list_of_calendar_events(self, tmp_path):
        provider = self._provider_with_events(tmp_path, [TIMED_EVENT])
        events = provider.get_events(USER_ID, TARGET)
        assert isinstance(events, list)
        assert all(isinstance(e, CalendarEvent) for e in events)

    def test_empty_api_response_returns_empty_list(self, tmp_path):
        provider = self._provider_with_events(tmp_path, [])
        events = provider.get_events(USER_ID, TARGET)
        assert events == []

    def test_api_http_error_raises_api_error(self, tmp_path):
        token_file = tmp_path / "token.json"
        token_file.write_text("{}")

        creds = _valid_creds()
        failing_service = MagicMock()
        failing_service.events().list().execute.side_effect = _make_http_error(403)

        with patch("src.providers.google_calendar_provider.Credentials") as MockCreds, \
             patch("src.providers.google_calendar_provider.build", return_value=failing_service):

            MockCreds.from_authorized_user_file.return_value = creds
            provider = GoogleCalendarProvider(token_file=str(token_file))

            with pytest.raises(GoogleCalendarAPIError):
                provider.get_events(USER_ID, TARGET)

    def test_user_id_set_on_returned_events(self, tmp_path):
        provider = self._provider_with_events(tmp_path, [TIMED_EVENT])
        events = provider.get_events(USER_ID, TARGET)
        assert events[0].user_id == USER_ID

    def test_source_is_google_calendar(self, tmp_path):
        provider = self._provider_with_events(tmp_path, [TIMED_EVENT])
        events = provider.get_events(USER_ID, TARGET)
        assert events[0].source == "google_calendar"


# ─────────────────────────────────────────────────────────────────────────────
# Event conversion
# ─────────────────────────────────────────────────────────────────────────────

class TestEventConversion:
    """Tests for _convert_event — called directly to isolate conversion logic."""

    def setup_method(self):
        self.provider = GoogleCalendarProvider(user_timezone="UTC")

    # ── Timed event ───────────────────────────────────────────────────────────

    def test_timed_event_basic_fields(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.title == "Team standup"
        assert event.event_id == "evt-timed-001"
        assert event.external_id == "evt-timed-001"
        assert event.is_all_day is False

    def test_timed_event_preserves_iso_datetime(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.start_time == "2026-08-24T09:00:00+09:00"
        assert event.end_time == "2026-08-24T09:30:00+09:00"

    def test_timed_event_timezone_from_start(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.timezone == "Asia/Tokyo"

    def test_timed_event_location_and_description(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.location == "Zoom"
        assert event.description == "Daily sync"

    def test_timed_event_attendees(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert "alice@example.com" in event.attendees
        assert "bob@example.com" in event.attendees

    # ── All-day event ─────────────────────────────────────────────────────────

    def test_all_day_event_detected(self):
        event = self.provider._convert_event(ALL_DAY_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.is_all_day is True

    def test_all_day_event_start_time_converted_to_midnight(self):
        event = self.provider._convert_event(ALL_DAY_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.start_time == "2026-08-24T00:00:00"

    def test_all_day_event_end_time_is_next_day_midnight(self):
        event = self.provider._convert_event(ALL_DAY_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.end_time == "2026-08-25T00:00:00"

    def test_all_day_event_timezone_is_utc(self):
        event = self.provider._convert_event(ALL_DAY_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.timezone == "UTC"

    # ── Cancelled event ───────────────────────────────────────────────────────

    def test_cancelled_event_returns_none(self):
        result = self.provider._convert_event(CANCELLED_EVENT, USER_ID, TARGET)
        assert result is None

    # ── Recurring events ──────────────────────────────────────────────────────

    def test_recurring_instance_is_recurring(self):
        event = self.provider._convert_event(RECURRING_INSTANCE, USER_ID, TARGET)
        assert event is not None
        assert event.is_recurring is True

    def test_recurring_definition_is_recurring(self):
        event = self.provider._convert_event(RECURRING_DEFINITION, USER_ID, TARGET)
        assert event is not None
        assert event.is_recurring is True

    def test_rrule_stripped_of_prefix(self):
        event = self.provider._convert_event(RECURRING_DEFINITION, USER_ID, TARGET)
        assert event is not None
        # Our model stores the rule without "RRULE:" prefix
        assert event.recurrence_rule == "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR"
        assert not event.recurrence_rule.startswith("RRULE:")

    def test_non_recurring_event_is_not_recurring(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.is_recurring is False

    # ── Edge cases ────────────────────────────────────────────────────────────

    def test_no_summary_uses_default_title(self):
        event = self.provider._convert_event(NO_SUMMARY_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.title == "(No title)"

    def test_empty_summary_uses_default_title(self):
        raw = dict(TIMED_EVENT, summary="")
        event = self.provider._convert_event(raw, USER_ID, TARGET)
        assert event is not None
        assert event.title == "(No title)"

    def test_missing_datetime_returns_none(self):
        result = self.provider._convert_event(MISSING_DATETIME_EVENT, USER_ID, TARGET)
        assert result is None

    def test_bad_start_time_returns_none(self):
        bad = {
            "id": "bad-001",
            "summary": "Bad event",
            "status": "confirmed",
            "start": {"dateTime": "not-a-date"},
            "end":   {"dateTime": "not-a-date"},
        }
        result = self.provider._convert_event(bad, USER_ID, TARGET)
        assert result is None

    def test_fallback_to_user_timezone_when_no_event_timezone(self):
        raw = {
            "id": "evt-notz",
            "summary": "No timezone",
            "status": "confirmed",
            "start": {"dateTime": "2026-08-24T09:00:00"},  # no timeZone key
            "end":   {"dateTime": "2026-08-24T10:00:00"},
        }
        provider = GoogleCalendarProvider(user_timezone="America/New_York")
        event = provider._convert_event(raw, USER_ID, TARGET)
        assert event is not None
        assert event.timezone == "America/New_York"

    def test_attendees_list_empty_when_none(self):
        raw = dict(TIMED_EVENT)
        del raw["attendees"]
        event = self.provider._convert_event(raw, USER_ID, TARGET)
        assert event is not None
        assert event.attendees == []

    def test_external_id_matches_event_id(self):
        event = self.provider._convert_event(TIMED_EVENT, USER_ID, TARGET)
        assert event is not None
        assert event.external_id == event.event_id


# ─────────────────────────────────────────────────────────────────────────────
# Timezone handling
# ─────────────────────────────────────────────────────────────────────────────

class TestTimezoneHandling:
    def test_day_bounds_utc_fallback_on_unknown_timezone(self):
        """Unknown timezone string should fall back to UTC bounds without raising."""
        provider = GoogleCalendarProvider(user_timezone="Not/ATimezone")
        time_min, time_max = provider._day_bounds_utc(TARGET)
        assert "2026-08-24" in time_min
        assert "2026-08-24" in time_max

    def test_day_bounds_utc_for_utc_timezone(self):
        provider = GoogleCalendarProvider(user_timezone="UTC")
        time_min, time_max = provider._day_bounds_utc(TARGET)
        assert "2026-08-24" in time_min
        assert "2026-08-24" in time_max

    def test_day_bounds_utc_for_tokyo_earlier_than_utc(self):
        """Tokyo is UTC+9, so UTC start of the Tokyo day is 15:00 the prior day."""
        provider = GoogleCalendarProvider(user_timezone="Asia/Tokyo")
        time_min, _ = provider._day_bounds_utc(TARGET)
        # UTC equivalent of 2026-08-24T00:00:00+09:00 is 2026-08-23T15:00:00+00:00
        assert "2026-08-23" in time_min

    def test_day_bounds_returns_two_strings(self):
        provider = GoogleCalendarProvider(user_timezone="UTC")
        result = provider._day_bounds_utc(TARGET)
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], str)
        assert isinstance(result[1], str)


# ─────────────────────────────────────────────────────────────────────────────
# Provider selection (factory + config)
# ─────────────────────────────────────────────────────────────────────────────

class TestProviderFactory:
    def test_factory_returns_mock_by_default(self):
        from src.providers.calendar_provider import get_calendar_provider
        # get_settings is imported lazily inside get_calendar_provider() so we
        # must patch it at the source module, not at the call site.
        with patch("src.config.get_settings") as mock_gs:
            mock_gs.return_value = MagicMock(calendar_provider="mock")
            provider = get_calendar_provider()
        from src.providers.calendar_provider import MockCalendarProvider
        assert isinstance(provider, MockCalendarProvider)

    def test_factory_returns_google_when_configured(self):
        from src.providers.calendar_provider import get_calendar_provider
        mock_s = MagicMock()
        mock_s.calendar_provider = "google"
        mock_s.google_client_secrets_file = ""
        mock_s.google_token_file = "google_token.json"

        with patch("src.config.get_settings", return_value=mock_s), \
             patch("src.providers.user_provider.MockUserProvider") as MockUP:
            mock_user = MagicMock()
            mock_user.preferences.timezone = "Asia/Tokyo"
            MockUP().get_user.return_value = mock_user
            provider = get_calendar_provider()

        assert isinstance(provider, GoogleCalendarProvider)

    def test_config_calendar_provider_default_is_mock(self):
        from src.config import Settings
        s = Settings()
        assert s.calendar_provider == "mock"

    def test_config_google_token_file_has_default(self):
        from src.config import Settings
        s = Settings()
        assert s.google_token_file == "google_token.json"
