"""OpenAI-compatible Chat Completions API."""

import re

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn
from src.services.logger import LogCall
from src.utils.enums import Provider
from src.utils.helpers import message_content_to_text

_THINK_PREFIX = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)


class OpenAIProvider(BaseProvider):
    provider = Provider.OPENAI

    def generate(self, messages: list[ChatTurn], call: LogCall) -> str:
        base_url = config.openai_base_url.strip().rstrip("/").removesuffix("/chat/completions")
        if not base_url or not self.model.strip():
            raise ValueError("Set OPENAI_BASE_URL and OPENAI_MODEL to use an OpenAI-compatible provider")

        headers = {"Authorization": f"Bearer {config.openai_api_key}"} if config.openai_api_key else None
        data = self.post(
            f"{base_url}/chat/completions",
            {"model": self.model, "messages": messages, "stream": False},
            call=call,
            headers=headers,
        )
        choices = data.get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        if not isinstance(content, (str, list)):
            return ""
        return _THINK_PREFIX.sub("", message_content_to_text(content))
