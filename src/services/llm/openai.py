"""OpenAI-compatible Chat Completions API."""

import json
from collections.abc import Callable
from time import monotonic
from typing import Any

import httpx

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn, LeadingThinkStripper, read_error_body, strip_leading_think
from src.services.logger import LogCall, log_ai_request, log_ai_response, safe_url
from src.utils.enums import Provider

_REASONING_PART_TYPES = frozenset({"reasoning", "thinking", "thought"})


def _extract_visible_text(content: Any) -> str:
    """Extract visible text from a string or content-part list, skipping reasoning parts."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for item in content:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            part_type = str(item.get("type", "")).lower()
            if part_type in _REASONING_PART_TYPES or item.get("thought"):
                continue
            text = item.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def _format_stream_error(error: Any) -> str:
    if isinstance(error, dict):
        message = error.get("message")
        if isinstance(message, str) and message.strip():
            return message
    return str(error)


class OpenAIProvider(BaseProvider):
    provider = Provider.OPENAI

    def _endpoint_and_headers(self) -> tuple[str, dict[str, str] | None]:
        base_url = config.openai_base_url.strip().rstrip("/").removesuffix("/chat/completions")
        if not base_url or not self.model.strip():
            raise ValueError("Set OPENAI_BASE_URL and OPENAI_MODEL to use an OpenAI-compatible provider")
        headers = {"Authorization": f"Bearer {config.openai_api_key}"} if config.openai_api_key else None
        return f"{base_url}/chat/completions", headers

    def generate(self, messages: list[ChatTurn], call: LogCall) -> str:
        url, headers = self._endpoint_and_headers()
        data = self.post(
            url,
            {"model": self.model, "messages": messages, "stream": False},
            call=call,
            headers=headers,
        )
        choices = data.get("choices") or []
        content = choices[0].get("message", {}).get("content") if choices else None
        return strip_leading_think(_extract_visible_text(content))

    def generate_stream(self, messages: list[ChatTurn], call: LogCall, on_delta: Callable[[str], None]) -> str:
        url, headers = self._endpoint_and_headers()
        payload = {"model": self.model, "messages": messages, "stream": True}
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
        done = False
        finished = False
        last_event: dict[str, Any] = {}

        with httpx.stream("POST", url, json=payload, headers=headers, timeout=httpx.Timeout(300, connect=10)) as response:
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

            for raw_line in response.iter_lines():
                line = raw_line.strip()
                if not line or line.startswith(":") or not line.startswith("data:"):
                    continue
                payload_str = line[5:].strip()
                if not payload_str:
                    continue
                if payload_str == "[DONE]":
                    done = True
                    break

                event = json.loads(payload_str)
                if not isinstance(event, dict):
                    continue
                if event.get("error"):
                    raise RuntimeError(_format_stream_error(event["error"]))
                last_event = event

                choices = event.get("choices") or []
                if not choices or not isinstance(choices[0], dict):
                    continue
                choice = choices[0]
                if choice.get("finish_reason") is not None:
                    finished = True

                delta = choice.get("delta")
                if not isinstance(delta, dict):
                    delta = choice.get("message") if isinstance(choice.get("message"), dict) else {}
                visible = stripper.feed(_extract_visible_text(delta.get("content")))
                if visible:
                    chunks.append(visible)
                    on_delta(visible)

            tail = stripper.finish()
            if tail:
                chunks.append(tail)
                on_delta(tail)

            if not (done or finished):
                raise RuntimeError("OpenAI-compatible stream ended before the reply was complete")

            content = "".join(chunks)
            log_ai_response(
                call,
                response={**last_event, "choices": [{"message": {"role": "assistant", "content": content}}]},
                status_code=response.status_code,
                duration_ms=round((monotonic() - start) * 1000, 1),
                **details,
            )
            return content
