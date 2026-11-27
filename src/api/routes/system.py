"""FastAPI entrypoint for the roleplay chatbot."""

from fastapi import APIRouter, Request

from src.api.dependencies import _runtime
from src.api.schemas import (
    HealthResponse,
)
from src.application.runtime import (
    public_config,
)
from src.config import config

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health(request: Request):
    runtime = _runtime(request)
    return HealthResponse(
        status="ok",
        mongo="ok",
        qdrant="ok" if runtime.qdrant_client is not None else "disabled",
        provider=config.llm_provider,
    )


@router.get("/config")
def get_config():
    return public_config()
