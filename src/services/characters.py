"""MongoDB character storage, seed loading, and runtime lookup."""

import json
import logging
import re
from datetime import UTC, datetime

from src.models.character import Character
from src.paths import CHARACTER_SEED_PATH

# === Character Store ===


_CHARACTER_COLLECTION = "characters"
_CHARACTER_FIELDS = {
    "name",
    "persona",
    "background",
    "greeting",
    "traits",
    "speech_style",
    "temperature",
    "slug",
}


def _default_slug(name: str) -> str:
    """Build a stable lowercase slug from a name or JSON key."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or name.lower()


def _character_from_mapping(data: dict, slug: str = "") -> Character:
    """Create a Character while ignoring Mongo metadata fields."""
    char_data = {key: data[key] for key in _CHARACTER_FIELDS if key in data}
    char_data["slug"] = slug or char_data.get("slug") or _default_slug(char_data["name"])
    return Character(**char_data)


def _character_to_document(slug: str, character: Character) -> dict:
    return {
        "slug": slug,
        "name": character.name,
        "persona": character.persona,
        "background": character.background,
        "greeting": character.greeting,
        "traits": character.traits,
        "speech_style": character.speech_style,
        "temperature": character.temperature,
        "is_active": True,
        "version": 1,
    }


def load_json_characters() -> dict[str, Character]:
    """Load default characters from characters.json file."""
    json_path = CHARACTER_SEED_PATH

    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
            return {key.lower(): _character_from_mapping(char_data, slug=key.lower()) for key, char_data in data.items()}
    except FileNotFoundError:
        logging.getLogger(__name__).warning("Character seed not found: %s", json_path)
        return {}
    except Exception as e:
        logging.getLogger(__name__).error("Failed to load %s: %s", json_path, e)
        return {}


def load_characters() -> dict[str, Character]:
    """Backward-compatible loader for default JSON characters."""
    return load_json_characters()


def _load_mongo_characters(collection) -> dict[str, Character]:
    docs = collection.find({"is_active": {"$ne": False}}).sort("slug", 1)
    characters: dict[str, Character] = {}
    for doc in docs:
        slug = doc.get("slug") or _default_slug(doc["name"])
        characters[slug] = _character_from_mapping(doc, slug=slug)
    return characters


def initialize_character_store(mongo_client, db_name: str, seed_defaults: bool = True) -> int:
    """
    Initialize MongoDB character storage and refresh the in-memory cache.

    Existing Mongo characters are preserved. JSON defaults are inserted only
    when their slug is missing, so local edits in Mongo are not overwritten.
    """
    db = mongo_client[db_name]
    collection = db[_CHARACTER_COLLECTION]
    collection.create_index("slug", unique=True)
    collection.create_index([("is_active", 1), ("slug", 1)])

    if seed_defaults:
        now = datetime.now(UTC)
        for slug, character in load_json_characters().items():
            document = _character_to_document(slug, character)
            document["created_at"] = now
            document["updated_at"] = now
            collection.update_one(
                {"slug": slug},
                {"$setOnInsert": document},
                upsert=True,
            )

    characters = _load_mongo_characters(collection)
    if not characters:
        characters = load_json_characters()

    global CHARACTERS
    CHARACTERS = characters
    return len(CHARACTERS)


CHARACTERS: dict[str, Character] = load_json_characters()


def get_character(name: str) -> Character | None:
    """Get a character by slug or display name (case-insensitive)."""
    normalized = name.strip().lower()
    character = CHARACTERS.get(normalized) or CHARACTERS.get(_default_slug(normalized))
    if character:
        return character

    for character in CHARACTERS.values():
        if character.name.lower() == normalized:
            return character
    return None


def list_characters() -> list[str]:
    """List all available character names."""
    return sorted(CHARACTERS.keys())
