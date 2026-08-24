from src.models.briefing import Briefing
from src.models.user import User
from src.repositories import MockBriefingRepository, MockUserRepository


def test_mock_user_repository_save_and_get():
    repo = MockUserRepository()
    user = User(user_id="u1", email="alice@example.com")
    repo.save(user)
    result = repo.get("u1")
    assert result is not None
    assert result.email == "alice@example.com"


def test_mock_user_repository_missing_returns_none():
    repo = MockUserRepository()
    assert repo.get("nonexistent") is None


def test_mock_briefing_repository_save_and_get():
    repo = MockBriefingRepository()
    b = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    repo.save(b)
    result = repo.get("b1")
    assert result is not None
    assert result.user_id == "u1"


def test_mock_briefing_repository_list_for_user():
    repo = MockBriefingRepository()
    b1 = Briefing(briefing_id="b1", user_id="u1", briefing_date="2026-08-23", target_date="2026-08-24")
    b2 = Briefing(briefing_id="b2", user_id="u2", briefing_date="2026-08-23", target_date="2026-08-24")
    repo.save(b1)
    repo.save(b2)
    results = repo.list_for_user("u1")
    assert len(results) == 1
    assert results[0].briefing_id == "b1"
