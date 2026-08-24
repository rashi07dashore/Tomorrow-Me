"""Tests for the Weather domain model."""
import pytest

from src.models.weather import TemperatureUnit, Weather


def _weather(**kwargs) -> Weather:
    defaults = dict(
        date="2026-08-24",
        condition="Sunny",
        temperature_high=25.0,
        temperature_low=15.0,
    )
    defaults.update(kwargs)
    return Weather(**defaults)


def test_defaults():
    w = _weather()
    assert w.temperature_unit == TemperatureUnit.CELSIUS
    assert w.precipitation_chance == 0.0
    assert w.alerts == []
    assert w.has_weather_warning is False


def test_invalid_date():
    with pytest.raises(Exception):
        _weather(date="24/08/2026")


def test_invalid_sunrise_format():
    with pytest.raises(Exception):
        _weather(sunrise="6:42am")


def test_valid_sunrise():
    w = _weather(sunrise="06:42", sunset="19:15")
    assert w.sunrise == "06:42"
    assert w.sunset == "19:15"


def test_precipitation_chance_out_of_range():
    with pytest.raises(Exception):
        _weather(precipitation_chance=1.5)


def test_has_weather_warning_from_alerts():
    w = _weather(alerts=["Heavy rain warning"])
    assert w.has_weather_warning is True


def test_has_weather_warning_from_high_precipitation():
    w = _weather(precipitation_chance=0.8)
    assert w.has_weather_warning is True


def test_no_warning():
    w = _weather(precipitation_chance=0.2)
    assert w.has_weather_warning is False


def test_fahrenheit_unit():
    w = _weather(temperature_unit=TemperatureUnit.FAHRENHEIT, temperature_high=77.0, temperature_low=59.0)
    assert w.temperature_unit == "F"


def test_dynamo_roundtrip():
    w = _weather(
        timezone="America/New_York",
        precipitation_chance=0.4,
        humidity=0.7,
        wind_speed=15.0,
        sunrise="06:30",
        sunset="20:00",
        alerts=["High wind advisory"],
    )
    item = w.to_dynamo()
    restored = Weather.from_dynamo(item)
    assert restored.precipitation_chance == 0.4
    assert restored.alerts == ["High wind advisory"]
    assert restored.timezone == "America/New_York"
