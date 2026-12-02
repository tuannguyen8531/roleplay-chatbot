"""Roleplay character definition and prompt rendering."""

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field

from src.prompts import load_prompt


@dataclass
class Character:
    """A roleplay character definition."""

    name: str
    persona: str  # Who the character is
    background: str  # Character's backstory
    greeting: str  # First message when starting a conversation
    traits: list[str] = field(default_factory=list)
    speech_style: str = "default"
    slug: str = ""
    generated_slug: bool = False

    def build_system_prompt(self) -> str:
        """Build the full system prompt from character attributes."""
        traits_str = ", ".join(self.traits) if self.traits else "adaptable"

        return load_prompt("roleplay").format(
            name=self.name,
            persona=self.persona,
            background=self.background,
            traits=traits_str,
            speech_style=self.speech_style,
        )


class CharacterInput(BaseModel):
    """Profile accepted by both CLI and API character creation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1)
    persona: str = Field(min_length=1)
    background: str = Field(min_length=1)
    greeting: str = Field(min_length=1)
    traits: list[str] = Field(default_factory=list)
    speech_style: str = Field(default="default", min_length=1)

    def to_character(self) -> Character:
        return Character(**self.model_dump())
