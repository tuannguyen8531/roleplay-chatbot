"""Shared chat-message conversion and HTTP transport."""

import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from contextlib import suppress
from time import monotonic
from typing import Any, TypedDict

import httpx
from langchain_core.messages import AIMessage, BaseMessage

from src.services.logger import LogCall, log_ai_request, log_ai_response, log_error, safe_url
from src.utils.enums import Provider
from src.utils.helpers import message_content_to_text

_ROLES = {"system": "system", "human": "user", "ai": "assistant"}
_THINK_OPEN = "<think>"
_THINK_CLOSE = "</think>"
_THINK_PREFIX = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL | re.IGNORECASE)


def strip_leading_think(text: str) -> str:
    """Remove a leading <think>...</think> reasoning block from a full reply."""
    return _THINK_PREFIX.sub("", text)


def read_error_body(response: httpx.Response) -> Any:
    """Read an error HTTP response body for logging before raising."""
    response.read()
    try:
        return response.json()
    except ValueError:
        return response.text


class LeadingThinkStripper:
    """Incrementally strip a leading <think>...</think> block across stream chunks."""

    def __init__(self) -> None:
        self._state = "leading"
        self._buffer = ""

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        if self._state == "passthrough":
            return chunk

        self._buffer += chunk
        if self._state == "leading":
            stripped = self._buffer.lstrip()
            if not stripped:
                return ""
            lowered = stripped.lower()
            if lowered.startswith(_THINK_OPEN):
                self._state = "in_think"
                self._buffer = stripped[len(_THINK_OPEN) :]
            elif _THINK_OPEN.startswith(lowered):
                return ""
            else:
                self._state = "passthrough"
                output = self._buffer
                self._buffer = ""
                return output

        if self._state == "in_think":
            end_index = self._buffer.lower().find(_THINK_CLOSE)
            if end_index == -1:
                keep = len(_THINK_CLOSE) - 1
                if len(self._buffer) > keep:
                    self._buffer = self._buffer[-keep:]
                return ""
            self._state = "after_think"
            self._buffer = self._buffer[end_index + len(_THINK_CLOSE) :]

        if self._state == "after_think":
            stripped = self._buffer.lstrip()
            if not stripped:
                self._buffer = ""
                return ""
            self._state = "passthrough"
            self._buffer = ""
            return stripped

        return ""

    def finish(self) -> str:
        if self._state == "leading" and self._buffer:
            output = self._buffer
            self._buffer = ""
            self._state = "passthrough"
            return output
        self._buffer = ""
        return ""


class ChatTurn(TypedDict):
    role: str
    content: str


class BaseProvider(ABC):
    provider: Provider

    def __init__(self, model: str):
        self.model = model

    def invoke(
        self,
        messages: Sequence[BaseMessage],
        *,
        call_type: str = "generate",
        character_slug: str = "",
        thread_id: str = "",
        on_delta: Callable[[str], None] | None = None,
    ) -> AIMessage:
        call = LogCall(call_type, character_slug=character_slug, thread_id=thread_id)
        try:
            turns: list[ChatTurn] = [
                {"role": _ROLES[message.type], "content": message_content_to_text(message.content)} for message in messages
            ]
            content = self.generate(turns, call) if on_delta is None else self.generate_stream(turns, call, on_delta)
            if not content.strip():
                raise RuntimeError(f"{type(self).__name__} returned no text for {self.model}")
            return AIMessage(content=content)
        except Exception as error:
            url = ""
            if isinstance(error, httpx.HTTPError):
                with suppress(RuntimeError):
                    url = str(error.request.url)
            log_error(
                "LLM provider failed",
                error,
                url=url,
                call_id=call.call_id,
                type=call.call_type,
                provider=self.provider,
                model=self.model,
                character_slug=call.character_slug,
                thread_id=call.thread_id,
            )
            raise

    @abstractmethod
    def generate(self, messages: list[ChatTurn], call: LogCall) -> str: ...

    def generate_stream(self, messages: list[ChatTurn], call: LogCall, on_delta: Callable[[str], None]) -> str:
        content = self.generate(messages, call)
        on_delta(content)
        return content

    def post(self, url: str, payload: dict[str, Any], *, call: LogCall, headers: dict[str, str] | None = None) -> dict[str, Any]:
        details = {
            "provider": self.provider,
            "model": self.model,
            "url": safe_url(url),
            "character_slug": call.character_slug,
            "thread_id": call.thread_id,
        }
        log_ai_request(call, request=payload, **details)
        start = monotonic()
        response = httpx.post(url, json=payload, headers=headers, timeout=httpx.Timeout(300, connect=10))
        duration_ms = round((monotonic() - start) * 1000, 1)
        try:
            data = response.json()
        except ValueError:
            data = response.text
        log_ai_response(call, response=data, status_code=response.status_code, duration_ms=duration_ms, **details)
        response.raise_for_status()
        if not isinstance(data, dict):
            raise RuntimeError("Provider returned an invalid JSON response")
        return data
