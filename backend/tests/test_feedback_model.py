"""Tests for the Feedback domain model."""
import pytest

from src.models.feedback import Feedback, FeedbackCategory


def _feedback(**kwargs) -> Feedback:
    defaults = dict(
        feedback_id="f1",
        briefing_id="b1",
        user_id="u1",
        rating=4,
    )
    defaults.update(kwargs)
    return Feedback(**defaults)


def test_valid_rating():
    f = _feedback(rating=3)
    assert f.rating == 3


def test_rating_below_minimum():
    with pytest.raises(Exception):
        _feedback(rating=0)


def test_rating_above_maximum():
    with pytest.raises(Exception):
        _feedback(rating=6)


def test_is_positive_rating():
    assert _feedback(rating=4).is_positive is True
    assert _feedback(rating=5).is_positive is True
    assert _feedback(rating=3).is_positive is False


def test_is_negative_rating():
    assert _feedback(rating=1).is_negative is True
    assert _feedback(rating=2).is_negative is True
    assert _feedback(rating=3).is_negative is False


def test_comment_stripped():
    f = _feedback(comment="  great briefing  ")
    assert f.comment == "great briefing"


def test_categories_stored():
    f = _feedback(
        rating=2,
        categories=[FeedbackCategory.TOO_LONG, FeedbackCategory.WRONG_INFO],
    )
    assert FeedbackCategory.TOO_LONG in f.categories
    assert FeedbackCategory.WRONG_INFO in f.categories


def test_optional_boolean_signals():
    f = _feedback(was_accurate=True, was_useful=False, was_well_timed=True)
    assert f.was_accurate is True
    assert f.was_useful is False
    assert f.was_well_timed is True


def test_dynamo_roundtrip():
    f = _feedback(
        rating=5,
        comment="Perfect",
        was_accurate=True,
        was_useful=True,
        categories=[FeedbackCategory.OTHER],
    )
    item = f.to_dynamo()
    restored = Feedback.from_dynamo(item)
    assert restored.feedback_id == "f1"
    assert restored.rating == 5
    assert restored.was_accurate is True
