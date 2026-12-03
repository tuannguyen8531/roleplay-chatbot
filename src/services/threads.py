"""Persist and query conversation metadata, checkpoints, and archives in SQLite."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from typing import Any

from src.config import config
from src.models.character import Character
from src.models.state import RoleplayState
from src.services.database import Database
from src.utils.locks import character_activity


def _parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _row_to_thread_doc(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "thread_id": row["thread_id"],
        "character_slug": row["character_slug"],
        "character_name": row["character_name"],
        "provider": row["provider"],
        "model": row["model"],
        "turn_count": row["turn_count"],
        "message_count": row["message_count"],
        "created_at": _parse_iso_utc(row["created_at"]),
        "updated_at": _parse_iso_utc(row["updated_at"]),
    }


def make_thread_id(character: Character) -> str:
    """Create a new thread id for a character."""
    prefix = character.slug or character.name.lower()
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def thread_prefixes(character: Character) -> list[str]:
    """Return known thread id prefixes for a character."""
    if character.generated_slug:
        return [character.slug]
    prefixes = []
    if character.slug:
        prefixes.append(character.slug.lower())
    prefixes.append(character.name.lower())
    return list(dict.fromkeys(prefixes))


def find_recent_threads(
    character: Character | None,
    db: Database,
    limit: int = 20,
) -> list[dict]:
    """Find recent checkpoint thread ids, optionally filtered by character."""
    with db.read() as conn:
        rows = conn.execute(
            """
            SELECT c.thread_id, c.checkpoint_id AS last_update, c.metadata
            FROM checkpoints c
            INNER JOIN (
                SELECT thread_id, MAX(checkpoint_id) AS max_checkpoint_id
                FROM checkpoints
                GROUP BY thread_id
            ) latest
                ON c.thread_id = latest.thread_id
                AND c.checkpoint_id = latest.max_checkpoint_id
            ORDER BY c.checkpoint_id DESC
            """
        ).fetchall()

    prefixes = tuple(f"{prefix}-" for prefix in thread_prefixes(character)) if character is not None else None
    results = []
    for row in rows:
        thread_id = str(row["thread_id"])
        if prefixes is not None and not thread_id.startswith(prefixes):
            continue
        step = None
        raw_metadata = row["metadata"]
        if raw_metadata:
            try:
                text = raw_metadata.decode("utf-8", "ignore") if isinstance(raw_metadata, bytes) else str(raw_metadata)
                step = json.loads(text).get("step")
            except ValueError, AttributeError:
                step = None
        results.append({"_id": thread_id, "last_update": row["last_update"], "step": step})
        if len(results) >= limit:
            break
    return results


def get_latest_thread(character: Character, db: Database) -> str | None:
    """Return the latest thread id for a character if one exists."""
    threads = find_recent_threads(character, db, limit=1)
    return threads[0]["_id"] if threads else None


def get_thread_document(db: Database, thread_id: str) -> dict[str, Any] | None:
    """Fetch stored metadata for a single thread."""
    with db.read() as conn:
        row = conn.execute("SELECT * FROM threads WHERE thread_id = ?", (thread_id,)).fetchone()
    return _row_to_thread_doc(row) if row is not None else None


def create_thread_document(
    db: Database,
    character: Character,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """Create API thread metadata if absent."""
    now = datetime.now(UTC)
    now_iso = now.isoformat()
    thread_id = thread_id or make_thread_id(character)
    document: dict[str, Any] = {
        "thread_id": thread_id,
        "character_slug": character.slug,
        "character_name": character.name,
        "provider": config.llm_provider,
        "model": config.active_model,
        "created_at": now,
        "updated_at": now,
    }
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO threads
                (thread_id, character_slug, character_name, provider, model, turn_count, message_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?)
            """,
            (
                thread_id,
                character.slug,
                character.name,
                config.llm_provider,
                config.active_model,
                now_iso,
                now_iso,
            ),
        )
    return document


