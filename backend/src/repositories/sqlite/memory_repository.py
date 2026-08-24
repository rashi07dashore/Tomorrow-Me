from __future__ import annotations

import json
from datetime import datetime
from typing import Optional

from src.models.agent_memory import AgentMemory, AgentMemoryType
from src.repositories.memory_repository import AgentMemoryRepository
from src.repositories.sqlite.db import get_connection, init_db
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteAgentMemoryRepository(AgentMemoryRepository):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        init_db(db_path)

    def get(self, memory_id: str) -> Optional[AgentMemory]:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM agent_memory WHERE memory_id = ?", (memory_id,)
            ).fetchone()
        return self._row_to_memory(row) if row else None

    def save(self, memory: AgentMemory) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO agent_memory (
                    memory_id, user_id, memory_type, content, metadata,
                    relevance_score, reinforcement_count,
                    created_at, updated_at, expires_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(memory_id) DO UPDATE SET
                    content             = excluded.content,
                    metadata            = excluded.metadata,
                    relevance_score     = excluded.relevance_score,
                    reinforcement_count = excluded.reinforcement_count,
                    updated_at          = excluded.updated_at,
                    expires_at          = excluded.expires_at
                """,
                (
                    memory.memory_id,
                    memory.user_id,
                    memory.memory_type.value,
                    memory.content,
                    json.dumps(memory.metadata),
                    memory.relevance_score,
                    memory.reinforcement_count,
                    memory.created_at.isoformat(),
                    memory.updated_at.isoformat(),
                    memory.expires_at.isoformat() if memory.expires_at else None,
                ),
            )

    def list_for_user(
        self,
        user_id: str,
        include_expired: bool = False,
    ) -> list[AgentMemory]:
        now_iso = datetime.utcnow().isoformat()
        with get_connection(self._db_path) as conn:
            if include_expired:
                rows = conn.execute(
                    """
                    SELECT * FROM agent_memory WHERE user_id = ?
                    ORDER BY relevance_score DESC, updated_at DESC
                    """,
                    (user_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM agent_memory
                    WHERE user_id = ?
                      AND (expires_at IS NULL OR expires_at > ?)
                    ORDER BY relevance_score DESC, updated_at DESC
                    """,
                    (user_id, now_iso),
                ).fetchall()
        return [self._row_to_memory(r) for r in rows]

    def delete(self, memory_id: str) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                "DELETE FROM agent_memory WHERE memory_id = ?", (memory_id,)
            )

    @staticmethod
    def _row_to_memory(row) -> AgentMemory:
        return AgentMemory.model_validate(
            {
                "memory_id": row["memory_id"],
                "user_id": row["user_id"],
                "memory_type": row["memory_type"],
                "content": row["content"],
                "metadata": json.loads(row["metadata"]),
                "relevance_score": row["relevance_score"],
                "reinforcement_count": row["reinforcement_count"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "expires_at": row["expires_at"],
            }
        )
