from __future__ import annotations

import json
from typing import Optional

from src.models.feedback import Feedback, FeedbackCategory
from src.repositories.feedback_repository import FeedbackRepository
from src.repositories.sqlite.db import get_connection, init_db
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteFeedbackRepository(FeedbackRepository):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        init_db(db_path)

    def get(self, feedback_id: str) -> Optional[Feedback]:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM feedback WHERE feedback_id = ?", (feedback_id,)
            ).fetchone()
        return self._row_to_feedback(row) if row else None

    def save(self, feedback: Feedback) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO feedback (
                    feedback_id, briefing_id, user_id, rating, comment,
                    was_accurate, was_useful, was_well_timed, categories, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(feedback_id) DO UPDATE SET
                    rating         = excluded.rating,
                    comment        = excluded.comment,
                    was_accurate   = excluded.was_accurate,
                    was_useful     = excluded.was_useful,
                    was_well_timed = excluded.was_well_timed,
                    categories     = excluded.categories
                """,
                (
                    feedback.feedback_id,
                    feedback.briefing_id,
                    feedback.user_id,
                    feedback.rating,
                    feedback.comment,
                    _bool_to_int(feedback.was_accurate),
                    _bool_to_int(feedback.was_useful),
                    _bool_to_int(feedback.was_well_timed),
                    json.dumps([c.value for c in feedback.categories]),
                    feedback.created_at.isoformat(),
                ),
            )

    def list_for_user(self, user_id: str, limit: int = 20) -> list[Feedback]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM feedback WHERE user_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [self._row_to_feedback(r) for r in rows]

    def list_for_briefing(self, briefing_id: str) -> list[Feedback]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM feedback WHERE briefing_id = ? ORDER BY created_at DESC",
                (briefing_id,),
            ).fetchall()
        return [self._row_to_feedback(r) for r in rows]

    @staticmethod
    def _row_to_feedback(row) -> Feedback:
        categories = [
            FeedbackCategory(c) for c in json.loads(row["categories"])
        ]
        return Feedback.model_validate(
            {
                "feedback_id": row["feedback_id"],
                "briefing_id": row["briefing_id"],
                "user_id": row["user_id"],
                "rating": row["rating"],
                "comment": row["comment"],
                "was_accurate": _int_to_bool(row["was_accurate"]),
                "was_useful": _int_to_bool(row["was_useful"]),
                "was_well_timed": _int_to_bool(row["was_well_timed"]),
                "categories": [c.value for c in categories],
                "created_at": row["created_at"],
            }
        )


def _bool_to_int(v: Optional[bool]) -> Optional[int]:
    return None if v is None else int(v)


def _int_to_bool(v: Optional[int]) -> Optional[bool]:
    return None if v is None else bool(v)