def _prune_checkpoints_in_conn(conn: sqlite3.Connection, thread_id: str, keep: int = 1) -> int:
    """Keep only the latest `keep` checkpoints per namespace for a thread."""
    # ponytail: keeps latest snapshot per thread (no time-travel); bump `keep` if state rollback/history is ever added.
    if keep < 1:
        raise ValueError("keep must be at least 1")
    namespaces = conn.execute(
        "SELECT DISTINCT checkpoint_ns FROM checkpoints WHERE thread_id = ?",
        (thread_id,),
    ).fetchall()
    deleted = 0
    for row in namespaces:
        ns = str(row["checkpoint_ns"])
        keep_ids = [
            str(r["checkpoint_id"])
            for r in conn.execute(
                """
                SELECT checkpoint_id FROM checkpoints
                WHERE thread_id = ? AND checkpoint_ns = ?
                ORDER BY checkpoint_id DESC LIMIT ?
                """,
                (thread_id, ns, keep),
            ).fetchall()
        ]
        if not keep_ids:
            continue
        placeholders = ",".join("?" for _ in keep_ids)
        deleted += conn.execute(
            f"DELETE FROM checkpoints WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id NOT IN ({placeholders})",
            (thread_id, ns, *keep_ids),
        ).rowcount
        conn.execute(
            f"DELETE FROM writes WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id NOT IN ({placeholders})",
            (thread_id, ns, *keep_ids),
        )
    return deleted


def prune_thread_checkpoints(db: Database, thread_id: str, keep: int = 1) -> int:
    """Prune superseded LangGraph checkpoints and writes for a thread."""
    with db.transaction() as conn:
        return _prune_checkpoints_in_conn(conn, thread_id, keep=keep)


def touch_thread_document(
    db: Database,
    character: Character,
    thread_id: str,
    result: RoleplayState | dict[str, Any] | None = None,
) -> None:
    """Refresh API thread metadata and prune old checkpoints after a chat turn."""
    now_iso = datetime.now(UTC).isoformat()
    turn_count = int(result.get("turn_count", 0)) if result is not None else None
    message_count = len(result.get("messages", [])) if result is not None else None

    with db.transaction() as conn:
        if result is not None:
            conn.execute(
                """
                INSERT INTO threads (
                    thread_id, character_slug, character_name, provider, model,
                    turn_count, message_count, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    character_slug = excluded.character_slug,
                    character_name = excluded.character_name,
                    provider = excluded.provider,
                    model = excluded.model,
                    turn_count = excluded.turn_count,
                    message_count = excluded.message_count,
                    updated_at = excluded.updated_at
                """,
                (
                    thread_id,
                    character.slug,
                    character.name,
                    config.llm_provider,
                    config.active_model,
                    turn_count,
                    message_count,
                    now_iso,
                    now_iso,
                ),
            )
            _prune_checkpoints_in_conn(conn, thread_id, keep=1)
        else:
            conn.execute(
                """
                INSERT INTO threads
                    (thread_id, character_slug, character_name, provider, model, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    character_slug = excluded.character_slug,
                    character_name = excluded.character_name,
                    provider = excluded.provider,
                    model = excluded.model,
                    updated_at = excluded.updated_at
                """,
                (
                    thread_id,
                    character.slug,
                    character.name,
                    config.llm_provider,
                    config.active_model,
                    now_iso,
                    now_iso,
                ),
            )


def list_thread_documents(
    db: Database,
    character: Character | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """List thread metadata ordered by most recently updated."""
    with db.read() as conn:
        if character is not None:
            rows = conn.execute(
                "SELECT * FROM threads WHERE character_slug = ? ORDER BY updated_at DESC LIMIT ?",
                (character.slug, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM threads ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_row_to_thread_doc(row) for row in rows]


def delete_thread(thread_id: str, db: Database) -> dict[str, Any]:
    """Delete metadata, checkpoints, writes, and vector archive rows for a thread atomically."""
    with character_activity(exclusive=True):
        return _delete_thread(thread_id, db)


def _delete_thread(thread_id: str, db: Database) -> dict[str, Any]:
    with db.transaction() as conn:
        thread_del = conn.execute("DELETE FROM threads WHERE thread_id = ?", (thread_id,)).rowcount
        checkpoint_del = conn.execute("DELETE FROM checkpoints WHERE thread_id = ?", (thread_id,)).rowcount
        writes_del = conn.execute("DELETE FROM writes WHERE thread_id = ?", (thread_id,)).rowcount
        archive_del = conn.execute("DELETE FROM conversation_archive WHERE thread_id = ?", (thread_id,)).rowcount

    return {
        "thread_id": thread_id,
        "records_deleted": thread_del + checkpoint_del + writes_del,
        "archive_deleted": archive_del > 0,
    }
