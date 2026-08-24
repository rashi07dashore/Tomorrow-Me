"""Extended tests for User / UserPreferences (Phase 2 additions)."""
import pytest

from src.models.user import NotificationChannel, User, UserPreferences


def test_invalid_briefing_time_format():
    with pytest.raises(Exception):
        UserPreferences(briefing_time="8pm")


def test_briefing_time_out_of_range():
    with pytest.raises(Exception):
        UserPreferences(briefing_time="25:00")


def test_valid_briefing_time():
    p = UserPreferences(briefing_time="20:30")
    assert p.briefing_time == "20:30"


def test_empty_timezone_rejected():
    with pytest.raises(Exception):
        UserPreferences(timezone="")


def test_notification_channel_default():
    p = UserPreferences()
    assert p.notification_channel == NotificationChannel.EMAIL


def test_notification_channel_enum():
    p = UserPreferences(notification_channel="push")
    assert p.notification_channel == NotificationChannel.PUSH


def test_user_active_default():
    u = User(user_id="u1", email="x@x.com")
    assert u.active is True


def test_user_can_be_deactivated():
    u = User(user_id="u1", email="x@x.com", active=False)
    assert u.active is False


def test_user_dynamo_roundtrip_with_preferences():
    u = User(
        user_id="u1",
        email="alice@example.com",
        preferences=UserPreferences(
            timezone="Asia/Tokyo",
            briefing_time="21:00",
            notification_channel=NotificationChannel.PUSH,
        ),
    )
    item = u.to_dynamo()
    restored = User.from_dynamo(item)
    assert restored.preferences.timezone == "Asia/Tokyo"
    assert restored.preferences.briefing_time == "21:00"
    assert restored.preferences.notification_channel == NotificationChannel.PUSH


def test_briefing_model_date_validation():
    from src.models.briefing import Briefing
    with pytest.raises(Exception):
        Briefing(briefing_id="b1", user_id="u1", briefing_date="23-08-2026", target_date="2026-08-24")


def test_briefing_feedback_id_optional():
    from src.models.briefing import Briefing
    b = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    assert b.feedback_id is None
    b2 = Briefing(
        briefing_id="b1",
        user_id="u1",
        briefing_date="2026-08-23",
        target_date="2026-08-24",
        feedback_id="f1",
    )
    assert b2.feedback_id == "f1"
