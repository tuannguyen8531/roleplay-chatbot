"""Erase the stored data owned by a deleted character in a single SQLite transaction."""

import re

from src.models.character import Character
from src.services.database import Database
from src.services.threads import thread_prefixes


def purge_character(db: Database, character: Character) -> None:
    """Atomically delete threads, checkpoints, archive entries, and facts owned by a character."""
    slug = character.slug
    name = character.name.lower()

    with db.transaction() as conn:
        other_rows = conn.execute(
            "SELECT name, generated_slug FROM characters WHERE slug != ?",
            (slug,),
        ).fetchall()
        namesakes = [row for row in other_rows if str(row["name"]).casefold() == character.name.casefold()]
        unique_name = not namesakes

        prefixes = [prefix for prefix in thread_prefixes(character) if unique_name or character.generated_slug or prefix != name]
        pattern = re.compile(rf"^(?:{'|'.join(re.escape(prefix) for prefix in prefixes)})-[a-f0-9]{{8}}$") if prefixes else None

        owned: set[str] = {
            str(row["thread_id"])
            for row in conn.execute("SELECT thread_id FROM threads WHERE character_slug = ?", (slug,)).fetchall()
        }
        if unique_name:
            owned.update(
                str(row["thread_id"])
                for row in conn.execute(
                    "SELECT thread_id FROM threads WHERE LOWER(character_name) = ? AND COALESCE(character_slug, '') = ''",
                    (name,),
                ).fetchall()
            )

        owned.update(
            str(row["thread_id"])
            for row in conn.execute(
                "SELECT DISTINCT thread_id FROM checkpoints WHERE json_extract(CAST(metadata AS TEXT), '$.character_slug') = ?",
                (slug,),
            ).fetchall()
        )

        foreign: set[str] = {
            str(row["thread_id"])
            for row in conn.execute(
                "SELECT thread_id FROM threads WHERE COALESCE(character_slug, '') NOT IN ('', ?)",
                (slug,),
            ).fetchall()
        }
        foreign.update(
            str(row["thread_id"])
            for row in conn.execute(
                """
                SELECT DISTINCT thread_id FROM checkpoints
                WHERE COALESCE(json_extract(CAST(metadata AS TEXT), '$.character_slug'), '') NOT IN ('', ?)
                """,
                (slug,),
            ).fetchall()
        )

        if pattern is not None:
            for table in ("threads", "checkpoints", "writes"):
                for row in conn.execute(f"SELECT DISTINCT thread_id FROM {table}").fetchall():
                    thread_id = str(row["thread_id"])
                    if thread_id not in foreign and pattern.fullmatch(thread_id) is not None:
                        owned.add(thread_id)
        owned.difference_update(foreign)

        def owns_thread(thread_id: str) -> bool:
            return thread_id not in foreign and (
                thread_id in owned or (pattern is not None and pattern.fullmatch(thread_id) is not None)
            )

        archive_rows = conn.execute("SELECT id, character_slug, character_name, thread_id FROM conversation_archive").fetchall()
        archive_ids_to_delete: list[str] = []
        for row in archive_rows:
            owner = row["character_slug"] or ""
            thread_id = row["thread_id"] or ""
            if owner and owner != slug:
                continue
            if not owner and thread_id and not owns_thread(thread_id):
                continue
            if not owner and not thread_id and not (unique_name and row["character_name"] == name):
                continue
            archive_ids_to_delete.append(str(row["id"]))
            if thread_id and thread_id not in foreign:
                owned.add(thread_id)

        for start in range(0, len(archive_ids_to_delete), 500):
            chunk = archive_ids_to_delete[start : start + 500]
            placeholders = ",".join("?" for _ in chunk)
            conn.execute(f"DELETE FROM conversation_archive WHERE id IN ({placeholders})", chunk)

        thread_ids = sorted(owned)
        for start in range(0, len(thread_ids), 500):
            chunk = thread_ids[start : start + 500]
            placeholders = ",".join("?" for _ in chunk)
            for table in ("checkpoints", "writes", "threads"):
                conn.execute(f"DELETE FROM {table} WHERE thread_id IN ({placeholders})", chunk)

        conn.execute("DELETE FROM user_facts WHERE character_slug = ?", (slug,))
        if not character.generated_slug and not any(not bool(other["generated_slug"]) for other in namesakes):
            conn.execute(
                "DELETE FROM user_facts WHERE character_name = ? AND character_slug = ''",
                (name,),
            )
