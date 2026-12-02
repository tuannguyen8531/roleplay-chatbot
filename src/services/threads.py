"""Persist and query conversation metadata, checkpoints, and archives."""

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from pymongo import MongoClient

from src.config import config
from src.models.character import Character
from src.models.state import RoleplayState
from src.utils.locks import character_activity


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
    mongo_client: MongoClient,
    limit: int = 20,
) -> list[dict]:
    """Find recent checkpoint thread ids, optionally filtered by character."""
    checkpoints = mongo_client[config.mongodb_db_name]["checkpoints"]
    match = {}
    if character is not None:
        prefixes = "|".join(re.escape(prefix) for prefix in thread_prefixes(character))
        match = {"thread_id": {"$regex": f"^({prefixes})-"}}

    pipeline = [
        {"$match": match},
        {"$sort": {"checkpoint_id": -1}},
        {
            "$group": {
                "_id": "$thread_id",
                "last_update": {"$first": "$checkpoint_id"},
                "step": {"$first": "$metadata.step"},
            }
        },
        {"$sort": {"last_update": -1}},
        {"$limit": limit},
    ]
    return list(checkpoints.aggregate(pipeline))


def get_latest_thread(character: Character, mongo_client: MongoClient) -> str | None:
    """Return the latest thread id for a character if one exists."""
    threads = find_recent_threads(character, mongo_client, limit=1)
    return threads[0]["_id"] if threads else None


def create_thread_document(
    mongo_client: MongoClient,
    character: Character,
    thread_id: str | None = None,
) -> dict:
    """Create or update API thread metadata."""
    now = datetime.now(UTC)
    thread_id = thread_id or make_thread_id(character)
    document = {
        "thread_id": thread_id,
        "character_slug": character.slug,
        "character_name": character.name,
        "provider": config.llm_provider,
        "model": config.active_model,
        "created_at": now,
        "updated_at": now,
    }
    mongo_client[config.mongodb_db_name]["threads"].update_one(
        {"thread_id": thread_id},
        {"$setOnInsert": document},
        upsert=True,
    )
    return document


def touch_thread_document(
    mongo_client: MongoClient,
    character: Character,
    thread_id: str,
    result: RoleplayState | dict[str, Any] | None = None,
):
    """Refresh API thread metadata after a chat turn."""
    update = {
        "character_slug": character.slug,
        "character_name": character.name,
        "provider": config.llm_provider,
        "model": config.active_model,
        "updated_at": datetime.now(UTC),
    }
    if result is not None:
        update["turn_count"] = result.get("turn_count", 0)
        update["message_count"] = len(result.get("messages", []))
    mongo_client[config.mongodb_db_name]["threads"].update_one(
        {"thread_id": thread_id},
        {
            "$set": update,
            "$setOnInsert": {
                "thread_id": thread_id,
                "created_at": datetime.now(UTC),
            },
        },
        upsert=True,
    )


def list_thread_documents(
    mongo_client: MongoClient,
    character: Character | None = None,
    limit: int = 20,
) -> list[dict]:
    """List API-created thread metadata."""
    query = {}
    if character is not None:
        query["character_slug"] = character.slug
    cursor = mongo_client[config.mongodb_db_name]["threads"].find(query).sort("updated_at", -1).limit(limit)
    return list(cursor)


def delete_thread(thread_id: str, mongo_client: MongoClient, qdrant_client=None) -> dict:
    """Delete all checkpoints and vector embeddings associated with a thread_id."""
    with character_activity():
        return _delete_thread(thread_id, mongo_client, qdrant_client)


def _delete_thread(thread_id: str, mongo_client: MongoClient, qdrant_client) -> dict:
    db = mongo_client[config.mongodb_db_name]
    thread_doc_del = db["threads"].delete_many({"thread_id": thread_id})
    checkpoint_del = db["checkpoints"].delete_many({"thread_id": thread_id})
    writes_del = db["checkpoint_writes"].delete_many({"thread_id": thread_id})
    blobs_del = db["checkpoint_blobs"].delete_many({"thread_id": thread_id})
    total_mongo = checkpoint_del.deleted_count + writes_del.deleted_count + blobs_del.deleted_count

    qdrant_deleted = False
    if qdrant_client is not None:
        try:
            from qdrant_client.http import models as qdrant_models

            from src.services.archive import COLLECTION_NAME

            collections = [c.name for c in qdrant_client.get_collections().collections]
            if COLLECTION_NAME in collections:
                filters: list[qdrant_models.Condition] = [
                    qdrant_models.FieldCondition(
                        key="thread_id",
                        match=qdrant_models.MatchValue(value=thread_id),
                    )
                ]
                qdrant_client.delete(
                    collection_name=COLLECTION_NAME,
                    points_selector=qdrant_models.FilterSelector(filter=qdrant_models.Filter(must=filters)),
                )
                qdrant_deleted = True
        except Exception:
            qdrant_deleted = False

    return {
        "thread_id": thread_id,
        "mongo_records_deleted": total_mongo + thread_doc_del.deleted_count,
        "qdrant_deleted": qdrant_deleted,
    }
