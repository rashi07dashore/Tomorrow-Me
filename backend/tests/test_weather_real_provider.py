"""
Tests for the Open-Meteo weather provider and the weather provider factory.
All HTTP calls are mocked — no real network calls, no API key required.
"""
from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.models.weather import TemperatureUnit, Weather
from src.providers.open_meteo_weather_provider import (
    OpenMeteoWeatherProvider,
    _degrees_to_compass,
    _extract_time,
)
from src.providers.weather_provider import WeatherProvider, get_weather_provider

TARGET = date(2026, 8, 24)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — fake API responses
# ─────────────────────────────────────────────────────────────────────────────

def _geocoding_response(name="Tokyo", lat=35.6895, lon=139.6917):
    return json.dumps({
        "results": [{"id": 1, "name": name, "latitude": lat, "longitude": lon}]
    }).encode()


def _forecast_response(
    wmo_code=2,
    temp_max=28.5,
    temp_min=22.0,
    precip_pct=45,
    wind=18.0,
    wind_dir=135.0,
    sunrise="2026-08-24T05:28",
    sunset="2026-08-24T18:42",
):
    return json.dumps({
        "daily": {
            "time": ["2026-08-24"],
            "weathercode": [wmo_code],
            "temperature_2m_max": [temp_max],
            "temperature_2m_min": [temp_min],
            "precipitation_probability_max": [precip_pct],
            "windspeed_10m_max": [wind],
            "winddirection_10m_dominant": [wind_dir],
            "sunrise": [sunrise],
            "sunset": [sunset],
        }
    }).encode()


def _mock_urlopen(geocoding_body: bytes, forecast_body: bytes):
    """Patch urllib.request.urlopen to return geocoding then forecast responses."""
    geo_resp = MagicMock()
    geo_resp.read.return_value = geocoding_body
    geo_resp.__enter__ = lambda s: s
    geo_resp.__exit__ = MagicMock(return_value=False)

    fc_resp = MagicMock()
    fc_resp.read.return_value = forecast_body
    fc_resp.__enter__ = lambda s: s
    fc_resp.__exit__ = MagicMock(return_value=False)

    mock = MagicMock(side_effect=[geo_resp, fc_resp])
    return patch(
        "src.providers.open_meteo_weather_provider.urllib.request.urlopen", mock
    )


# ─────────────────────────────────────────────────────────────────────────────
# Provider interface
# ─────────────────────────────────────────────────────────────────────────────

class TestProviderInterface:
    def test_is_subclass_of_weather_provider(self):
        assert issubclass(OpenMeteoWeatherProvider, WeatherProvider)

    def test_default_location_is_tokyo(self):
        p = OpenMeteoWeatherProvider()
        assert p._location == "Tokyo"

    def test_custom_location(self):
        p = OpenMeteoWeatherProvider(location="London")
        assert p._location == "London"


# ─────────────────────────────────────────────────────────────────────────────
# Successful forecast
# ─────────────────────────────────────────────────────────────────────────────

