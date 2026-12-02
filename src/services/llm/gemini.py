"""Gemini Developer API for text chat."""

import os
from urllib.parse import quote

from src.config import config
from src.services.llm.base import BaseProvider, ChatTurn
from src.services.logger import LogCall
from src.utils.enums import Provider


class GeminiProvider(BaseProvider):
    provider = Provider.GEMINI

    def generate(self, messages: list[ChatTurn], call: LogCall) -> str:
        api_key = config.gemini_api_key or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("Set GEMINI_API_KEY or GOOGLE_API_KEY to use Gemini")

        system_parts = [{"text": turn["content"]} for turn in messages if turn["role"] == "system"]
        contents = [
            {"role": "model" if turn["role"] == "assistant" else "user", "parts": [{"text": turn["content"]}]}
            for turn in messages
            if turn["role"] != "system"
        ]
        payload: dict[str, object] = {"contents": contents}
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}

        model = quote(self.model.removeprefix("models/"), safe="")
        data = self.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            payload,
            call=call,
            headers={"x-goog-api-key": api_key},
        )
        block_reason = data.get("promptFeedback", {}).get("blockReason")
        if block_reason:
            raise RuntimeError(f"Gemini blocked the prompt: {block_reason}")
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        return "".join(part.get("text", "") for part in parts if not part.get("thought"))
