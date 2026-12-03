"""Shared chat-message conversion and HTTP transport."""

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
