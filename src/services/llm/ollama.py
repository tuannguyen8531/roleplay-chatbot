"""Ollama native chat API."""

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn
from src.services.logger import LogCall
from src.utils.enums import Provider


class OllamaProvider(BaseProvider):
    provider = Provider.OLLAMA

    def generate(self, messages: list[ChatTurn], call: LogCall) -> str:
        data = self.post(
            f"{config.ollama_base_url.rstrip('/')}/api/chat",
            {"model": self.model, "messages": messages, "stream": False, "options": {"num_ctx": config.ollama_num_ctx}},
            call=call,
        )
        return data.get("message", {}).get("content") or ""
