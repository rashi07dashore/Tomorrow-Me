from src.models.briefing import Briefing, BriefingStatus
from src.models.user import User, UserPreferences


def test_briefing_defaults():
    b = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    assert b.status == BriefingStatus.PENDING
    assert b.sections == []


def test_briefing_dynamo_roundtrip():
    b = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    item = b.to_dynamo()
    restored = Briefing.from_dynamo(item)
    assert restored.briefing_id == b.briefing_id
    assert restored.status == b.status


def test_user_defaults():
    u = User(user_id="u1", email="test@example.com")
    assert u.preferences.timezone == "UTC"
    assert "calendar" in u.preferences.sections_enabled


def test_user_dynamo_roundtrip():
    u = User(user_id="u1", email="test@example.com", name="Alice")
    item = u.to_dynamo()
    restored = User.from_dynamo(item)
    assert restored.user_id == u.user_id
    assert restored.name == "Alice"
