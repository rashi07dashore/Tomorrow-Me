import json

from src.handlers.health import handler as health_handler


def test_health_handler_returns_200():
    result = health_handler({}, None)
    assert result["statusCode"] == 200


def test_health_handler_body_contains_status():
    result = health_handler({}, None)
    body = json.loads(result["body"])
    assert body["status"] == "ok"
    assert body["environment"] == "local"
    assert body["mock_providers"] is True
