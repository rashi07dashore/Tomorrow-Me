import os

import pytest

from src.config import get_settings


def test_default_environment_is_local():
    settings = get_settings()
    assert settings.environment == "local"


def test_mock_providers_true_by_default():
    settings = get_settings()
    assert settings.mock_providers is True


def test_is_local_property():
    settings = get_settings()
    assert settings.is_local is True


def test_table_names_use_prefix():
    settings = get_settings()
    assert settings.briefings_table == "tomorrow-me-briefings"
    assert settings.users_table == "tomorrow-me-users"


def test_bedrock_model_id_not_hardcoded(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("BEDROCK_MODEL_ID", "custom-model-id")
    settings = get_settings()
    assert settings.bedrock_model_id == "custom-model-id"
