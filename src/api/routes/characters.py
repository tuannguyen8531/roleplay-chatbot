"""FastAPI entrypoint for the roleplay chatbot."""

from fastapi import APIRouter, HTTPException, Request, Response

from src.api.dependencies import _character_or_404, _preview, _runtime
from src.api.schemas import (
    CharacterDetail,
    CharacterSummary,
)
from src.models.character import Character, CharacterInput
from src.services.characters import CharacterPurgeError, create_character, delete_character, list_characters

router = APIRouter()


@router.get("/characters", response_model=list[CharacterSummary])
def get_characters():
    return [
        CharacterSummary(slug=character.slug, name=character.name, background=_preview(character.background))
        for character in list_characters()
    ]


@router.get("/characters/{slug}", response_model=CharacterDetail)
def get_character_detail(slug: str):
    return _detail(_character_or_404(slug))


@router.post("/characters", response_model=CharacterDetail, status_code=201)
def add_character(payload: CharacterInput, request: Request):
    _runtime(request)
    return _detail(create_character(payload.to_character()))


@router.delete("/characters/{slug}", status_code=204)
def remove_character(slug: str, request: Request) -> Response:
    runtime = _runtime(request)
    try:
        deleted = delete_character(slug, runtime.qdrant_client)
    except CharacterPurgeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Character not found: {slug}")
    return Response(status_code=204)


def _detail(character: Character) -> CharacterDetail:
    return CharacterDetail(
        slug=character.slug,
        name=character.name,
        background=character.background,
        persona=character.persona,
        greeting=character.greeting,
        traits=character.traits,
        speech_style=character.speech_style,
    )
