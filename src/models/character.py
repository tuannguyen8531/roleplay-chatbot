"""Roleplay character definition and prompt rendering."""

from dataclasses import dataclass, field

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
