"""FastAPI entrypoint for the roleplay chatbot."""

from fastapi import APIRouter

from src.api.dependencies import _character_or_404, _preview
from src.api.schemas import (
    CharacterDetail,
    CharacterSummary,
)
from src.services.characters import get_character, list_characters

router = APIRouter()


@router.get("/characters", response_model=list[CharacterSummary])
def get_characters():
    characters = []
    for slug in list_characters():
        character = get_character(slug)
        if character is None:
            continue
        characters.append(
            CharacterSummary(
                slug=slug,
                name=character.name,
                background=_preview(character.background),
            )
        )
    return characters


@router.get("/characters/{slug}", response_model=CharacterDetail)
def get_character_detail(slug: str):
    character = _character_or_404(slug)
    return CharacterDetail(
        slug=character.slug,
        name=character.name,
        background=character.background,
        persona=character.persona,
        greeting=character.greeting,
        traits=character.traits,
        speech_style=character.speech_style,
        temperature=character.temperature,
    )