class TestForecastRetrieval:
    def test_returns_weather_object(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response()
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("Asia/Tokyo", TARGET)
        assert isinstance(w, Weather)

    def test_date_matches_target(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response()
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("Asia/Tokyo", TARGET)
        assert w.date == TARGET.isoformat()

    def test_timezone_stored(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response()
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("Asia/Tokyo", TARGET)
        assert w.timezone == "Asia/Tokyo"

    def test_temperature_values(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(temp_max=30.0, temp_min=20.0)
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert w.temperature_high == 30.0
        assert w.temperature_low == 20.0

    def test_precipitation_chance_converted_to_fraction(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(precip_pct=60)
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert abs(w.precipitation_chance - 0.6) < 0.001

    def test_condition_from_wmo_code(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(wmo_code=63)
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert "Moderate rain" in w.condition

    def test_sunrise_extracted(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(sunrise="2026-08-24T05:28")
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert w.sunrise == "05:28"

    def test_sunset_extracted(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(sunset="2026-08-24T18:42")
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert w.sunset == "18:42"

    def test_wind_direction_as_compass(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response(wind_dir=135.0)
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert w.wind_direction == "SE"

    def test_temperature_unit_is_celsius(self):
        with _mock_urlopen(
            _geocoding_response(), _forecast_response()
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            w = p.get_forecast("UTC", TARGET)
        assert w.temperature_unit == TemperatureUnit.CELSIUS

    def test_geocoding_result_cached(self):
        """Second call should reuse cached coordinates — only one geocoding call."""
        import urllib.request as url_mod
        geo_resp = MagicMock()
        geo_resp.read.return_value = _geocoding_response()
        geo_resp.__enter__ = lambda s: s
        geo_resp.__exit__ = MagicMock(return_value=False)

        fc_resp1 = MagicMock()
        fc_resp1.read.return_value = _forecast_response()
        fc_resp1.__enter__ = lambda s: s
        fc_resp1.__exit__ = MagicMock(return_value=False)

        fc_resp2 = MagicMock()
        fc_resp2.read.return_value = _forecast_response()
        fc_resp2.__enter__ = lambda s: s
        fc_resp2.__exit__ = MagicMock(return_value=False)

        # Three calls: geo, forecast1, forecast2
        mock = MagicMock(side_effect=[geo_resp, fc_resp1, fc_resp2])
        with patch(
            "src.providers.open_meteo_weather_provider.urllib.request.urlopen", mock
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            p.get_forecast("UTC", TARGET)
            p.get_forecast("UTC", date(2026, 8, 25))
        # Only 3 calls total (1 geocoding + 2 forecasts), not 4 (2+2)
        assert mock.call_count == 3


# ─────────────────────────────────────────────────────────────────────────────
# Error handling
# ─────────────────────────────────────────────────────────────────────────────

class TestErrorHandling:
    def test_geocoding_failure_raises_runtime_error(self):
        import urllib.error
        with patch(
            "src.providers.open_meteo_weather_provider.urllib.request.urlopen",
            side_effect=urllib.error.URLError("timeout"),
        ):
            p = OpenMeteoWeatherProvider(location="Nowhere")
            with pytest.raises(RuntimeError, match="Geocoding failed"):
                p.get_forecast("UTC", TARGET)

    def test_unknown_location_raises_value_error(self):
        empty_geo = json.dumps({"results": []}).encode()
        resp = MagicMock()
        resp.read.return_value = empty_geo
        resp.__enter__ = lambda s: s
        resp.__exit__ = MagicMock(return_value=False)
        with patch(
            "src.providers.open_meteo_weather_provider.urllib.request.urlopen",
            return_value=resp,
        ):
            p = OpenMeteoWeatherProvider(location="XYZNotACity")
            with pytest.raises(ValueError, match="not found"):
                p.get_forecast("UTC", TARGET)

    def test_forecast_api_failure_raises_runtime_error(self):
        import urllib.error
        geo_resp = MagicMock()
        geo_resp.read.return_value = _geocoding_response()
        geo_resp.__enter__ = lambda s: s
        geo_resp.__exit__ = MagicMock(return_value=False)

        with patch(
            "src.providers.open_meteo_weather_provider.urllib.request.urlopen",
            side_effect=[geo_resp, urllib.error.URLError("timeout")],
        ):
            p = OpenMeteoWeatherProvider(location="Tokyo")
            with pytest.raises(RuntimeError, match="Open-Meteo forecast API error"):
                p.get_forecast("UTC", TARGET)


# ─────────────────────────────────────────────────────────────────────────────
# Helper functions
# ─────────────────────────────────────────────────────────────────────────────

class TestHelpers:
    def test_extract_time_valid(self):
        assert _extract_time("2026-08-24T05:28") == "05:28"

    def test_extract_time_empty(self):
        assert _extract_time("") is None

    def test_extract_time_none(self):
        assert _extract_time(None) is None

    def test_degrees_north(self):
        assert _degrees_to_compass(0) == "N"
        assert _degrees_to_compass(360) == "N"

    def test_degrees_east(self):
        assert _degrees_to_compass(90) == "E"

    def test_degrees_south(self):
        assert _degrees_to_compass(180) == "S"

    def test_degrees_west(self):
        assert _degrees_to_compass(270) == "W"

    def test_degrees_se(self):
        assert _degrees_to_compass(135) == "SE"


# ─────────────────────────────────────────────────────────────────────────────
# Provider factory
# ─────────────────────────────────────────────────────────────────────────────

class TestWeatherProviderFactory:
    def test_default_is_mock(self):
        from src.providers.weather_provider import MockWeatherProvider
        provider = get_weather_provider()
        assert isinstance(provider, MockWeatherProvider)

    def test_openmeteo_selected_via_setting(self, monkeypatch):
        monkeypatch.setenv("WEATHER_PROVIDER", "openmeteo")
        monkeypatch.setenv("WEATHER_LOCATION", "Berlin")
        from src.config import get_settings
        get_settings.cache_clear()
        provider = get_weather_provider()
        assert isinstance(provider, OpenMeteoWeatherProvider)
        assert provider._location == "Berlin"
