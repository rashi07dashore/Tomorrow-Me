"""
Google Calendar provider — real OAuth 2.0 integration.

Architecture:
  Google Calendar API
  ↓
  GoogleCalendarProvider   (this file)
  ↓
  CalendarProvider interface
  ↓
  TomorrowContext → Agent

No Google-specific objects ever leave this module.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from typing import Optional

from src.models.calendar_event import CalendarEvent
from src.providers.calendar_provider import CalendarProvider
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ── Optional Google library import ────────────────────────────────────────────
# Kept at module level so tests can patch cleanly.
# If the library is absent the provider raises a clear error on first use.
try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    _GOOGLE_LIBS_AVAILABLE = True
except ImportError:
    _GOOGLE_LIBS_AVAILABLE = False


# ── Exceptions ────────────────────────────────────────────────────────────────

class GoogleCalendarConfigError(Exception):
    """Raised when OAuth credentials are missing or invalid."""


class GoogleCalendarAPIError(Exception):
    """Raised when the Google Calendar API returns an error."""


# ── Provider ──────────────────────────────────────────────────────────────────

class GoogleCalendarProvider(CalendarProvider):
    """
    Fetches calendar events from Google Calendar via the Calendar API v3.

    Authentication:
    - First run: opens the OAuth browser flow and saves a token to `token_file`.
    - Subsequent runs: loads the token; refreshes automatically if expired.
    - Token contents are never written to logs.

    Args:
        client_secrets_file: Path to the OAuth 2.0 client secret JSON downloaded
            from Google Cloud Console.
        token_file: Path where the OAuth token is stored after authentication.
        calendar_id: Google Calendar ID to query (default: "primary").
        user_timezone: IANA timezone string used to compute day boundaries.
            Defaults to "UTC"; set to the user's local timezone for accurate results.
    """

    SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

    def __init__(
        self,
        client_secrets_file: str = "",
        token_file: str = "google_token.json",
        calendar_id: str = "primary",
        user_timezone: str = "UTC",
    ) -> None:
        self._client_secrets_file = client_secrets_file
        self._token_file = token_file
        self._calendar_id = calendar_id
        self._user_timezone = user_timezone

    # ── CalendarProvider interface ────────────────────────────────────────────

    def get_events(self, user_id: str, target_date: date) -> list[CalendarEvent]:
        """Return domain CalendarEvent objects for target_date."""
        if not _GOOGLE_LIBS_AVAILABLE:
            raise GoogleCalendarConfigError(
                "Google Calendar libraries are not installed. "
                "Run: pip install google-api-python-client google-auth-oauthlib"
            )
        try:
            creds = self._get_credentials()
            service = self._build_service(creds)
            raw_events = self._fetch_events(service, target_date)
        except GoogleCalendarConfigError:
            raise
        except Exception as exc:
            raise GoogleCalendarAPIError(
                f"Failed to fetch Google Calendar events: {exc}"
            ) from exc

        events: list[CalendarEvent] = []
        for raw in raw_events:
            event = self._convert_event(raw, user_id, target_date)
            if event is not None:
                events.append(event)

        logger.info(
            "GoogleCalendarProvider: fetched %d events for %s", len(events), target_date
        )
        return events

    # ── Authentication ────────────────────────────────────────────────────────

    def _get_credentials(self) -> "Credentials":
        """
        Load, refresh, or acquire OAuth credentials.
        Token contents are never written to logs.
        """
        creds: Optional[Credentials] = None

        # 1. Try loading an existing token
        if os.path.exists(self._token_file):
            try:
                creds = Credentials.from_authorized_user_file(
                    self._token_file, self.SCOPES
                )
                logger.debug("Loaded OAuth token from %s", self._token_file)
            except Exception as exc:
                # Token file exists but is malformed / wrong format
                logger.warning(
                    "Could not load OAuth token from %s (%s) — re-authenticating",
                    self._token_file,
                    type(exc).__name__,
                )
                creds = None

        # 2. Refresh if expired — return immediately on success so we never
        #    fall into the OAuth flow after a valid refresh.
        if creds and not creds.valid:
            if creds.expired and creds.refresh_token:
                logger.info("Refreshing expired Google OAuth token")
                try:
                    creds.refresh(Request())
                    self._save_token(creds)
                    return creds
                except Exception as exc:
                    logger.warning("Token refresh failed (%s) — re-authenticating", exc)
                    creds = None

        # 3. Full OAuth flow when no valid/refreshable credentials exist
        if not creds or not creds.valid:
            if not self._client_secrets_file:
                raise GoogleCalendarConfigError(
                    "Google OAuth credentials not configured.\n"
                    "Set GOOGLE_CLIENT_SECRETS_FILE in your .env to the path of your\n"
                    "client_secret_*.json file downloaded from Google Cloud Console.\n"
                    "See README.md → 'Google Calendar Setup' for step-by-step instructions."
                )
            if not os.path.exists(self._client_secrets_file):
                raise GoogleCalendarConfigError(
                    f"Google OAuth credentials file not found: {self._client_secrets_file!r}\n"
                    "Download the file from Google Cloud Console → APIs & Services → Credentials."
                )

            logger.info(
                "Starting Google OAuth flow — a browser window will open for authentication"
            )
            flow = InstalledAppFlow.from_client_secrets_file(
                self._client_secrets_file, self.SCOPES
            )
            creds = flow.run_local_server(port=0)
            self._save_token(creds)

        return creds

    def _save_token(self, creds: "Credentials") -> None:
        """Persist the token to disk. Logs the filename only — never the token value."""
        try:
            with open(self._token_file, "w") as fh:
                fh.write(creds.to_json())
            logger.info("OAuth token saved to %s", self._token_file)
        except OSError as exc:
            logger.warning(
                "Could not save OAuth token to %s: %s", self._token_file, exc
            )

    # ── Service construction ──────────────────────────────────────────────────

    def _build_service(self, creds: "Credentials"):  # type: ignore[return]
        """Build the googleapiclient service object."""
        return build("calendar", "v3", credentials=creds)

    # ── Event fetching ────────────────────────────────────────────────────────

    def _day_bounds_utc(self, target_date: date) -> tuple[str, str]:
        """
        Return RFC 3339 time bounds that cover the full target_date in the user's
        timezone.  Uses `zoneinfo` (Python 3.9 stdlib) with graceful fallback to UTC.
        """
        from datetime import timezone as _tz

        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(self._user_timezone)
            day_start = datetime(
                target_date.year, target_date.month, target_date.day, 0, 0, 0, tzinfo=tz
            )
            day_end = datetime(
                target_date.year, target_date.month, target_date.day, 23, 59, 59, tzinfo=tz
            )
            return (
                day_start.astimezone(_tz.utc).isoformat(),
                day_end.astimezone(_tz.utc).isoformat(),
            )
        except Exception:
            # ZoneInfo key not found or zoneinfo not available — fall back to UTC
            return (
                f"{target_date.isoformat()}T00:00:00Z",
                f"{target_date.isoformat()}T23:59:59Z",
            )

    def _fetch_events(self, service, target_date: date) -> list[dict]:
        """Call the Calendar API and return the raw event list."""
        time_min, time_max = self._day_bounds_utc(target_date)
        logger.debug(
            "Fetching events for calendar=%s, timeMin=%s, timeMax=%s",
            self._calendar_id,
            time_min,
            time_max,
        )
        try:
            result = (
                service.events()
                .list(
                    calendarId=self._calendar_id,
                    timeMin=time_min,
                    timeMax=time_max,
                    singleEvents=True,   # expand recurring events into instances
                    orderBy="startTime",
                    maxResults=250,
                )
                .execute()
            )
        except HttpError as exc:
            raise GoogleCalendarAPIError(
                f"Google Calendar API error: HTTP {exc.status_code}"
            ) from exc

        return result.get("items", [])

    # ── Event conversion ──────────────────────────────────────────────────────

    def _convert_event(
        self, raw: dict, user_id: str, target_date: date
    ) -> Optional[CalendarEvent]:
        """
        Convert a raw Google Calendar API event dict into a CalendarEvent domain object.

        Returns None for cancelled events or events that cannot be parsed.
        Google-specific dict structure never leaks beyond this method.
        """
        # Skip cancelled events
        if raw.get("status") == "cancelled":
            return None

        start = raw.get("start", {})
        end = raw.get("end", {})

        is_all_day = "date" in start and "dateTime" not in start

        if is_all_day:
            # All-day events use a date string — convert to midnight datetime for our model
            start_date_str = start.get("date", target_date.isoformat())
            end_date_str = end.get("date", start_date_str)
            start_time = f"{start_date_str}T00:00:00"
            end_time = f"{end_date_str}T00:00:00"
            event_tz = "UTC"
        else:
            start_time = start.get("dateTime", "")
            end_time = end.get("dateTime", "")
            # Prefer start timezone; fall back to end timezone; then user timezone
            event_tz = (
                start.get("timeZone")
                or end.get("timeZone")
                or self._user_timezone
            )

        if not start_time or not end_time:
            logger.warning(
                "Skipping event %r — missing start/end time",
                raw.get("id", "?"),
            )
            return None

        # Recurrence: instances carry recurringEventId; definitions carry a recurrence array
        recurrence_list: list[str] = raw.get("recurrence", [])
        recurrence_rule = ""
        for r in recurrence_list:
            if r.startswith("RRULE:"):
                recurrence_rule = r[6:]  # strip the "RRULE:" prefix
                break

        is_recurring = bool(raw.get("recurringEventId") or recurrence_list)

        # Attendees — include all, the user can filter downstream
        attendees = [
            a["email"] for a in raw.get("attendees", []) if "email" in a
        ]

        event_id = raw.get("id", "")

        try:
            return CalendarEvent(
                event_id=event_id,
                user_id=user_id,
                title=raw.get("summary") or "(No title)",
                start_time=start_time,
                end_time=end_time,
                timezone=event_tz,
                location=raw.get("location", ""),
                description=raw.get("description", ""),
                is_all_day=is_all_day,
                attendees=attendees,
                is_recurring=is_recurring,
                recurrence_rule=recurrence_rule,
                source="google_calendar",
                external_id=event_id,
            )
        except Exception as exc:
            logger.warning(
                "Failed to build CalendarEvent from Google event %r: %s",
                event_id,
                exc,
            )
            return None
