"""HTTP routes grouped by resource."""

from fastapi import APIRouter

from src.api.routes import characters, chat, system, threads

router = APIRouter()
for group in (system, characters, chat, threads):
    router.include_router(group.router)
