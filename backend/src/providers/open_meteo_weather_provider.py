"""
Real weather provider using the Open-Meteo API.

Open-Meteo is completely free and requires no API key.
Docs: https://open-meteo.com/en/docs

Flow:
  1. Geocode location string → (latitude, longitude) via geocoding API.
  2. Fetch daily forecast for target_date from forecast API.
  3. Convert raw response into Weather domain model.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from typing import Optional

from src.models.weather import TemperatureUnit, Weather
from src.providers.weather_provider import WeatherProvider
from src.utils.logger import get_logger

logger = get_logger(__name__)

# WMO Weather Interpretation Codes → human-readable conditions
_WMO_CONDITIONS: dict[int, str] = {
    0:  "Clear sky",
    1:  "Mainly clear",
    2:  "Partly cloudy",
    3:  "Overcast",
    45: "Fog",
    48: "Freezing fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_TIMEOUT = 10  # seconds


class OpenMeteoWeatherProvider(WeatherProvider):
    """
    Fetches real weather data from Open-Meteo.
    No API key required.

    Args:
        location: City name passed to Open-Meteo's geocoding API (e.g. "Tokyo").
    """

    def __init__(self, location: str = "Tokyo") -> None:
        self._location = location
        self._lat: Optional[float] = None
        self._lon: Optional[float] = None

    def get_forecast(self, timezone: str, target_date: date) -> Weather:
        lat, lon = self._resolve_coordinates()
        raw = self._fetch_forecast(lat, lon, timezone, target_date)
        return self._convert(raw, timezone, target_date)

    # ── Private ───────────────────────────────────────────────────────────────

    def _resolve_coordinates(self) -> tuple[float, float]:
        """Geocode location name → (lat, lon). Result is cached per instance."""
        if self._lat is not None and self._lon is not None:
            return self._lat, self._lon

        params = urllib.parse.urlencode(
            {"name": self._location, "count": "1", "language": "en", "format": "json"}
        )
        url = f"{_GEOCODING_URL}?{params}"
        logger.debug("Geocoding %r via %s", self._location, url)

        try:
            with urllib.request.urlopen(url, timeout=_TIMEOUT) as resp:
                data = json.loads(resp.read())
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Geocoding failed for location {self._location!r}: {exc}"
            ) from exc

        results = data.get("results", [])
        if not results:
            raise ValueError(
                f"Location {self._location!r} not found by Open-Meteo geocoding API."
            )

        self._lat = float(results[0]["latitude"])
        self._lon = float(results[0]["longitude"])
        logger.debug(
            "Resolved %r → lat=%.4f, lon=%.4f", self._location, self._lat, self._lon
        )
        return self._lat, self._lon

    def _fetch_forecast(
        self, lat: float, lon: float, timezone: str, target_date: date
    ) -> dict:
        date_str = target_date.isoformat()
        params = urllib.parse.urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "daily": ",".join([
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "precipitation_probability_max",
                    "weathercode",
                    "windspeed_10m_max",
                    "winddirection_10m_dominant",
                    "sunrise",
                    "sunset",
                ]),
                "timezone": timezone,
                "start_date": date_str,
                "end_date": date_str,
                "wind_speed_unit": "kmh",
                "temperature_unit": "celsius",
                "timeformat": "iso8601",
            }
        )
        url = f"{_FORECAST_URL}?{params}"
        logger.debug("Fetching forecast from %s", url)

        try:
            with urllib.request.urlopen(url, timeout=_TIMEOUT) as resp:
                return json.loads(resp.read())
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Open-Meteo forecast API error: {exc}"
            ) from exc

    @staticmethod
    def _convert(raw: dict, timezone: str, target_date: date) -> Weather:
        daily = raw.get("daily", {})

        def _first(key: str, default=None):
            vals = daily.get(key, [])
            return vals[0] if vals else default

        wmo_code = _first("weathercode", 0)
        condition = _WMO_CONDITIONS.get(int(wmo_code), f"Code {wmo_code}")

        precip_pct = _first("precipitation_probability_max", 0) or 0
        precip_chance = round(float(precip_pct) / 100.0, 3)

        wind_dir = _first("winddirection_10m_dominant")
        wind_dir_str = _degrees_to_compass(wind_dir) if wind_dir is not None else ""

        sunrise_raw = _first("sunrise", "")
        sunset_raw = _first("sunset", "")

        return Weather(
            date=target_date.isoformat(),
            timezone=timezone,
            condition=condition,
            condition_code=str(wmo_code),
            temperature_high=float(_first("temperature_2m_max", 0)),
            temperature_low=float(_first("temperature_2m_min", 0)),
            temperature_unit=TemperatureUnit.CELSIUS,
            precipitation_chance=precip_chance,
            wind_speed=float(_first("windspeed_10m_max", 0)),
            wind_unit="km/h",
            wind_direction=wind_dir_str,
            sunrise=_extract_time(sunrise_raw),
            sunset=_extract_time(sunset_raw),
        )


def _extract_time(iso_str: str) -> Optional[str]:
    """Extract HH:MM from an ISO datetime string like '2026-08-24T05:28'."""
    if not iso_str:
        return None
    try:
        return iso_str[11:16]
    except (IndexError, TypeError):
        return None


def _degrees_to_compass(degrees: float) -> str:
    """Convert wind bearing in degrees to a compass direction abbreviation."""
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    idx = int((float(degrees) + 22.5) / 45.0) % 8
    return dirs[idx]
