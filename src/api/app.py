"""FastAPI application assembly; run with ``uv run serve``."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from src.api.dependencies import lifespan
from src.api.routes import router
from src.paths import WEB_DIR


def create_app(web_dist: Path = WEB_DIR / "dist") -> FastAPI:
    app = FastAPI(title="Roleplay Chatbot API", version="1.1.0", lifespan=lifespan)
    app.include_router(router, prefix="/api")
    # Preserve existing CLI integrations and API clients during the transition.
    app.include_router(router, include_in_schema=False)

    assets = web_dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="web-assets")

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def web_index() -> Response:
        index = web_dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        return PlainTextResponse("Build the web frontend with 'uv run build', then restart the server.", status_code=503)

    return app


app = create_app()
