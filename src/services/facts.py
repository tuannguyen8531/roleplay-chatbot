"""Facts Store — SQLite-backed long-term memory for cross-session facts."""

from datetime import UTC, datetime

from src.services.database import Database


def _fact_scope(character_name: str, character_slug: str) -> tuple[str, str]:
    if character_slug:
        return character_slug, ""
    return "", character_name.lower()


def load_facts(db: Database, character_name: str, user_id: str = "default", *, character_slug: str = "") -> list[str]:
    """Load long-term facts for a specific user + character pair."""
    slug_key, name_key = _fact_scope(character_name, character_slug)
    with db.read() as conn:
        rows = conn.execute(
            """
            SELECT fact FROM user_facts
            WHERE user_id = ? AND character_slug = ? AND character_name = ?
            ORDER BY id ASC
            """,
            (user_id, slug_key, name_key),
        ).fetchall()
    return [str(row["fact"]) for row in rows]


def save_facts(
    db: Database,
    facts: list[str],
    character_name: str,
    user_id: str = "default",
    *,
    character_slug: str = "",
) -> list[str]:
    """Save/deduplicate long-term facts atomically via SQL UNIQUE constraint."""
    stripped_facts = [fact.strip() for fact in facts if fact.strip()]
    if not stripped_facts:
        return []

    slug_key, name_key = _fact_scope(character_name, character_slug)
    now = datetime.now(UTC).isoformat()
    with db.transaction() as conn:
        conn.executemany(
            """
            INSERT OR IGNORE INTO user_facts (user_id, character_slug, character_name, fact, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [(user_id, slug_key, name_key, fact, now) for fact in stripped_facts],
        )

    return load_facts(db, character_name, user_id, character_slug=character_slug)
