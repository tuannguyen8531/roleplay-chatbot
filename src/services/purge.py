"""Erase the stored data owned by a deleted character."""

import re
from typing import Any

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from pymongo.database import Database
from qdrant_client import QdrantClient
from qdrant_client.http.models import (
    Condition,
    ExtendedPointId,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointIdsList,
    UpdateStatus,
)

from src.config import config
from src.models.character import Character
from src.services.archive import COLLECTION_NAME
from src.services.threads import thread_prefixes

_CHECKPOINTS = ("checkpoints", "checkpoint_writes", "checkpoint_blobs")


def purge_character(db: Database[dict[str, Any]], character: Character, profile: dict, qdrant: QdrantClient | None) -> None:
    slug = character.slug
    name = character.name.lower()
    namesakes = [
        doc
        for doc in db["characters"].find({"_id": {"$ne": profile["_id"]}}, {"name": 1, "generated_slug": 1})
        if doc.get("name", "").casefold() == character.name.casefold()
    ]
    unique_name = not namesakes
    prefixes = [prefix for prefix in thread_prefixes(character) if unique_name or character.generated_slug or prefix != name]
    pattern = re.compile(rf"^(?:{'|'.join(re.escape(prefix) for prefix in prefixes)})-[a-f0-9]{{8}}$") if prefixes else None

    threads = db["threads"]
    owned = set(threads.distinct("thread_id", {"character_slug": slug}))
    if unique_name:
        owned.update(threads.distinct("thread_id", {"character_name": character.name, "character_slug": {"$in": [None, ""]}}))
    # MongoDBSaver stores each checkpoint metadata value as a serialized (type, bytes) pair.
    serializer = JsonPlusSerializer()
    checkpoint_owner = {"metadata.character_slug": list(serializer.dumps_typed(slug))}
    owned.update(db["checkpoints"].distinct("thread_id", checkpoint_owner))
    owned.update(profile.get("purge_thread_ids", []))
    foreign = set()
    if pattern is not None:
        prefix_query = {"thread_id": {"$regex": pattern}}
        foreign.update(
            threads.distinct("thread_id", {**prefix_query, "character_slug": {"$exists": True, "$nin": [slug, "", None]}})
        )
        foreign.update(
            db["checkpoints"].distinct(
                "thread_id",
                {**prefix_query, "metadata.character_slug": {"$exists": True}, "$nor": [checkpoint_owner]},
            )
        )
        for collection in ("threads", *_CHECKPOINTS):
            owned.update(ident for ident in db[collection].distinct("thread_id", prefix_query) if ident not in foreign)
    owned.difference_update(foreign)

    def owns_thread(thread: str) -> bool:
        return thread not in foreign and (thread in owned or (pattern is not None and pattern.fullmatch(thread) is not None))

    before_archive = owned.copy()
    client = qdrant if qdrant is not None else QdrantClient(url=config.qdrant_url, timeout=5)
    try:
        point_ids: list[ExtendedPointId] = []
        if client.collection_exists(COLLECTION_NAME):
            filters: list[Condition] = [
                FieldCondition(key="character_slug", match=MatchValue(value=slug)),
                FieldCondition(key="character_name", match=MatchValue(value=name)),
            ]
            if owned:
                filters.append(FieldCondition(key="thread_id", match=MatchAny(any=sorted(owned))))
            offset = None
            while True:
                points, offset = client.scroll(
                    collection_name=COLLECTION_NAME,
                    scroll_filter=Filter(should=filters),
                    offset=offset,
                    with_payload=["character_slug", "character_name", "thread_id"],
                    with_vectors=False,
                    limit=256,
                )
                for point in points:
                    payload = point.payload or {}
                    owner, thread = payload.get("character_slug"), payload.get("thread_id")
                    if owner and owner != slug:
                        continue
                    if not owner and thread and (not isinstance(thread, str) or not owns_thread(thread)):
                        continue
                    if not owner and not thread and not (unique_name and payload.get("character_name") == name):
                        continue
                    point_ids.append(point.id)
                    if isinstance(thread, str) and thread and thread not in foreign:
                        owned.add(thread)
                if offset is None:
                    break

        archive_only = sorted(owned - before_archive)
        if archive_only:
            foreign.update(
                threads.distinct(
                    "thread_id",
                    {"thread_id": {"$in": archive_only}, "character_slug": {"$exists": True, "$nin": [slug, "", None]}},
                )
            )
            owned.difference_update(foreign)
            archive_only = sorted(owned - before_archive)
        if archive_only:
            db["characters"].update_one({"_id": profile["_id"]}, {"$addToSet": {"purge_thread_ids": {"$each": archive_only}}})
        for start in range(0, len(point_ids), 1000):
            deleted = client.delete(COLLECTION_NAME, PointIdsList(points=point_ids[start : start + 1000]), wait=True)
            if deleted.status != UpdateStatus.COMPLETED:
                raise RuntimeError("Qdrant did not complete character archive deletion")
    finally:
        if qdrant is None:
            client.close()

    ids = sorted(owned)
    for start in range(0, len(ids), 1000):
        query = {"thread_id": {"$in": ids[start : start + 1000]}}
        for collection in (*_CHECKPOINTS, "threads"):
            db[collection].delete_many(query)
    facts = db["user_facts"]
    facts.delete_many({"character_slug": slug})
    if not character.generated_slug and not any(not other.get("generated_slug") for other in namesakes):
        facts.delete_many({"character_name": name, "character_slug": {"$in": [None, ""]}})
