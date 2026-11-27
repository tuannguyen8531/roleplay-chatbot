"""FastAPI entrypoint for the roleplay chatbot."""

from fastapi import APIRouter, HTTPException, Query, Request

from src.api.dependencies import (
    _character_or_404,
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
from src.application.chat import get_graph_state, get_thread_character, message_to_dict
from src.config import config
from src.services.threads import (
    create_thread_document,
    delete_thread,
    list_thread_documents,
)

router = APIRouter()


@router.post("/threads", response_model=ThreadResponse, status_code=201)
def create_thread(payload: CreateThreadRequest, request: Request):
    runtime = _runtime(request)
    character = _character_or_404(payload.character_slug)
    doc = create_thread_document(runtime.mongo_client, character)
    return _thread_response_from_doc(doc, greeting=character.greeting)


@router.get("/threads", response_model=list[ThreadResponse])
def get_threads(
    request: Request,
    character_slug: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
):
    runtime = _runtime(request)
    character = _character_or_404(character_slug) if character_slug else None
    docs = list_thread_documents(runtime.mongo_client, character=character, limit=limit)
    return [_thread_response_from_doc(doc) for doc in docs]


@router.get("/threads/{thread_id}", response_model=ThreadResponse)
def get_thread(thread_id: str, request: Request):
    runtime = _runtime(request)
    doc = runtime.mongo_client[config.mongodb_db_name]["threads"].find_one({"thread_id": thread_id})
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
        doc = runtime.mongo_client[config.mongodb_db_name]["threads"].find_one({"thread_id": thread_id})
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Thread not found: {thread_id}")
        return []
    return [ChatMessage(**message_to_dict(message)) for message in state.values.get("messages", [])]


@router.post("/threads/{thread_id}/messages", response_model=SendMessageResponse)
def send_message(thread_id: str, payload: SendMessageRequest, request: Request):
    runtime = _runtime(request)
    character = get_thread_character(thread_id, runtime.checkpointer)
    if character is None:
        doc = runtime.mongo_client[config.mongodb_db_name]["threads"].find_one({"thread_id": thread_id})
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Thread not found: {thread_id}")
        character = _character_or_404(doc["character_slug"])

    return _run_message_for_character(
        runtime=runtime,
        character=character,
        thread_id=thread_id,
        message=payload.message,
    )


@router.delete("/threads/{thread_id}", response_model=DeleteThreadResponse)
def remove_thread(thread_id: str, request: Request):
    runtime = _runtime(request)
    result = delete_thread(thread_id, runtime.mongo_client, runtime.qdrant_client)
    return DeleteThreadResponse(
        thread_id=thread_id,
        deleted=result["mongo_records_deleted"] > 0 or result["qdrant_deleted"],
        mongo_records_deleted=result["mongo_records_deleted"],
        qdrant_deleted=result["qdrant_deleted"],
    )
