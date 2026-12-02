"""MongoDB character lookup, management, and one-time seed loading."""

import json
import re
import secrets
from dataclasses import replace
from datetime import UTC, datetime
from string import ascii_lowercase, digits
from typing import Any

from pymongo import MongoClient, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError
from qdrant_client import QdrantClient

from src.models.character import Character
from src.paths import CHARACTER_SEED_PATH
from src.services.purge import purge_character
from src.utils.locks import character_activity

_CHARACTER_FIELDS = {"slug", "name", "persona", "background", "greeting", "traits", "speech_style", "generated_slug"}
_ACTIVE = {"is_active": {"$ne": False}}
_SEED_MARKER = {"_id": "character_seed"}
_SLUG_ALPHABET = ascii_lowercase + digits
_collection: Collection[dict[str, Any]] | None = None


class CharacterPurgeError(RuntimeError):
    """The deletion did not finish and can be retried."""


def _default_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or name.lower()


def _character_from_mapping(data: dict, slug: str = "") -> Character:
    values = {key: data[key] for key in _CHARACTER_FIELDS if key in data}
    values["slug"] = slug or values.get("slug") or _default_slug(values["name"])
    return Character(**values)


def _character_document(character: Character) -> dict:
    now = datetime.now(UTC)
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


def initialize_character_store(mongo_client: MongoClient, db_name: str) -> None:
    """Resume a pending seed or initialize a new collection once."""
    with character_activity():
        _initialize_character_store(mongo_client, db_name)


def _initialize_character_store(mongo_client: MongoClient, db_name: str) -> None:
    db = mongo_client[db_name]
    collection = db["characters"]
    metadata = db["app_metadata"]
    marker = metadata.find_one(_SEED_MARKER)
    if marker is None:
        exists = "characters" in db.list_collection_names(filter={"name": "characters"})
        pending = [] if exists else _load_seed_documents()
        # Store the seed in Mongo before writing any characters so interrupted runs can resume there.
        try:
            marker = metadata.find_one_and_update(
                _SEED_MARKER,
                {"$setOnInsert": {"pending": pending}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            marker = metadata.find_one(_SEED_MARKER)
        assert marker is not None

    collection.create_index("slug", unique=True)
    collection.create_index([("is_active", 1), ("slug", 1)])
    if "pending" in marker:
        for entry in marker["pending"]:
            fields = {name: value for name, value in entry.items() if name != "slug"}
            collection.update_one({"slug": entry["slug"]}, {"$setOnInsert": fields}, upsert=True)
        metadata.update_one(_SEED_MARKER, {"$unset": {"pending": ""}})

    global _collection
    _collection = collection


def get_character(name: str, *, by_slug: bool = False) -> Character | None:
    """Look up an active character by slug or display name."""
    collection = _collection
    if collection is None:
        return None
    normalized = name.strip().lower()
    candidates = (normalized,) if by_slug else dict.fromkeys((normalized, _default_slug(normalized)))
    for slug in candidates:
        doc = collection.find_one({"slug": slug})
        if doc is not None:
            return _character_from_mapping(doc) if doc.get("is_active") is not False else None

    for character in list_characters():
        if character.slug == normalized or (not by_slug and character.name.lower() == normalized):
            return character
    return None


def list_characters() -> list[Character]:
    collection = _collection
    if collection is None:
        return []
    return sorted((_character_from_mapping(doc) for doc in collection.find(_ACTIVE)), key=lambda character: character.slug)


def _store() -> Collection[dict[str, Any]]:
    if _collection is None:
        raise RuntimeError("Character store has not been initialized")
    return _collection


def create_character(character: Character) -> Character:
    collection = _store()
    for _ in range(10):
        slug = "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(7))
        created = replace(character, slug=slug, generated_slug=True)
        try:
            collection.insert_one(_character_document(created))
        except DuplicateKeyError:
            continue
        return created
    raise RuntimeError("Unable to allocate a unique character slug")


def delete_character(slug: str, qdrant_client: QdrantClient | None = None) -> bool:
    """Erase the profile and its associated data, retrying from an inactive profile if needed."""
    collection = _store()
    normalized = slug.strip().lower()
    with character_activity(exclusive=True):
        profile = collection.find_one({"slug": normalized})
        if profile is None:
            profile = next(
                (doc for doc in collection.find({"slug": {"$in": [None, ""]}}) if _default_slug(doc["name"]) == normalized),
                None,
            )
        if profile is None:
            return False

        identity = {"_id": profile["_id"]}
        try:
            collection.update_one(identity, {"$set": {"is_active": False, "updated_at": datetime.now(UTC)}})
            purge_character(collection.database, _character_from_mapping(profile, slug=normalized), profile, qdrant_client)
            collection.delete_one(identity)
        except Exception as error:
            raise CharacterPurgeError(f"Deletion of {normalized} is incomplete. Retry with the same slug.") from error
        return True
