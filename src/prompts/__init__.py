"""Load Markdown prompt templates bundled with the application."""

from functools import cache
from pathlib import Path


@cache
def load_prompt(name: str) -> str:
    return Path(__file__).with_name(f"{name}.md").read_text(encoding="utf-8").removesuffix("\n")
