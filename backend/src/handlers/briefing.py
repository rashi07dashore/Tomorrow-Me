"""AWS Lambda handler — briefing endpoints (stub)"""
import json

from src.utils.logger import get_logger

logger = get_logger(__name__)


def get_briefing(event: dict, context: object) -> dict:
    """GET /briefings/{briefingId} — retrieve a briefing."""
    briefing_id = (event.get("pathParameters") or {}).get("briefingId", "")
    logger.info("get_briefing called", extra={"briefing_id": briefing_id})
    # Stub — full implementation in a later phase
    return {
        "statusCode": 501,
        "body": json.dumps({"message": "Not implemented yet"}),
    }


def trigger_briefing(event: dict, context: object) -> dict:
    """POST /briefings — trigger briefing generation for a user."""
    logger.info("trigger_briefing called")
    # Stub — full implementation in a later phase
    return {
        "statusCode": 501,
        "body": json.dumps({"message": "Not implemented yet"}),
    }
