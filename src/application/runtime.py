"""Initialize shared CLI/API dependencies and background workers."""

import atexit
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from src.config import SECRET_FIELDS, config
from src.services.characters import initialize_character_store
from src.services.database import Database


def public_config() -> dict:
    """Return config fields safe to expose over CLI/API."""
    data = {}
    for field in fields(config):
        name = field.name
        value = getattr(config, name)
        if name in SECRET_FIELDS:
            data[name] = bool(value)
        else:
            data[name] = value
    data["active_model"] = config.active_model
    data["utility_model"] = config.utility_model
    data["active_embed_model"] = config.active_embed_model
    return data


def connect_database(path: Path | str | None = None) -> tuple[Database, SqliteSaver]:
    """Open the unified SQLite database, bind graph nodes, and initialize characters."""
    db = Database(path)

    from src.graph.nodes.diary import set_database as diary_set_database
    from src.graph.nodes.entry import set_database as entry_set_database

    entry_set_database(db)
    diary_set_database(db)
    initialize_character_store(db)

    return db, db.checkpointer


def setup_background_executor(register_atexit: bool = True) -> ThreadPoolExecutor:
    """Create and register the shared background executor."""
    bg_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="bg")

    from src.graph.nodes.entry import set_bg_executor

    set_bg_executor(bg_executor)

    if register_atexit:
        atexit.register(lambda: bg_executor.shutdown(wait=True))

    return bg_executor


def shutdown_background_executor(bg_executor: ThreadPoolExecutor | None) -> None:
    """Shutdown a background executor if present."""
    if bg_executor is not None:
        bg_executor.shutdown(wait=True)
