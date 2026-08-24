from __future__ import annotations

import json
from typing import Optional

from src.models.briefing import Briefing, BriefingSection, BriefingStatus
from src.repositories.briefing_repository import BriefingRepository
from src.repositories.sqlite.db import get_connection, init_db
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteBriefingRepository(BriefingRepository):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        init_db(db_path)

    def get(self, briefing_id: str) -> Optional[Briefing]:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM briefings WHERE briefing_id = ?", (briefing_id,)
            ).fetchone()
        return self._row_to_briefing(row) if row else None

    def save(self, briefing: Briefing) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO briefings (
                    briefing_id, user_id, briefing_date, target_date, status,
                    sections, summary, model_id, prompt_tokens, completion_tokens,
                    generation_duration_ms, feedback_id, error, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(briefing_id) DO UPDATE SET
                    status                = excluded.status,
                    sections              = excluded.sections,
                    summary               = excluded.summary,
                    model_id              = excluded.model_id,
                    prompt_tokens         = excluded.prompt_tokens,
                    completion_tokens     = excluded.completion_tokens,
                    generation_duration_ms = excluded.generation_duration_ms,
                    feedback_id           = excluded.feedback_id,
                    error                 = excluded.error,
                    updated_at            = excluded.updated_at
                """,
                (
                    briefing.briefing_id,
                    briefing.user_id,
                    briefing.briefing_date,
                    briefing.target_date,
                    briefing.status.value,
                    json.dumps([s.model_dump() for s in briefing.sections]),
                    briefing.summary,
                    briefing.model_id,
                    briefing.prompt_tokens,
                    briefing.completion_tokens,
                    briefing.generation_duration_ms,
                    briefing.feedback_id,
                    briefing.error,
                    briefing.created_at.isoformat(),
                    briefing.updated_at.isoformat(),
                ),
            )

    def list_for_user(self, user_id: str, limit: int = 10) -> list[Briefing]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM briefings WHERE user_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [self._row_to_briefing(r) for r in rows]

    @staticmethod
    def _row_to_briefing(row) -> Briefing:
        sections_raw = json.loads(row["sections"])
        return Briefing.model_validate(
            {
                "briefing_id": row["briefing_id"],
                "user_id": row["user_id"],
                "briefing_date": row["briefing_date"],
                "target_date": row["target_date"],
                "status": row["status"],
                "sections": sections_raw,
                "summary": row["summary"],
                "model_id": row["model_id"],
                "prompt_tokens": row["prompt_tokens"],
                "completion_tokens": row["completion_tokens"],
                "generation_duration_ms": row["generation_duration_ms"],
                "feedback_id": row["feedback_id"],
                "error": row["error"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )
