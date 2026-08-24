"""AWS Lambda handler — GET /health"""
import json

from src.config import get_settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


def handler(event: dict, context: object) -> dict:
    settings = get_settings()
    logger.info("Health check requested")
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(
            {
                "status": "ok",
                "environment": settings.environment,
                "mock_providers": settings.mock_providers,
            }
        ),
    }
