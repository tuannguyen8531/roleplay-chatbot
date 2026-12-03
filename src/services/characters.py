"""SQLite character lookup, management, and one-time seed loading."""

import json
import re
import secrets
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime
from string import ascii_lowercase, digits

from src.models.character import Character
from src.paths import CHARACTER_SEED_PATH
from src.services.database import Database
from src.services.purge import purge_character
from src.utils.locks import character_activity

_CHARACTER_FIELDS = {"slug", "name", "persona", "background", "greeting", "traits", "speech_style", "generated_slug"}
_SEED_KEY = "character_seed"
_SLUG_ALPHABET = ascii_lowercase + digits
_db: Database | None = None


class CharacterPurgeError(RuntimeError):
    """The deletion did not finish and can be retried."""


def _default_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or name.lower()


def _character_from_mapping(data: dict, slug: str = "") -> Character:
    values = {key: data[key] for key in _CHARACTER_FIELDS if key in data}
    values["slug"] = slug or values.get("slug") or _default_slug(values["name"])
    return Character(**values)


def _character_from_row(row: sqlite3.Row) -> Character:
    traits_raw = row["traits"]
    traits = json.loads(traits_raw) if isinstance(traits_raw, str) else list(traits_raw or [])
    return Character(
        slug=str(row["slug"]),
        name=str(row["name"]),
        persona=str(row["persona"]),
        background=str(row["background"]),
        greeting=str(row["greeting"]),
        traits=traits,
        speech_style=str(row["speech_style"] or ""),
        generated_slug=bool(row["generated_slug"]),
    )


def _character_document(character: Character) -> dict:
    now = datetime.now(UTC).isoformat()
    return {
        "slug": character.slug,
        "name": character.name,
        "persona": character.persona,
        "background": character.background,
        "greeting": character.greeting,
        "traits": character.traits,
        "speech_style": character.speech_style,
        "generated_slug": character.generated_slug,
        "is_active": True,
        "version": 1,
        "created_at": now,
        "updated_at": now,
    }


def _load_seed_documents() -> list[dict]:
    with CHARACTER_SEED_PATH.open(encoding="utf-8") as seed_file:
        data = json.load(seed_file)
    return [
        _character_document(replace(_character_from_mapping(profile, slug=slug.lower()), generated_slug=True))
        for slug, profile in data.items()
    ]


def _insert_character_row(conn: sqlite3.Connection, doc: dict, *, ignore_existing: bool = False) -> None:
    verb = "INSERT OR IGNORE" if ignore_existing else "INSERT"
    conn.execute(
        f"""
        {verb} INTO characters (
            slug, name, persona, background, greeting, traits,
            speech_style, generated_slug, is_active, version, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            doc["slug"],
            doc["name"],
            doc["persona"],
            doc["background"],
            doc["greeting"],
            json.dumps(doc["traits"], ensure_ascii=False),
            doc["speech_style"],
            int(bool(doc["generated_slug"])),
            int(bool(doc["is_active"])),
            int(doc["version"]),
            doc["created_at"],
            doc["updated_at"],
        ),
    )


def initialize_character_store(db: Database) -> None:
    """Initialize the character table and seed default profiles once atomically."""
    with character_activity():
        _initialize_character_store(db)


def _initialize_character_store(db: Database) -> None:
    with db.transaction() as conn:
        seeded = conn.execute("SELECT 1 FROM app_metadata WHERE key = ?", (_SEED_KEY,)).fetchone()
        if seeded is None:
            has_rows = conn.execute("SELECT 1 FROM characters LIMIT 1").fetchone() is not None
            if not has_rows:
                for doc in _load_seed_documents():
                    _insert_character_row(conn, doc, ignore_existing=True)
            conn.execute(
                "INSERT OR IGNORE INTO app_metadata (key, value) VALUES (?, ?)",
                (_SEED_KEY, json.dumps({"seeded": True})),
            )

    global _db
    _db = db


def _store() -> Database:
    if _db is None:
        raise RuntimeError("Character store has not been initialized")
    return _db


def get_character(name: str, *, by_slug: bool = False) -> Character | None:
    """Look up an active character by slug or display name."""
    db = _db
    if db is None:
        return None
    normalized = name.strip().lower()
    candidates = (normalized,) if by_slug else tuple(dict.fromkeys((normalized, _default_slug(normalized))))
    with db.read() as conn:
        for slug in candidates:
            row = conn.execute("SELECT * FROM characters WHERE slug = ?", (slug,)).fetchone()
            if row is not None:
                return _character_from_row(row) if bool(row["is_active"]) else None

    for character in list_characters():
        if character.slug == normalized or (not by_slug and character.name.lower() == normalized):
            return character
    return None


def list_characters() -> list[Character]:
    db = _db
    if db is None:
        return []
    with db.read() as conn:
        rows = conn.execute("SELECT * FROM characters WHERE is_active != 0 ORDER BY slug ASC").fetchall()
    return [_character_from_row(row) for row in rows]


def create_character(character: Character) -> Character:
    db = _store()
    for _ in range(10):
        slug = "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(7))
        created = replace(character, slug=slug, generated_slug=True)
        try:
            with db.transaction() as conn:
                _insert_character_row(conn, _character_document(created))
        except sqlite3.IntegrityError:
            continue
        return created
    raise RuntimeError("Unable to allocate a unique character slug")


def delete_character(slug: str) -> bool:
    """Erase the profile and its associated data, retrying from an inactive profile if needed."""
    db = _store()
    normalized = slug.strip().lower()
    with character_activity(exclusive=True):
        with db.read() as conn:
            row = conn.execute("SELECT * FROM characters WHERE slug = ?", (normalized,)).fetchone()
            if row is None:
                candidates = conn.execute("SELECT * FROM characters WHERE slug = ''").fetchall()
                row = next((r for r in candidates if _default_slug(str(r["name"])) == normalized), None)
        if row is None:
            return False

        character = _character_from_row(row)
        target_slug = str(row["slug"])
        try:
            with db.transaction() as conn:
                conn.execute(
                    "UPDATE characters SET is_active = 0, updated_at = ? WHERE slug = ?",
                    (datetime.now(UTC).isoformat(), target_slug),
                )
            purge_character(db, character)
            with db.transaction() as conn:
                conn.execute("DELETE FROM characters WHERE slug = ?", (target_slug,))
        except Exception as error:
            raise CharacterPurgeError(f"Deletion of {normalized} is incomplete. Retry with the same slug.") from error
        return True
