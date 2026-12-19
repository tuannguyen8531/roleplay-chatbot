import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src.config import config
from src.models.character import Character
from src.services import archive, embeddings
from src.services.database import Database
from src.services.threads import create_thread_document


@pytest.fixture
def embed_http(monkeypatch):
    def install(check_request, response_body, status=200):
        def handler(request):
            check_request(request, json.loads(request.content))
            return httpx.Response(status, json=response_body)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        monkeypatch.setattr(embeddings.httpx, "post", client.post)
        return client

    return install


def test_ollama_embeddings_single_and_batch(monkeypatch, embed_http):
    monkeypatch.setattr(config, "embed_provider", "ollama")
    monkeypatch.setattr(config, "ollama_base_url", "http://ollama:11434/")
    monkeypatch.setattr(config, "ollama_embed_model", "nomic-embed-text")

    def check_single(request, body):
        assert str(request.url) == "http://ollama:11434/api/embed"
        assert body == {"model": "nomic-embed-text", "input": "Hello"}

    with embed_http(check_single, {"embeddings": [[1, 2.5, 0]]}):
        assert archive.get_embedding("Hello") == [1.0, 2.5, 0.0]

    def check_batch(request, body):
        assert str(request.url) == "http://ollama:11434/api/embed"
        assert body == {"model": "nomic-embed-text", "input": ["A", "B"]}

    with embed_http(check_batch, {"embeddings": [[1.0, 0.0], [0.0, 1.0]]}):
        assert archive.get_embeddings(["A", "B"]) == [[1.0, 0.0], [0.0, 1.0]]

    assert config.embed_model_key == "nomic-embed-text"
    assert embeddings.get_embedder().storage_key == "nomic-embed-text"


