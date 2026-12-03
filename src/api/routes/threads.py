"""FastAPI thread routes for the roleplay chatbot."""

import json
import logging
from collections.abc import Generator
from contextlib import closing

from anyio import CancelScope
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool

from src.api.dependencies import (
    ApiRuntime,
    _character_or_404,
    _finish_message,
    _run_message_for_character,
    _runtime,
    _thread_response_from_doc,
    _thread_response_from_state,
)
from src.api.schemas import (
    ChatMessage,
    CreateThreadRequest,
    DeleteThreadResponse,
    SendMessageRequest,
    SendMessageResponse,
    ThreadResponse,
)
from src.application.chat import chat_turn_events, get_graph_state, get_thread_character, message_to_dict
from src.config import config
from src.services.threads import (
    create_thread_document,
    delete_thread,
    get_thread_document,
    list_thread_documents,
)
from src.utils.enums import Provider
from src.utils.locks import character_activity

router = APIRouter()
logger = logging.getLogger(__name__)
STREAM_MEDIA_TYPE = "application/x-ndjson"


@router.post("/threads", response_model=ThreadResponse, status_code=201)
def create_thread(payload: CreateThreadRequest, request: Request):
    runtime = _runtime(request)
    with character_activity():
        character = _character_or_404(payload.character_slug)
        doc = create_thread_document(runtime.db, character)
        return _thread_response_from_doc(doc, greeting=character.greeting)


@router.get("/threads", response_model=list[ThreadResponse])
def get_threads(
    request: Request,
    character_slug: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    runtime = _runtime(request)
    character = _character_or_404(character_slug) if character_slug else None
    docs = list_thread_documents(runtime.db, character=character, limit=limit)
    return [_thread_response_from_doc(doc) for doc in docs]


@router.get("/threads/{thread_id}", response_model=ThreadResponse)
def get_thread(thread_id: str, request: Request):
    runtime = _runtime(request)
    doc = get_thread_document(runtime.db, thread_id)
    if doc:
        response = _thread_response_from_doc(doc)
        try:
            state_response = _thread_response_from_state(thread_id, runtime)
            response.turn_count = state_response.turn_count
            response.message_count = state_response.message_count
            response.conversation_summary = state_response.conversation_summary
        except HTTPException:
            pass
        return response
    return _thread_response_from_state(thread_id, runtime)


@router.get("/threads/{thread_id}/messages", response_model=list[ChatMessage])
def get_thread_messages(thread_id: str, request: Request):
    runtime = _runtime(request)
    state = get_graph_state(thread_id, runtime.checkpointer)
    if not state.values:
        doc = get_thread_document(runtime.db, thread_id)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Thread not found: {thread_id}")
        return []
    return [ChatMessage(**message_to_dict(message)) for message in state.values.get("messages", [])]


@router.post("/threads/{thread_id}/messages", response_model=SendMessageResponse)
def send_message(thread_id: str, payload: SendMessageRequest, request: Request):
    runtime = _runtime(request)
    wants_stream = STREAM_MEDIA_TYPE in request.headers.get("accept", "")
    with character_activity():
        character = get_thread_character(thread_id, runtime.checkpointer, runtime.db)
        if character is None:
            raise HTTPException(status_code=404, detail=f"Thread or active character not found: {thread_id}")

        if not (config.streaming and config.llm_provider == Provider.OLLAMA and wants_stream):
            return _run_message_for_character(runtime=runtime, character=character, thread_id=thread_id, message=payload.message)

    async def body():
        events = _stream_message(runtime, thread_id, payload.message)
        try:
            async for event in iterate_in_threadpool(events):
                yield event
        finally:
            with CancelScope(shield=True):
                await run_in_threadpool(events.close)

    return StreamingResponse(
        body(), media_type=STREAM_MEDIA_TYPE, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


def _stream_message(runtime: ApiRuntime, thread_id: str, message: str) -> Generator[str]:
    try:
        with character_activity():
            character = get_thread_character(thread_id, runtime.checkpointer, runtime.db)
            if character is None:
                raise HTTPException(status_code=404, detail="Thread or active character not found")
            with closing(
                chat_turn_events(
                    character=character,
                    thread_id=thread_id,
                    message=message,
                    checkpointer=runtime.checkpointer,
                    bg_executor=runtime.bg_executor,
                    stream=True,
                )
            ) as events:
                for event in events:
                    if isinstance(event, str):
                        yield json.dumps({"type": "delta", "text": event}) + "\n"
                    else:
                        result = _finish_message(runtime, character, thread_id, event)
                        yield json.dumps({"type": "done", "result": result.model_dump()}) + "\n"
    except HTTPException as error:
        yield json.dumps({"type": "error", "message": error.detail}) + "\n"
    except Exception:
        logger.exception("Streaming chat failed for thread %s", thread_id)
        yield json.dumps({"type": "error", "message": "The reply could not be completed."}) + "\n"


@router.delete("/threads/{thread_id}", response_model=DeleteThreadResponse)
def remove_thread(thread_id: str, request: Request):
    runtime = _runtime(request)
    result = delete_thread(thread_id, runtime.db)
    return DeleteThreadResponse(
        thread_id=thread_id,
        deleted=result["records_deleted"] > 0 or result["archive_deleted"],
        records_deleted=result["records_deleted"],
        archive_deleted=result["archive_deleted"],
    )
