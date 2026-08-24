import os

import pytest

# Ensure tests always use mock providers and local settings
os.environ.setdefault("ENVIRONMENT", "local")
os.environ.setdefault("MOCK_PROVIDERS", "true")
os.environ.setdefault("LOG_LEVEL", "WARNING")

# All providers default to mock in tests — never hit real APIs or AWS
os.environ.setdefault("CALENDAR_PROVIDER", "mock")
os.environ.setdefault("TASK_PROVIDER", "mock")
os.environ.setdefault("MEMORY_PROVIDER", "mock")
os.environ.setdefault("WEATHER_PROVIDER", "mock")
os.environ.setdefault("BEDROCK_PROVIDER", "mock")


@pytest.fixture(autouse=True)
def reset_settings_cache():
    """Clear the lru_cache on get_settings between tests."""
    from src.config import get_settings
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
