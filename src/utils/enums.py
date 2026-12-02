"""Shared application enums."""

from enum import StrEnum


class Provider(StrEnum):
    OLLAMA = "ollama"
    GEMINI = "gemini"
    OPENAI = "openai"