@pytest.mark.parametrize(
    "embed_api_key,chat_api_key,expected_auth",
    [
        ("embed-secret", "chat-secret", "Bearer embed-secret"),
        ("", "chat-secret", "Bearer chat-secret"),
        ("", "", None),
    ],
)
def test_openai_compatible_embeddings_fallback_and_ordering(monkeypatch, embed_http, embed_api_key, chat_api_key, expected_auth):
    monkeypatch.setattr(config, "embed_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "http://gateway:8080/v1/chat/completions/")
    monkeypatch.setattr(config, "openai_embed_base_url", "")
    monkeypatch.setattr(config, "openai_api_key", chat_api_key)
    monkeypatch.setattr(config, "openai_embed_api_key", embed_api_key)
    monkeypatch.setattr(config, "openai_embed_model", "text-embedding-3-small")

    def check_batch(request, body):
        assert str(request.url) == "http://gateway:8080/v1/embeddings"
        assert request.headers.get("authorization") == expected_auth
        assert body == {"model": "text-embedding-3-small", "input": ["First", "Second"]}

    # Deliberately return out-of-order indices to confirm sorting by index
    response = {
        "data": [
            {"index": 1, "embedding": [0.0, 1.0]},
            {"index": 0, "embedding": [1.0, 0.0]},
        ]
    }
    with embed_http(check_batch, response):
        assert archive.get_embeddings(["First", "Second"]) == [[1.0, 0.0], [0.0, 1.0]]

    assert config.embed_model_key == "openai:text-embedding-3-small"


def test_openai_compatible_dedicated_embed_url_normalizes_suffix(monkeypatch, embed_http):
    monkeypatch.setattr(config, "embed_provider", "openai")
    monkeypatch.setattr(config, "openai_embed_base_url", "https://embed.example/custom/v1/embeddings/")
    monkeypatch.setattr(config, "openai_embed_api_key", "embed-key")
    monkeypatch.setattr(config, "openai_embed_model", "bge-m3")

    def check_single(request, body):
        assert str(request.url) == "https://embed.example/custom/v1/embeddings"
        assert request.headers.get("authorization") == "Bearer embed-key"
        assert body == {"model": "bge-m3", "input": "Hello"}

    with embed_http(check_single, {"data": [{"index": 0, "embedding": [0.5, 0.5]}]}):
        assert archive.get_embedding("Hello") == [0.5, 0.5]


def test_openai_embeddings_require_model_and_base_url(monkeypatch):
    monkeypatch.setattr(config, "embed_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "https://api.openai.com/v1")
    monkeypatch.setattr(config, "openai_embed_base_url", "")
    monkeypatch.setattr(config, "openai_embed_model", "")

    with pytest.raises(ValueError, match="OPENAI_EMBED_MODEL"):
        archive.get_embedding("Hello")


def test_gemini_embeddings_single_and_batch(monkeypatch, embed_http):
    monkeypatch.setattr(config, "embed_provider", "gemini")
    monkeypatch.setattr(config, "gemini_api_key", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "google-key")
    monkeypatch.setattr(config, "gemini_embed_model", "models/gemini-embedding-001")

    def check_single(request, body):
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent"
        assert request.headers["x-goog-api-key"] == "google-key"
        assert body == {"content": {"parts": [{"text": "Hello"}]}}

    with embed_http(check_single, {"embedding": {"values": [0.25, 0.75]}}):
        assert archive.get_embedding("Hello") == [0.25, 0.75]

    def check_batch(request, body):
        assert (
            str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:batchEmbedContents"
        )
        assert request.headers["x-goog-api-key"] == "google-key"
        assert body == {
            "requests": [
                {"model": "models/gemini-embedding-001", "content": {"parts": [{"text": "A"}]}},
                {"model": "models/gemini-embedding-001", "content": {"parts": [{"text": "B"}]}},
            ]
        }

    with embed_http(check_batch, {"embeddings": [{"values": [1.0, 0.0]}, {"values": [0.0, 1.0]}]}):
        assert archive.get_embeddings(["A", "B"]) == [[1.0, 0.0], [0.0, 1.0]]

    assert config.embed_model_key == "gemini:gemini-embedding-001"


def test_gemini_embeddings_require_api_key(monkeypatch):
    monkeypatch.setattr(config, "embed_provider", "gemini")
    monkeypatch.setattr(config, "gemini_api_key", "")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(config, "gemini_embed_model", "gemini-embedding-001")

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        archive.get_embedding("Hello")


def test_unsupported_embedding_provider_raises():
    with pytest.raises(ValueError, match="Unsupported embedding provider"):
        embeddings.get_embedder(provider="unknown")


def test_archive_isolates_external_embedding_providers_with_same_model_name(monkeypatch):
    db = Database(":memory:")
    try:
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(db, aria, thread_id="aria-ext")

        monkeypatch.setattr(config, "embed_provider", "ollama")
        monkeypatch.setattr(config, "ollama_embed_model", "shared-model")
        monkeypatch.setattr(archive, "get_embedding", lambda _text: [1.0, 0.0, 0.0])
        archive.index_batch(
            db,
            [HumanMessage(content="Ollama fact"), AIMessage(content="Stored via Ollama.")],
            character_name="Aria",
            thread_id="aria-ext",
            character_slug="aria",
        )

        monkeypatch.setattr(config, "embed_provider", "openai")
        monkeypatch.setattr(config, "openai_embed_model", "shared-model")
        monkeypatch.setattr(archive, "get_embedding", lambda _text: [1.0, 0.0, 0.0])
        archive.index_batch(
            db,
            [HumanMessage(content="OpenAI fact"), AIMessage(content="Stored via OpenAI.")],
            character_name="Aria",
            thread_id="aria-ext",
            character_slug="aria",
        )

        openai_hits = archive.search_archive(db, "query", character_name="Aria", thread_id="aria-ext", score_threshold=0.7)
        assert [hit["ai_response"] for hit in openai_hits] == ["Stored via OpenAI."]

        monkeypatch.setattr(config, "embed_provider", "ollama")
        ollama_hits = archive.search_archive(db, "query", character_name="Aria", thread_id="aria-ext", score_threshold=0.7)
        assert [hit["ai_response"] for hit in ollama_hits] == ["Stored via Ollama."]
    finally:
        db.close()
