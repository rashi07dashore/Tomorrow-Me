"""Wrapper around Amazon Bedrock Converse API."""
from abc import ABC, abstractmethod
from typing import Any

import boto3

from src.config import get_settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BedrockProvider(ABC):
    @abstractmethod
    def invoke(self, system_prompt: str, user_message: str) -> str: ...


class ConcreteBedrockProvider(BedrockProvider):
    def __init__(self) -> None:
        settings = get_settings()
        self._model_id = settings.bedrock_model_id
        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)

    def invoke(self, system_prompt: str, user_message: str) -> str:
        response = self._client.converse(
            modelId=self._model_id,
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": user_message}]}],
        )
        return response["output"]["message"]["content"][0]["text"]


class MockBedrockProvider(BedrockProvider):
    """Returns deterministic mock responses for local development and tests."""

    def invoke(self, system_prompt: str, user_message: str) -> str:
        logger.info("MockBedrockProvider.invoke called (no real Bedrock call)")
        return (
            "**Tomorrow's Briefing (mock)**\n\n"
            "- 9:00 AM: Team standup\n"
            "- 2:00 PM: Design review\n\n"
            "Weather: Partly cloudy, 18°C\n\n"
            "Have a great day!"
        )


def get_bedrock_provider() -> BedrockProvider:
    settings = get_settings()
    if settings.mock_providers:
        return MockBedrockProvider()
    return ConcreteBedrockProvider()
