"""Weather data provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from src.models.weather import Weather


class WeatherProvider(ABC):
    @abstractmethod
    def get_forecast(self, timezone: str, target_date: date) -> Weather: ...


def get_weather_provider() -> WeatherProvider:
    """
    Return the configured WeatherProvider based on WEATHER_PROVIDER env var.

    "mock"      → MockWeatherProvider  (default; no network calls)
    "openmeteo" → OpenMeteoWeatherProvider  (free; no API key required)
    """
    from src.config import get_settings

    settings = get_settings()
    if settings.weather_provider == "openmeteo":
        from src.providers.open_meteo_weather_provider import OpenMeteoWeatherProvider
        return OpenMeteoWeatherProvider(location=settings.weather_location or "Tokyo")
    return MockWeatherProvider()


class MockWeatherProvider(WeatherProvider):
    """
    Returns realistic Tokyo-area weather for the target date.
    Includes moderate rain chance so precipitation appears in the briefing.
    """

    def get_forecast(self, timezone: str, target_date: date) -> Weather:
        return Weather(
            date=target_date.isoformat(),
            timezone=timezone,
            condition="Partly cloudy with afternoon showers",
            condition_code="1063",
            temperature_high=28.5,
            temperature_low=22.0,
            precipitation_chance=0.45,
            precipitation_mm=6.2,
            humidity=0.78,
            wind_speed=18.0,
            wind_unit="km/h",
            wind_direction="SE",
            sunrise="05:28",
            sunset="18:42",
            alerts=[],
        )
