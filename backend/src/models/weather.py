from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from src.models._compat import StrEnum


class TemperatureUnit(StrEnum):
    CELSIUS = "C"
    FAHRENHEIT = "F"


class Weather(BaseModel):
    """Daily weather forecast for the target date."""

    date: str               # YYYY-MM-DD
    timezone: str = "UTC"   # IANA timezone for which this forecast applies
    condition: str          # Human-readable condition string, e.g. "Partly cloudy"
    condition_code: str = ""  # Provider-specific code (e.g. WMO code)

    temperature_high: float
    temperature_low: float
    temperature_unit: TemperatureUnit = TemperatureUnit.CELSIUS

    # Precipitation
    precipitation_chance: float = Field(default=0.0, ge=0.0, le=1.0)  # 0.0–1.0
    precipitation_mm: float = Field(default=0.0, ge=0.0)

    # Humidity & wind
    humidity: float = Field(default=0.0, ge=0.0, le=1.0)  # 0.0–1.0
    wind_speed: float = Field(default=0.0, ge=0.0)
    wind_unit: str = "km/h"
    wind_direction: str = ""   # e.g. "NW"

    # Daylight — HH:MM strings in local time
    sunrise: Optional[str] = None
    sunset: Optional[str] = None

    # Alerts
    alerts: list[str] = Field(default_factory=list)

    @field_validator("date")
    @classmethod
    def _validate_date(cls, v: str) -> str:
        from datetime import date
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError(f"date must be YYYY-MM-DD, got {v!r}") from exc
        return v

    @field_validator("sunrise", "sunset")
    @classmethod
    def _validate_time_str(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        parts = v.split(":")
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            raise ValueError(f"Expected HH:MM, got {v!r}")
        return v

    @property
    def has_weather_warning(self) -> bool:
        return bool(self.alerts) or self.precipitation_chance >= 0.7

    def to_dynamo(self) -> dict[str, Any]:
        return self.model_dump()

    @classmethod
    def from_dynamo(cls, item: dict[str, Any]) -> Weather:
        return cls.model_validate(item)
