"""Orchestrates briefing generation — calls providers, agents, and persists results."""
from __future__ import annotations

from datetime import date, timedelta

from src.models.briefing import Briefing, BriefingStatus
from src.repositories.briefing_repository import BriefingRepository
from src.utils.ids import new_id
from src.utils.logger import get_logger

logger = get_logger(__name__)


class BriefingService:
    def __init__(self, briefing_repo: BriefingRepository) -> None:
        self._repo = briefing_repo

    def create_briefing(self, user_id: str, target_date: date | None = None) -> Briefing:
        today = date.today()
        if target_date is None:
            target_date = today + timedelta(days=1)

        briefing = Briefing(
            briefing_id=new_id(),
            user_id=user_id,
            briefing_date=today.isoformat(),
            target_date=target_date.isoformat(),
            status=BriefingStatus.PENDING,
        )
        self._repo.save(briefing)
        logger.info("Created briefing %s for user %s", briefing.briefing_id, user_id)
        return briefing

    def get_briefing(self, briefing_id: str) -> Briefing | None:
        return self._repo.get(briefing_id)

    def list_briefings(self, user_id: str, limit: int = 10) -> list[Briefing]:
        return self._repo.list_for_user(user_id, limit)
