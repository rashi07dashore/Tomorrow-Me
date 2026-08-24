from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Runtime environment
    environment: str = "local"

    # AWS
    aws_region: str = "us-east-1"

    # Bedrock — keep configurable; never hardcode a model ID
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"

    # DynamoDB
    dynamodb_table_prefix: str = "tomorrow-me"
    dynamodb_endpoint_url: str = ""  # empty = use AWS default; set for DynamoDB Local

    # Application
    log_level: str = "INFO"
    mock_providers: bool = True  # legacy flag; individual providers override this

    # ── Local database (SQLite) ─────────────────────────────────────────────
    # Path is relative to the working directory (backend/) when running locally.
    # The file is created automatically if it does not exist.
    database_path: str = "tomorrow_me.db"

    # ── Calendar provider selection ─────────────────────────────────────────
    # "mock"   → MockCalendarProvider  (no credentials required)
    # "google" → GoogleCalendarProvider (requires OAuth credentials)
    calendar_provider: Literal["mock", "google"] = "mock"

    # Google Calendar OAuth
    google_client_secrets_file: str = ""
    google_token_file: str = "google_token.json"

    # ── Task provider selection ─────────────────────────────────────────────
    # "mock"   → MockTaskProvider (fixed sample data)
    # "sqlite" → SQLiteTaskProvider (reads from local database)
    task_provider: Literal["mock", "sqlite"] = "mock"

    # ── Memory provider selection ───────────────────────────────────────────
    # "mock"   → MockMemoryProvider (pre-seeded in-memory)
    # "sqlite" → SQLiteMemoryProvider (persisted to local database)
    memory_provider: Literal["mock", "sqlite"] = "mock"

    # ── Weather provider selection ──────────────────────────────────────────
    # "mock"     → MockWeatherProvider (no network calls)
    # "openmeteo" → OpenMeteoWeatherProvider (free, no API key required)
    weather_provider: Literal["mock", "openmeteo"] = "mock"

    # Location used by the real weather provider.
    # Any city name that Open-Meteo's geocoding API recognises (e.g. "Tokyo", "London").
    weather_location: str = "Tokyo"

    # Optional API key for future premium weather providers.
    weather_api_key: str = ""

    # ── Bedrock provider selection ──────────────────────────────────────────
    # "mock" → MockBedrockService (no AWS calls, deterministic output)
    # "aws"  → AWSBedrockService  (real Bedrock, requires AWS_PROFILE + credentials)
    bedrock_provider: Literal["mock", "aws"] = "mock"

    # AWS profile to use for Bedrock. Always explicit — never rely on default profile.
    aws_profile: str = "rashi-personal"

    # Local development server
    local_server_port: int = 8080

    @property
    def is_local(self) -> bool:
        return self.environment == "local"

    @property
    def briefings_table(self) -> str:
        return f"{self.dynamodb_table_prefix}-briefings"

    @property
    def users_table(self) -> str:
        return f"{self.dynamodb_table_prefix}-users"


@lru_cache
def get_settings() -> Settings:
    return Settings()
