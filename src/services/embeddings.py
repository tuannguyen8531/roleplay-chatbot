"""Embedding providers for conversation archive vector search."""

import os
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import quote

import httpx

from src.config import config, format_embed_storage_key
from src.utils.enums import Provider


def _coerce_vector(raw: object, provider_name: str) -> list[float]:
    if not isinstance(raw, list) or not raw or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in raw):
        raise RuntimeError(f"{provider_name} returned an invalid embedding vector")
    return [float(v) for v in raw]


class BaseEmbeddingProvider(ABC):
    provider: Provider

    def __init__(self, model: str):
        self.model = model

    @property
    def storage_key(self) -> str:
        """Canonical archive key isolating vectors across embedding providers, endpoints, and models."""
        return format_embed_storage_key(
            self.provider.value,
            self.model,
            openai_base_url=config.effective_openai_embed_base_url if self.provider == Provider.OPENAI else "",
        )

    def embed(self, text: str) -> list[float]:
        vectors = self.embed_batch([text])
        if len(vectors) != 1:
            raise RuntimeError(f"{type(self).__name__} returned {len(vectors)} embeddings for 1 input")
        return vectors[0]

    @abstractmethod
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...

    def post(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
        timeout: float = 15,
    ) -> dict[str, Any]:
        response = httpx.post(url, json=payload, headers=headers, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise RuntimeError(f"{type(self).__name__} returned an invalid JSON response")
        return data


class OllamaEmbeddingProvider(BaseEmbeddingProvider):
    provider = Provider.OLLAMA

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.model.strip():
            raise ValueError("Set OLLAMA_EMBED_MODEL to use Ollama embeddings")

        payload_input: str | list[str] = texts[0] if len(texts) == 1 else texts
        data = self.post(
            f"{config.ollama_base_url.rstrip('/')}/api/embed",
            {"model": self.model, "input": payload_input},
            timeout=10 if len(texts) == 1 else 15,
        )
        raw_embeddings = data.get("embeddings")
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(texts):
            raise RuntimeError("Ollama returned an unexpected embeddings payload")
        return [_coerce_vector(vector, "Ollama") for vector in raw_embeddings]


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    provider = Provider.OPENAI

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        base_url = config.effective_openai_embed_base_url
        if not base_url or not self.model.strip():
            raise ValueError(
                "Set OPENAI_EMBED_MODEL and OPENAI_EMBED_BASE_URL (or OPENAI_BASE_URL) to use OpenAI-compatible embeddings"
            )

        api_key = config.effective_openai_embed_api_key
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
        payload_input: str | list[str] = texts[0] if len(texts) == 1 else texts
        data = self.post(
            f"{base_url}/embeddings",
            {"model": self.model, "input": payload_input},
            headers=headers,
        )
        items = data.get("data")
        if not isinstance(items, list) or len(items) != len(texts):
            raise RuntimeError("OpenAI-compatible provider returned an unexpected embeddings payload")
        if not all(isinstance(item, dict) for item in items):
            raise RuntimeError("OpenAI-compatible provider returned a non-object embedding entry")

        if any("index" in item for item in items):
            indexed_vectors: list[list[float] | None] = [None] * len(texts)
            for item in items:
                idx = item.get("index")
                if type(idx) is not int or idx < 0 or idx >= len(texts) or indexed_vectors[idx] is not None:
                    raise RuntimeError("OpenAI-compatible provider returned invalid or duplicate embedding indices")
                indexed_vectors[idx] = _coerce_vector(item.get("embedding"), "OpenAI-compatible provider")
            return [vector for vector in indexed_vectors if vector is not None]

        return [_coerce_vector(item.get("embedding"), "OpenAI-compatible provider") for item in items]


class GeminiEmbeddingProvider(BaseEmbeddingProvider):
    provider = Provider.GEMINI

    def _credentials(self) -> tuple[str, str]:
        api_key = config.gemini_api_key or os.getenv("GOOGLE_API_KEY") or ""
        if not api_key:
            raise ValueError("Set GEMINI_API_KEY or GOOGLE_API_KEY to use Gemini embeddings")
        model = self.model.strip().removeprefix("models/")
        if not model:
            raise ValueError("Set GEMINI_EMBED_MODEL to use Gemini embeddings")
        return api_key, model

    def embed(self, text: str) -> list[float]:
        api_key, model = self._credentials()
        encoded_model = quote(model, safe="")
        data = self.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{encoded_model}:embedContent",
            {"content": {"parts": [{"text": text}]}},
            headers={"x-goog-api-key": api_key},
        )
        embedding = data.get("embedding")
        values = embedding.get("values") if isinstance(embedding, dict) else None
        return _coerce_vector(values, "Gemini")

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if len(texts) == 1:
            return [self.embed(texts[0])]
        api_key, model = self._credentials()
        encoded_model = quote(model, safe="")
        requests = [{"model": f"models/{model}", "content": {"parts": [{"text": text}]}} for text in texts]
        data = self.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{encoded_model}:batchEmbedContents",
            {"requests": requests},
            headers={"x-goog-api-key": api_key},
        )
        items = data.get("embeddings")
        if not isinstance(items, list) or len(items) != len(texts):
            raise RuntimeError("Gemini returned an unexpected batch embeddings payload")
        return [_coerce_vector(item.get("values") if isinstance(item, dict) else None, "Gemini") for item in items]


_EMBEDDERS: dict[str, type[BaseEmbeddingProvider]] = {
    Provider.OLLAMA.value: OllamaEmbeddingProvider,
    Provider.GEMINI.value: GeminiEmbeddingProvider,
    Provider.OPENAI.value: OpenAIEmbeddingProvider,
}


def get_embedder(model_name: str | None = None, provider: str | None = None) -> BaseEmbeddingProvider:
    name = (provider or config.embed_provider).strip().lower()
    embedder_class = _EMBEDDERS.get(name)
    if embedder_class is None:
        raise ValueError(f"Unsupported embedding provider: {name}")
    return embedder_class(model_name if model_name is not None else config.embed_model_for(name))
