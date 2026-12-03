"""Ollama native chat API."""

import json
from collections.abc import Callable
from time import monotonic

import httpx

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn
from src.services.logger import LogCall, log_ai_request, log_ai_response, safe_url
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

    def generate_stream(self, messages: list[ChatTurn], call: LogCall, on_delta: Callable[[str], None]) -> str:
        url = f"{config.ollama_base_url.rstrip('/')}/api/chat"
        payload = {"model": self.model, "messages": messages, "stream": True, "options": {"num_ctx": config.ollama_num_ctx}}
        details = {
            "provider": self.provider,
            "model": self.model,
            "url": safe_url(url),
            "character_slug": call.character_slug,
            "thread_id": call.thread_id,
        }
        log_ai_request(call, request=payload, **details)
        start = monotonic()
        chunks: list[str] = []
        with httpx.stream("POST", url, json=payload, timeout=httpx.Timeout(300, connect=10)) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise RuntimeError(str(event["error"]))
                delta = event.get("message", {}).get("content")
                if delta:
                    chunks.append(delta)
                    on_delta(delta)
                if event.get("done"):
                    content = "".join(chunks)
                    log_ai_response(
                        call,
                        response={**event, "message": {"role": "assistant", "content": content}},
                        status_code=response.status_code,
                        duration_ms=round((monotonic() - start) * 1000, 1),
                        **details,
                    )
                    return content
        raise RuntimeError("Ollama stream ended before the reply was complete")
