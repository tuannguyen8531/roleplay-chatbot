"""Gemini Developer API for text chat."""

import json
import logging
import os
from collections.abc import Callable
from time import monotonic
from typing import Any
from urllib.parse import quote

import httpx

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn, LeadingThinkStripper, read_error_body, strip_leading_think
from src.services.logger import LogCall, log_ai_request, log_ai_response, safe_url
from src.utils.enums import Provider

_logger = logging.getLogger(__name__)
_NORMAL_FINISH_REASONS = frozenset({"STOP"})
_TRUNCATED_FINISH_REASONS = frozenset({"MAX_TOKENS"})
_BLOCKED_FINISH_REASONS = frozenset(
    {
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
        "IMAGE_RECITATION",
    }
)


def _extract_gemini_text(event: dict[str, Any]) -> tuple[str, str | None]:
    block_reason = event.get("promptFeedback", {}).get("blockReason")
    if block_reason:
        raise RuntimeError(f"Gemini blocked the prompt: {block_reason}")
    candidates = event.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        return "", None
    candidate = candidates[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict) and not part.get("thought"))
    finish_reason = candidate.get("finishReason")
    return text, str(finish_reason) if finish_reason else None


def _check_finish_reason(finish_reason: str | None, model: str) -> bool:
    if not finish_reason:
        return False
    reason = finish_reason.strip().upper()
    if reason in _NORMAL_FINISH_REASONS:
        return True
    if reason in _TRUNCATED_FINISH_REASONS:
        _logger.warning("Gemini response truncated due to %s for model %s", reason, model)
        return True
    if reason in _BLOCKED_FINISH_REASONS:
        raise RuntimeError(f"Gemini blocked the response: {reason}")
    raise RuntimeError(f"Gemini ended abnormally: {reason}")


class GeminiProvider(BaseProvider):
    provider = Provider.GEMINI

    def _request_parts(self, messages: list[ChatTurn], *, stream: bool) -> tuple[str, dict[str, Any], dict[str, str]]:
        api_key = config.gemini_api_key or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("Set GEMINI_API_KEY or GOOGLE_API_KEY to use Gemini")

        system_parts = [{"text": turn["content"]} for turn in messages if turn["role"] == "system"]
        contents = [
            {"role": "model" if turn["role"] == "assistant" else "user", "parts": [{"text": turn["content"]}]}
            for turn in messages
            if turn["role"] != "system"
        ]
        payload: dict[str, Any] = {"contents": contents}
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}

        model = quote(self.model.removeprefix("models/"), safe="")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:{action}"
        return url, payload, {"x-goog-api-key": api_key}

    def generate(self, messages: list[ChatTurn], call: LogCall) -> str:
        url, payload, headers = self._request_parts(messages, stream=False)
        data = self.post(url, payload, call=call, headers=headers)
        text, finish_reason = _extract_gemini_text(data)
        _check_finish_reason(finish_reason, self.model)
        return strip_leading_think(text)

    def generate_stream(self, messages: list[ChatTurn], call: LogCall, on_delta: Callable[[str], None]) -> str:
        url, payload, headers = self._request_parts(messages, stream=True)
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
                if not payload_str or payload_str == "[DONE]":
                    continue

                event = json.loads(payload_str)
                if not isinstance(event, dict):
                    continue
                if event.get("error"):
                    error = event["error"]
                    message = error.get("message") if isinstance(error, dict) else None
                    raise RuntimeError(message or str(error))
                last_event = event

                delta_text, finish_reason = _extract_gemini_text(event)
                if _check_finish_reason(finish_reason, self.model):
                    finished = True
                visible = stripper.feed(delta_text)
                if visible:
                    chunks.append(visible)
                    on_delta(visible)

            tail = stripper.finish()
            if tail:
                chunks.append(tail)
                on_delta(tail)

            if not finished:
                raise RuntimeError("Gemini stream ended before the reply was complete")

            content = "".join(chunks)
            log_ai_response(
                call,
                response={**last_event, "candidates": [{"content": {"role": "model", "parts": [{"text": content}]}}]},
                status_code=response.status_code,
                duration_ms=round((monotonic() - start) * 1000, 1),
                **details,
            )
            return content
