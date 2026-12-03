"""Unified SQLite + sqlite-vec storage connection and schema management."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlite_vec
from langgraph.checkpoint.sqlite import SqliteSaver

from src.config import config

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS characters (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    persona TEXT NOT NULL,
    background TEXT NOT NULL,
    greeting TEXT NOT NULL,
    traits TEXT NOT NULL DEFAULT '[]',
    speech_style TEXT NOT NULL DEFAULT '',
    generated_slug INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_characters_active_slug ON characters (is_active, slug);

CREATE TABLE IF NOT EXISTS threads (
    thread_id TEXT PRIMARY KEY,
    character_slug TEXT NOT NULL,
    character_name TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    turn_count INTEGER NOT NULL DEFAULT 0,
    message_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_threads_character_updated ON threads (character_slug, updated_at DESC);

CREATE TABLE IF NOT EXISTS user_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL DEFAULT 'default',
    character_slug TEXT NOT NULL DEFAULT '',
    character_name TEXT NOT NULL DEFAULT '',
    fact TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(user_id, character_slug, character_name, fact)
);
CREATE INDEX IF NOT EXISTS idx_user_facts_lookup ON user_facts (user_id, character_slug, character_name);

CREATE TABLE IF NOT EXISTS conversation_archive (
    id TEXT PRIMARY KEY,
    character_name TEXT NOT NULL,
    character_slug TEXT NOT NULL DEFAULT '',
    thread_id TEXT NOT NULL DEFAULT '',
    embed_model TEXT NOT NULL DEFAULT '',
    exchanges_json TEXT NOT NULL,
    combined_text TEXT NOT NULL,
    embedding BLOB NOT NULL,
    indexed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_archive_char_thread ON conversation_archive (character_name, thread_id);
CREATE INDEX IF NOT EXISTS idx_archive_slug ON conversation_archive (character_slug);
CREATE INDEX IF NOT EXISTS idx_archive_thread ON conversation_archive (thread_id);
"""


class Database:
    """Thread-safe SQLite database shared by application stores and LangGraph checkpoints."""

    def __init__(self, path: Path | str | None = None) -> None:
        raw_path = str(path) if path is not None else config.database_path
        self.path = raw_path
        if raw_path != ":memory:" and not raw_path.startswith("file:"):
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(raw_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.vec_enabled = self._load_vec_extension()
        self._configure_pragmas()

        self.checkpointer = SqliteSaver(self.conn)
        self.lock: threading.Lock = self.checkpointer.lock
        with self.lock:
            self.checkpointer.setup()
            self.conn.executescript(_SCHEMA_SQL)
            self._migrate_schema()
            self.conn.commit()

    def _migrate_schema(self) -> None:
        try:
            self.conn.execute("ALTER TABLE conversation_archive ADD COLUMN embed_model TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError as error:
            if "duplicate column name" not in str(error):
                raise
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_archive_model_lookup ON conversation_archive (character_name, embed_model, thread_id)"
        )

    def _load_vec_extension(self) -> bool:
        try:
            self.conn.enable_load_extension(True)
            sqlite_vec.load(self.conn)
            self.conn.enable_load_extension(False)
            return True
        except Exception:
            return False

    def _configure_pragmas(self) -> None:
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA foreign_keys=ON")

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """Acquire connection lock for consistent reads."""
        with self.lock:
            yield self.conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Acquire connection lock and wrap writes in an immediate atomic transaction."""
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
                self.conn.commit()
            except Exception:
                if self.conn.in_transaction:
                    self.conn.rollback()
                raise

    def close(self) -> None:
        with self.lock:
            self.conn.close()
