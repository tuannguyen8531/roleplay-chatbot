"""FastAPI application assembly; run with ``uv run serve``."""

from fastapi import FastAPI

from src.api.dependencies import lifespan
from src.api.routes import router


def create_app() -> FastAPI:
    app = FastAPI(title="Roleplay Chatbot API", version="1.1.0", lifespan=lifespan)
    app.include_router(router, prefix="/api")
    # Preserve existing CLI integrations and API clients during the transition.
    app.include_router(router, include_in_schema=False)
    return app


app = create_app()
