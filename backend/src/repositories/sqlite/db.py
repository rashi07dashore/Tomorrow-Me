"""
SQLite connection management and schema initialisation.

The database file is created automatically on first use — no manual setup required.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Generator

from src.utils.logger import get_logger

logger = get_logger(__name__)

# ── Schema ────────────────────────────────────────────────────────────────────

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id     TEXT PRIMARY KEY,
    email       TEXT NOT NULL,
    name        TEXT NOT NULL DEFAULT '',
    preferences TEXT NOT NULL DEFAULT '{}',
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id         TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    priority        TEXT NOT NULL DEFAULT 'none',
    status          TEXT NOT NULL DEFAULT 'todo',
    due_date        TEXT,
    due_time        TEXT,
    timezone        TEXT NOT NULL DEFAULT 'UTC',
    postponed_count INTEGER NOT NULL DEFAULT 0,
    source          TEXT NOT NULL DEFAULT 'manual',
    external_id     TEXT NOT NULL DEFAULT '',
    tags            TEXT NOT NULL DEFAULT '[]',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    completed_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_user_id  ON tasks(user_id);
CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_status   ON tasks(status);

CREATE TABLE IF NOT EXISTS briefings (
    briefing_id           TEXT PRIMARY KEY,
    user_id               TEXT NOT NULL,
    briefing_date         TEXT NOT NULL,
    target_date           TEXT NOT NULL,
    status                TEXT NOT NULL DEFAULT 'pending',
    sections              TEXT NOT NULL DEFAULT '[]',
    summary               TEXT NOT NULL DEFAULT '',
    model_id              TEXT NOT NULL DEFAULT '',
    prompt_tokens         INTEGER NOT NULL DEFAULT 0,
    completion_tokens     INTEGER NOT NULL DEFAULT 0,
    generation_duration_ms INTEGER,
    feedback_id           TEXT,
    error                 TEXT NOT NULL DEFAULT '',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_briefings_user_id     ON briefings(user_id);
CREATE INDEX IF NOT EXISTS idx_briefings_target_date ON briefings(target_date);

CREATE TABLE IF NOT EXISTS agent_memory (
    memory_id           TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL,
    memory_type         TEXT NOT NULL,
    content             TEXT NOT NULL,
    metadata            TEXT NOT NULL DEFAULT '{}',
    relevance_score     REAL NOT NULL DEFAULT 1.0,
    reinforcement_count INTEGER NOT NULL DEFAULT 1,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    expires_at          TEXT
);
CREATE INDEX IF NOT EXISTS idx_memory_user_id ON agent_memory(user_id);
CREATE INDEX IF NOT EXISTS idx_memory_type    ON agent_memory(memory_type);

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id    TEXT PRIMARY KEY,
    briefing_id    TEXT NOT NULL,
    user_id        TEXT NOT NULL,
    rating         INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comment        TEXT NOT NULL DEFAULT '',
    was_accurate   INTEGER,
    was_useful     INTEGER,
    was_well_timed INTEGER,
    categories     TEXT NOT NULL DEFAULT '[]',
    created_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_user_id     ON feedback(user_id);
CREATE INDEX IF NOT EXISTS idx_feedback_briefing_id ON feedback(briefing_id);
"""


# ── Connection factory ────────────────────────────────────────────────────────

def _make_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(db_path: str) -> None:
    """Create the database file and all tables if they don't already exist."""
    logger.debug("Initialising SQLite database at %s", db_path)
    conn = _make_connection(db_path)
    conn.executescript(_SCHEMA_SQL)
    conn.commit()
    conn.close()


@contextmanager
def get_connection(db_path: str) -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager that yields a connection with auto-commit/rollback.
    The database is initialised on first use.
    """
    conn = _make_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
