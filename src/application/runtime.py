"""Initialize shared CLI/API dependencies and background workers."""

import atexit
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields

from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from src.config import config
from src.services.characters import initialize_character_store


def public_config() -> dict:
    """Return config fields safe to expose over CLI/API."""
    data = {}
    for field in fields(config):
        name = field.name
        value = getattr(config, name)
        if "key" in name.lower() or "password" in name.lower():
            data[name] = bool(value)
        else:
            data[name] = value
    data["active_model"] = config.active_model
    data["utility_model"] = config.utility_model
    data["qdrant_url"] = config.qdrant_url
    return data


def connect_mongo() -> tuple[MongoClient, MongoDBSaver]:
    """Connect MongoDB, initialize shared node clients, and load characters."""
    mongo_client = MongoClient(config.mongodb_uri)
    mongo_client.admin.command("ping")
    checkpointer = MongoDBSaver(mongo_client, db_name=config.mongodb_db_name)

    from src.graph.nodes.diary import set_mongo_client as diary_set_mongo
    from src.graph.nodes.entry import set_mongo_client as entry_set_mongo

    entry_set_mongo(mongo_client)
    diary_set_mongo(mongo_client)
    initialize_character_store(mongo_client, db_name=config.mongodb_db_name)

    return mongo_client, checkpointer


def connect_qdrant():
    """Connect Qdrant if available and share the client with graph nodes."""
    from qdrant_client import QdrantClient

    qdrant_client = QdrantClient(url=config.qdrant_url, timeout=5)
    qdrant_client.get_collections()

    from src.graph.nodes.entry import set_qdrant_client

    set_qdrant_client(qdrant_client)
    return qdrant_client


def setup_background_executor(register_atexit: bool = True) -> ThreadPoolExecutor:
    """Create and register the shared background executor."""
    bg_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bg")

    from src.graph.nodes.entry import set_bg_executor

    set_bg_executor(bg_executor)

    if register_atexit:
        atexit.register(lambda: bg_executor.shutdown(wait=True))

    return bg_executor


def shutdown_background_executor(bg_executor: ThreadPoolExecutor | None):
    """Shutdown a background executor if present."""
    if bg_executor is not None:
        bg_executor.shutdown(wait=True)
