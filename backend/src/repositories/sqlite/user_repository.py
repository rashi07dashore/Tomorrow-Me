from __future__ import annotations

import json
from typing import Optional

from src.models.user import User, UserPreferences
from src.repositories.sqlite.db import get_connection, init_db
from src.repositories.user_repository import UserRepository
from src.utils.logger import get_logger

logger = get_logger(__name__)


class SQLiteUserRepository(UserRepository):
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        init_db(db_path)

    def get(self, user_id: str) -> Optional[User]:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def save(self, user: User) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, email, name, preferences, active,
                                   created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    email       = excluded.email,
                    name        = excluded.name,
                    preferences = excluded.preferences,
                    active      = excluded.active,
                    updated_at  = excluded.updated_at
                """,
                (
                    user.user_id,
                    user.email,
                    user.name,
                    user.preferences.model_dump_json(),
                    int(user.active),
                    user.created_at.isoformat(),
                    user.updated_at.isoformat(),
                ),
            )

    @staticmethod
    def _row_to_user(row: dict) -> User:
        prefs = UserPreferences.model_validate(json.loads(row["preferences"]))
        return User.model_validate(
            {
                "user_id": row["user_id"],
                "email": row["email"],
                "name": row["name"],
                "preferences": prefs.model_dump(),
                "active": bool(row["active"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        )
