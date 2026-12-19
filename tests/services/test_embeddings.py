import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage

from src.config import config
from src.graph.nodes import entry
from src.models.character import Character
from src.models.state import RoleplayState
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

    assert config.embed_model_key == "openai:http://gateway:8080/v1:text-embedding-3-small"
    assert embeddings.get_embedder().storage_key == config.embed_model_key


@pytest.mark.parametrize(
    "embed_url,expected_auth",
    [
        ("http://local-embed:8001/v1", None),
        ("https://api.openai.com:443/v1/embeddings", "Bearer chat-secret"),
    ],
)
def test_openai_embed_key_fallback_only_matches_same_origin(monkeypatch, embed_http, embed_url, expected_auth):
    monkeypatch.setattr(config, "embed_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "https://api.openai.com/v1")
    monkeypatch.setattr(config, "openai_api_key", "chat-secret")
    monkeypatch.setattr(config, "openai_embed_base_url", embed_url)
    monkeypatch.setattr(config, "openai_embed_api_key", "")
    monkeypatch.setattr(config, "openai_embed_model", "bge-m3")

    def check_single(request, _body):
        assert request.headers.get("authorization") == expected_auth

    with embed_http(check_single, {"data": [{"index": 0, "embedding": [0.5, 0.5]}]}):
        assert archive.get_embedding("Hello") == [0.5, 0.5]


@pytest.mark.parametrize(
    "bad_data",
    [
        [{"index": 0, "embedding": [1.0]}, {"index": 0, "embedding": [2.0]}],
        [{"index": 0, "embedding": [1.0]}, {"index": 2, "embedding": [2.0]}],
        [{"index": 0, "embedding": [1.0]}, {"embedding": [2.0]}],
        [{"index": True, "embedding": [1.0]}, {"index": 0, "embedding": [2.0]}],
    ],
)
def test_openai_embeddings_reject_duplicate_missing_or_invalid_indices(monkeypatch, embed_http, bad_data):
    monkeypatch.setattr(config, "embed_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "http://gateway:8080/v1")
    monkeypatch.setattr(config, "openai_embed_base_url", "")
    monkeypatch.setattr(config, "openai_embed_model", "text-embedding-3-small")

    with (
        embed_http(lambda *_args: None, {"data": bad_data}),
        pytest.raises(RuntimeError, match="invalid or duplicate embedding indices"),
    ):
        archive.get_embeddings(["A", "B"])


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


def test_archive_isolates_same_model_name_across_different_openai_endpoints(monkeypatch):
    db = Database(":memory:")
    try:
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(db, aria, thread_id="aria-endpoints")
        monkeypatch.setattr(config, "embed_provider", "openai")
        monkeypatch.setattr(config, "openai_embed_model", "bge-m3")
        monkeypatch.setattr(archive, "get_embedding", lambda _text: [1.0, 0.0, 0.0])

        monkeypatch.setattr(config, "openai_embed_base_url", "http://embed-a:8001/v1")
        archive.index_batch(
            db,
            [HumanMessage(content="From A"), AIMessage(content="Stored via server A.")],
            character_name="Aria",
            thread_id="aria-endpoints",
            character_slug="aria",
        )

        monkeypatch.setattr(config, "openai_embed_base_url", "http://embed-b:8002/v1")
        archive.index_batch(
            db,
            [HumanMessage(content="From B"), AIMessage(content="Stored via server B.")],
            character_name="Aria",
            thread_id="aria-endpoints",
            character_slug="aria",
        )

        hits_b = archive.search_archive(db, "query", character_name="Aria", thread_id="aria-endpoints", score_threshold=0.7)
        assert [hit["ai_response"] for hit in hits_b] == ["Stored via server B."]

        monkeypatch.setattr(config, "openai_embed_base_url", "http://embed-a:8001/v1")
        hits_a = archive.search_archive(db, "query", character_name="Aria", thread_id="aria-endpoints", score_threshold=0.7)
        assert [hit["ai_response"] for hit in hits_a] == ["Stored via server A."]
    finally:
        db.close()


def test_entry_skips_all_embedding_calls_when_archive_is_empty(monkeypatch):
    db = Database(":memory:")
    try:
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(db, aria, thread_id="aria-empty")
        monkeypatch.setattr(entry, "_db", db)
        monkeypatch.setattr(entry, "_recall_cache", None)

        single_calls: list[str] = []
        batch_calls: list[list[str]] = []
        monkeypatch.setattr(entry, "get_embedding", lambda text: single_calls.append(text) or [1.0, 0.0])
        monkeypatch.setattr(entry, "get_embeddings", lambda texts: batch_calls.append(texts) or [[1.0, 0.0]])
        monkeypatch.setattr(archive, "get_embedding", lambda text: single_calls.append(text) or [1.0, 0.0])

        result = entry.entry_node(
            {
                "messages": [HumanMessage(content="Xin chào, hôm nay trời đẹp quá")],
                "character_name": "Aria",
                "character_slug": "aria",
                "generated_slug": False,
                "character_prompt": "Prompt",
                "character_greeting": "Hi",
                "thread_id": "aria-empty",
                "conversation_summary": "",
                "long_term_facts": [],
                "retrieved_context": "",
                "turn_count": 0,
            }
        )

        assert result["retrieved_context"] == ""
        assert single_calls == []
        assert batch_calls == []
    finally:
        db.close()


def test_entry_reuses_query_embedding_between_classifier_and_archive_search(monkeypatch):
    db = Database(":memory:")
    try:
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(db, aria, thread_id="aria-rag")
        monkeypatch.setattr(config, "embed_provider", "openai")
        monkeypatch.setattr(config, "openai_embed_model", "text-embedding-3-large")
        monkeypatch.setattr(entry, "_db", db)
        monkeypatch.setattr(entry, "_recall_cache", None)
        monkeypatch.setattr(entry, "log_ai_call", lambda *_args, **_kwargs: None)

        monkeypatch.setattr(archive, "get_embedding", lambda _text: [1.0, 0.0, 0.0])
        archive.index_batch(
            db,
            [HumanMessage(content="My sword is Moonblade"), AIMessage(content="A fine silver blade.")],
            character_name="Aria",
            thread_id="aria-rag",
            character_slug="aria",
        )

        embed_calls: list[str] = []
        batch_calls: list[int] = []

        def fake_single(text: str) -> list[float]:
            embed_calls.append(text)
            return [1.0, 0.0, 0.0]

        def fake_batch(texts: list[str]) -> list[list[float]]:
            batch_calls.append(len(texts))
            return [[1.0, 0.0, 0.0] for _ in texts]

        monkeypatch.setattr(entry, "get_embedding", fake_single)
        monkeypatch.setattr(entry, "get_embeddings", fake_batch)
        monkeypatch.setattr(archive, "get_embedding", fake_single)

        state: RoleplayState = {
            "messages": [HumanMessage(content="Thanh kiếm ánh trăng của tôi đâu rồi?")],
            "character_name": "Aria",
            "character_slug": "aria",
            "generated_slug": False,
            "character_prompt": "Prompt",
            "character_greeting": "Hi",
            "thread_id": "aria-rag",
            "conversation_summary": "",
            "long_term_facts": [],
            "retrieved_context": "",
            "turn_count": 1,
        }

        first = entry.entry_node(state)
        assert "A fine silver blade." in first["retrieved_context"]
        assert batch_calls == [len(entry._recall_examples)]
        # Embedded once for the query, NOT twice across classifier + archive search
        assert embed_calls == ["Thanh kiếm ánh trăng của tôi đâu rồi?"]

        # Second turn reuses cached recall embeddings and embeds the new query only once
        embed_calls.clear()
        second = entry.entry_node(state)
        assert "A fine silver blade." in second["retrieved_context"]
        assert batch_calls == [len(entry._recall_examples)]
        assert embed_calls == ["Thanh kiếm ánh trăng của tôi đâu rồi?"]
    finally:
        db.close()


def test_entry_keyword_rag_checks_archive_once_and_skips_incompatible_dimensions(monkeypatch):
    db = Database(":memory:")
    try:
        aria = Character("Aria", "Ranger", "Forest", "Hi", slug="aria")
        create_thread_document(db, aria, thread_id="aria-kw")
        monkeypatch.setattr(config, "embed_provider", "ollama")
        monkeypatch.setattr(config, "ollama_embed_model", "model-3d")
        monkeypatch.setattr(entry, "_db", db)
        monkeypatch.setattr(entry, "_recall_cache", None)
        monkeypatch.setattr(entry, "log_ai_call", lambda *_args, **_kwargs: None)

        monkeypatch.setattr(archive, "get_embedding", lambda _text: [1.0, 0.0, 0.0])
        archive.index_batch(
            db,
            [HumanMessage(content="My sword is Moonblade"), AIMessage(content="An elven blade.")],
            character_name="Aria",
            thread_id="aria-kw",
            character_slug="aria",
        )

        check_calls = 0
        original_has = archive.has_archive_entries

        def counted_has(*args, **kwargs):
            nonlocal check_calls
            check_calls += 1
            return original_has(*args, **kwargs)

        monkeypatch.setattr(entry, "has_archive_entries", counted_has)
        monkeypatch.setattr(archive, "has_archive_entries", counted_has)

        state: RoleplayState = {
            "messages": [HumanMessage(content="Do you remember Moonblade?")],
            "character_name": "Aria",
            "character_slug": "aria",
            "generated_slug": False,
            "character_prompt": "Prompt",
            "character_greeting": "Hi",
            "thread_id": "aria-kw",
            "conversation_summary": "",
            "long_term_facts": [],
            "retrieved_context": "",
            "turn_count": 1,
        }
        result = entry.entry_node(state)
        assert "An elven blade." in result["retrieved_context"]
        assert check_calls == 1

        # If cached recall embeddings indicate 4D vectors while archive only stores 3D, skip embedding
        monkeypatch.setattr(entry, "_recall_cache", ("model-3d", [[1.0, 0.0, 0.0, 0.0]]))
        monkeypatch.setattr(archive, "get_embedding", lambda _text: (_ for _ in ()).throw(AssertionError("unexpected embed")))
        incompatible = entry.entry_node(state)
        assert incompatible["retrieved_context"] == ""
    finally:
        db.close()
