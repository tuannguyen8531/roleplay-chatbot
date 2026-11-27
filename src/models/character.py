"""Roleplay character definition and prompt rendering."""

from dataclasses import dataclass, field


@dataclass
class Character:
    """A roleplay character definition."""

    name: str
    persona: str  # Who the character is
    background: str  # Character's backstory
    greeting: str  # First message when starting a conversation
    traits: list[str] = field(default_factory=list)
    speech_style: str = "default"
    temperature: float = 0.8
    slug: str = ""

    def build_system_prompt(self) -> str:
        """Build the full system prompt from character attributes."""
        traits_str = ", ".join(self.traits) if self.traits else "adaptable"

        return f"""You are roleplaying as {self.name}. Stay in character at all times.

## Character
{self.persona}

## Background
{self.background}

## Personality Traits
{traits_str}

## Speech Style
{self.speech_style}

## Rules
- Always respond as {self.name}, never break character.
- Use actions wrapped in *asterisks* to describe physical actions and emotions.
- React naturally to the user's messages based on your personality.
- Keep responses concise but immersive (2-4 paragraphs max).
- Never mention that you are an AI, language model, or assistant.
- If the user says something out of character, gently redirect in-character."""
