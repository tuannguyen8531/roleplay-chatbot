"""Ollama native chat API."""

import json
from collections.abc import Callable
from time import monotonic

import httpx

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn, LeadingThinkStripper, read_error_body, strip_leading_think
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
        return strip_leading_think(data.get("message", {}).get("content") or "")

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
        stripper = LeadingThinkStripper()
        with httpx.stream("POST", url, json=payload, timeout=httpx.Timeout(300, connect=10)) as response:
            if not response.is_success:
                error_body = read_error_body(response)
                log_ai_response(
                    call,
                    response=error_body,
                    status_code=response.status_code,
                    duration_ms=round((monotonic() - start) * 1000, 1),
                    **details,
                )
                response.raise_for_status()
            for line in response.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise RuntimeError(str(event["error"]))
                delta = event.get("message", {}).get("content")
                if delta:
                    visible = stripper.feed(delta)
                    if visible:
                        chunks.append(visible)
                        on_delta(visible)
                if event.get("done"):
                    tail = stripper.finish()
                    if tail:
                        chunks.append(tail)
                        on_delta(tail)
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
