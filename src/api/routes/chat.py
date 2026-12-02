"""FastAPI entrypoint for the roleplay chatbot."""

from fastapi import APIRouter, Request

from src.api.dependencies import (
    _assert_thread_belongs_to_character,
    _character_or_404,
    _run_message_for_character,
    _runtime,
)
from src.api.schemas import (
    ChatRequest,
    SendMessageResponse,
)
from src.services.threads import (
    create_thread_document,
)
from src.utils.locks import character_activity

router = APIRouter()


@router.post("/chat", response_model=SendMessageResponse)
def chat(payload: ChatRequest, request: Request):
    runtime = _runtime(request)
    with character_activity():
        character = _character_or_404(payload.character)

        if payload.thread_id:
            thread_id = payload.thread_id
            _assert_thread_belongs_to_character(runtime=runtime, thread_id=thread_id, character=character)
        else:
            doc = create_thread_document(runtime.mongo_client, character)
            thread_id = doc["thread_id"]

        return _run_message_for_character(
            runtime=runtime,
            character=character,
            thread_id=thread_id,
            message=payload.message,
        )
