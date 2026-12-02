"""FastAPI entrypoint for the roleplay chatbot."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Request
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient
from qdrant_client import QdrantClient

from src.api.schemas import (
    SendMessageResponse,
    ThreadResponse,
)
from src.application.chat import (
    get_graph_state,
    get_thread_character,
    run_chat_turn,
)
from src.application.runtime import (
    connect_mongo,
    connect_qdrant,
    setup_background_executor,
    shutdown_background_executor,
)
from src.config import config, ensure_settings_file
from src.models.character import Character
from src.services.characters import get_character
from src.services.threads import (
    touch_thread_document,
)
from src.utils.helpers import message_content_to_text


@dataclass
class ApiRuntime:
    mongo_client: MongoClient
    checkpointer: MongoDBSaver
    bg_executor: ThreadPoolExecutor
    qdrant_client: QdrantClient | None = None


def _preview(text: str, limit: int = 96) -> str:
    value = text.replace("\n", " ")
    return f"{value[: limit - 3]}..." if len(value) > limit else value


def _runtime(request: Request) -> ApiRuntime:
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        raise HTTPException(status_code=503, detail="API runtime is not ready")
    return runtime


def _character_or_404(slug: str) -> Character:
    character = get_character(slug)
    if character is None:
        raise HTTPException(status_code=404, detail=f"Character not found: {slug}")
    return character


def _thread_response_from_doc(doc: dict, greeting: str | None = None) -> ThreadResponse:
    return ThreadResponse(
        thread_id=doc["thread_id"],
        character_slug=doc.get("character_slug", ""),
        character_name=doc.get("character_name", ""),
        greeting=greeting,
        provider=doc.get("provider"),
        model=doc.get("model"),
        turn_count=doc.get("turn_count", 0),
        message_count=doc.get("message_count", 0),
        created_at=doc.get("created_at"),
        updated_at=doc.get("updated_at"),
    )


def _thread_response_from_state(thread_id: str, runtime: ApiRuntime) -> ThreadResponse:
    state = get_graph_state(thread_id, runtime.checkpointer)
    if not state.values:
        raise HTTPException(status_code=404, detail=f"Thread not found: {thread_id}")

    character_name = state.values.get("character_name", "")
    character_slug = state.values.get("character_slug", "")
    character_id = character_slug or character_name
    character = get_character(character_id) if character_id else None
    messages = state.values.get("messages", [])
    return ThreadResponse(
        thread_id=thread_id,
        character_slug=character.slug if character else character_slug,
        character_name=character.name if character else character_name,
        provider=config.llm_provider,
        model=config.active_model,
        turn_count=state.values.get("turn_count", 0),
        message_count=len(messages),
        conversation_summary=state.values.get("conversation_summary", ""),
    )


def _assert_thread_belongs_to_character(
    *,
    runtime: ApiRuntime,
    thread_id: str,
    character: Character,
) -> None:
    """Ensure an existing thread belongs to the requested character."""
    doc = runtime.mongo_client[config.mongodb_db_name]["threads"].find_one({"thread_id": thread_id})
    if doc is not None:
        if doc.get("character_slug") != character.slug:
            raise HTTPException(
                status_code=409,
                detail=(f"Thread {thread_id} belongs to character {doc.get('character_slug')}, not {character.slug}"),
            )
        return

    thread_character = get_thread_character(thread_id, runtime.checkpointer)
    if thread_character is None:
        raise HTTPException(status_code=404, detail=f"Thread not found: {thread_id}")
    if thread_character.slug != character.slug:
        raise HTTPException(
            status_code=409,
            detail=(f"Thread {thread_id} belongs to character {thread_character.slug}, not {character.slug}"),
        )


def _run_message_for_character(
    *,
    runtime: ApiRuntime,
    character: Character,
    thread_id: str,
    message: str,
) -> SendMessageResponse:
    """Run one message and serialize the API response."""
    result = run_chat_turn(
        character=character,
        thread_id=thread_id,
        message=message,
        checkpointer=runtime.checkpointer,
        bg_executor=runtime.bg_executor,
    )
    touch_thread_document(
        runtime.mongo_client,
        character,
        thread_id,
        result=cast(dict[str, Any], result),
    )
    ai_message = result["messages"][-1]
    return SendMessageResponse(
        thread_id=thread_id,
        character_slug=character.slug,
        character_name=character.name,
        response=message_content_to_text(ai_message.content),
        turn_count=result.get("turn_count", 0),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_settings_file(config)
    mongo_client, checkpointer = connect_mongo()
    qdrant_client = None
    try:
        qdrant_client = connect_qdrant()
    except Exception:
        qdrant_client = None

    bg_executor = setup_background_executor(register_atexit=False)
    app.state.runtime = ApiRuntime(
        mongo_client=mongo_client,
        checkpointer=checkpointer,
        bg_executor=bg_executor,
        qdrant_client=qdrant_client,
    )
    try:
        yield
    finally:
        shutdown_background_executor(bg_executor)
        mongo_client.close()
