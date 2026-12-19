import json
from datetime import date

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from src.config import config
from src.services import logger
from src.services.llm import base, gemini, get_llm, openai
from src.services.llm.base import LeadingThinkStripper


@pytest.fixture
def provider_http(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")

    def install(check_request, response_body, status=200):
        def handler(request):
            check_request(request, json.loads(request.content))
            return httpx.Response(status, json=response_body)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        monkeypatch.setattr(base.httpx, "post", client.post)
        return client

    return install


def test_ollama_preserves_history_and_context_window(monkeypatch, provider_http):
    monkeypatch.setattr(config, "ollama_base_url", "http://ollama:11434/")
    monkeypatch.setattr(config, "ollama_num_ctx", 4096)

    def check_request(request, body):
        assert str(request.url) == "http://ollama:11434/api/chat"
        assert body == {
            "model": "local-chat",
            "messages": [
                {"role": "system", "content": "Stay in character"},
                {"role": "user", "content": "Hello"},
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "Goodbye"},
            ],
            "stream": False,
            "options": {"num_ctx": 4096},
        }

    messages = [
        SystemMessage(content="Stay in character"),
        HumanMessage(content="Hello"),
        AIMessage(content="Welcome"),
        HumanMessage(content="Goodbye"),
    ]
    with provider_http(check_request, {"message": {"content": "Farewell", "thinking": "private"}}):
        result = get_llm("local-chat", provider="ollama").invoke(messages)
        assert isinstance(result, AIMessage)
        assert result.content == "Farewell"


def test_gemini_uses_native_roles_and_provider_defaults(monkeypatch, provider_http):
    monkeypatch.setattr(config, "gemini_api_key", "test-key")

    def check_request(request, body):
        assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent"
        assert request.headers["x-goog-api-key"] == "test-key"
        assert body == {
            "systemInstruction": {"parts": [{"text": "Stay in character"}]},
            "contents": [
                {"role": "user", "parts": [{"text": "Hello"}]},
                {"role": "model", "parts": [{"text": "Welcome"}]},
                {"role": "user", "parts": [{"text": "Goodbye"}]},
            ],
        }

    messages = [
        SystemMessage(content="Stay in character"),
        HumanMessage(content="Hello"),
        AIMessage(content="Welcome"),
        HumanMessage(content="Goodbye"),
    ]
    response = {"candidates": [{"content": {"parts": [{"text": "private", "thought": True}, {"text": "Farewell"}]}}]}
    with provider_http(check_request, response):
        assert get_llm("models/gemini-3.6-flash", provider="gemini").invoke(messages).content == "Farewell"


@pytest.mark.parametrize("api_key", ["test-key", ""])
def test_openai_compatible_uses_configured_endpoint_and_model(monkeypatch, provider_http, api_key):
    monkeypatch.setattr(config, "llm_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "http://gateway:8080/custom/v1/chat/completions/")
    monkeypatch.setattr(config, "openai_api_key", api_key)
    monkeypatch.setattr(config, "openai_model", "chat-model")
    monkeypatch.setattr(config, "openai_utility_model", "")

    def check_request(request, body):
        assert str(request.url) == "http://gateway:8080/custom/v1/chat/completions"
        assert request.headers.get("authorization") == (f"Bearer {api_key}" if api_key else None)
        assert body == {"model": "chat-model", "messages": [{"role": "user", "content": "Hello"}], "stream": False}

    response = {"choices": [{"message": {"content": "<think>private</think> Welcome"}}]}
    with provider_http(check_request, response):
        assert config.utility_model == "chat-model"
        assert get_llm().invoke([HumanMessage(content="Hello")]).content == "Welcome"


def test_http_failure_is_reported_and_logged_with_the_same_call_id(monkeypatch, provider_http, tmp_path):
    monkeypatch.setattr(config, "ollama_base_url", "http://ollama:11434")
    monkeypatch.setattr(config, "openai_api_key", "credential-to-remove")
    body = {"error": "unavailable", "details": {"Authorization": "Bearer something", "message": "credential-to-remove"}}
    with provider_http(lambda *_: None, body, status=503), pytest.raises(httpx.HTTPStatusError) as error:
        get_llm("local-chat", provider="ollama").invoke([HumanMessage(content="Hello")], call_type="summarize")
    assert error.value.response.status_code == 503

    daily_log = tmp_path / date.today().isoformat()
    request, response, failure = (
        json.loads((daily_log / filename).read_text(encoding="utf-8").split(" ", 2)[2])
        for filename in ("request.log", "response.log", "error.log")
    )
    assert request["call_id"] == response["call_id"] == failure["call_id"]
    assert request["type"] == "summarize"
    assert response["status_code"] == 503
    assert response["response"]["details"] == {"Authorization": "***REDACTED***", "message": "***REDACTED***"}
    assert "HTTPStatusError" in failure["traceback"]


def test_leading_think_stripper_handles_split_tags_and_normal_text():
    stripper = LeadingThinkStripper()
    emitted = [stripper.feed(chunk) for chunk in ("  <th", "ink>secret", " thought</thi", "nk>\n\nHello", " world")]
    emitted.append(stripper.finish())
    assert [part for part in emitted if part] == ["Hello", " world"]

    normal = LeadingThinkStripper()
    normal_out = [normal.feed("<"), normal.feed("3 you"), normal.finish()]
    assert [part for part in normal_out if part] == ["<3 you"]

    unclosed = LeadingThinkStripper()
    unclosed_out = [unclosed.feed("<think>never closed"), unclosed.finish()]
    assert [part for part in unclosed_out if part] == []


def test_openai_compatible_stream_skips_reasoning_fields_and_split_think_tags(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "llm_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "http://gateway:8080/v1")
    monkeypatch.setattr(config, "openai_api_key", "stream-secret")
    monkeypatch.setattr(config, "openai_model", "reasoning-model")

    sse_body = "\n".join(
        [
            ": OPENROUTER PROCESSING",
            'data: {"choices": [{"delta": {"reasoning_content": "private step 1", "content": null}}]}',
            'data: {"choices": [{"delta": {"reasoning": "private step 2", "content": ""}}]}',
            'data: {"choices": [{"delta": {"content": "  <th"}}]}',
            'data: {"choices": [{"delta": {"content": "ink>hidden</th"}}]}',
            'data: {"choices": [{"delta": {"content": "ink>\\n\\nHello"}}]}',
            'data: {"choices": [{"delta": {"content": " there!"}, "finish_reason": "stop"}]}',
            "data: [DONE]",
            "",
        ]
    )

    def handler(request):
        assert str(request.url) == "http://gateway:8080/v1/chat/completions"
        assert request.headers.get("authorization") == "Bearer stream-secret"
        assert json.loads(request.content)["stream"] is True
        return httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})

    deltas: list[str] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(openai.httpx, "stream", client.stream)
        result = get_llm().invoke([HumanMessage(content="Hi")], on_delta=deltas.append)

    assert deltas == ["Hello", " there!"]
    assert result.content == "Hello there!"


def test_openai_compatible_stream_logs_http_error_body(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "llm_provider", "openai")
    monkeypatch.setattr(config, "openai_base_url", "http://gateway:8080/v1")
    monkeypatch.setattr(config, "openai_api_key", "stream-secret")
    monkeypatch.setattr(config, "openai_model", "locked-model")

    def handler(_request):
        return httpx.Response(403, json={"error": {"code": "FORBIDDEN", "message": "Please subscribe"}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(openai.httpx, "stream", client.stream)
        with pytest.raises(httpx.HTTPStatusError) as exc:
            get_llm().invoke([HumanMessage(content="Hi")], on_delta=lambda _delta: None)

    assert exc.value.response.status_code == 403
    daily_log = tmp_path / date.today().isoformat()
    response_entry = json.loads((daily_log / "response.log").read_text(encoding="utf-8").split(" ", 2)[2])
    assert response_entry["status_code"] == 403
    assert response_entry["response"]["error"]["message"] == "Please subscribe"


def test_gemini_stream_skips_thought_parts_and_streams_visible_text(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "gemini_api_key", "gemini-secret")

    sse_body = "\n".join(
        [
            'data: {"candidates": [{"content": {"parts": [{"text": "internal", "thought": true}]}}]}',
            'data: {"candidates": [{"content": {"parts": [{"text": "Hello "}]}}]}',
            'data: {"candidates": [{"content": {"parts": [{"text": "world!"}]}, "finishReason": "STOP"}]}',
            "",
        ]
    )

    def handler(request):
        assert (
            str(request.url)
            == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:streamGenerateContent?alt=sse"
        )
        assert request.headers["x-goog-api-key"] == "gemini-secret"
        return httpx.Response(200, text=sse_body, headers={"content-type": "text/event-stream"})

    deltas: list[str] = []
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(gemini.httpx, "stream", client.stream)
        result = get_llm("models/gemini-3.6-flash", provider="gemini").invoke(
            [HumanMessage(content="Hi")], on_delta=deltas.append
        )

    assert deltas == ["Hello ", "world!"]
    assert result.content == "Hello world!"


def test_gemini_stream_rejects_incomplete_stream(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "gemini_api_key", "gemini-secret")

    sse_body = 'data: {"candidates": [{"content": {"parts": [{"text": "Cut off"}]}}]}\n'
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, text=sse_body))) as client:
        monkeypatch.setattr(gemini.httpx, "stream", client.stream)
        with pytest.raises(RuntimeError, match="Gemini stream ended before the reply was complete"):
            get_llm("gemini-3.6-flash", provider="gemini").invoke([HumanMessage(content="Hi")], on_delta=lambda _d: None)


def test_gemini_stream_distinguishes_blocked_abnormal_and_truncated_finish_reasons(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "gemini_api_key", "gemini-secret")

    safety_sse = 'data: {"candidates": [{"content": {"parts": [{"text": "Partial"}]}, "finishReason": "SAFETY"}]}\n'
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, text=safety_sse))) as client:
        monkeypatch.setattr(gemini.httpx, "stream", client.stream)
        with pytest.raises(RuntimeError, match="Gemini blocked the response: SAFETY"):
            get_llm("gemini-3.6-flash", provider="gemini").invoke([HumanMessage(content="Hi")], on_delta=lambda _d: None)

    other_sse = 'data: {"candidates": [{"content": {"parts": [{"text": "Partial"}]}, "finishReason": "OTHER"}]}\n'
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, text=other_sse))) as client:
        monkeypatch.setattr(gemini.httpx, "stream", client.stream)
        with pytest.raises(RuntimeError, match="Gemini ended abnormally: OTHER"):
            get_llm("gemini-3.6-flash", provider="gemini").invoke([HumanMessage(content="Hi")], on_delta=lambda _d: None)

    truncated_sse = 'data: {"candidates": [{"content": {"parts": [{"text": "Long answer"}]}, "finishReason": "MAX_TOKENS"}]}\n'
    with httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, text=truncated_sse))) as client:
        monkeypatch.setattr(gemini.httpx, "stream", client.stream)
        with caplog.at_level("WARNING"):
            reply = get_llm("gemini-3.6-flash", provider="gemini").invoke([HumanMessage(content="Hi")], on_delta=lambda _d: None)
    assert reply.content == "Long answer"
    assert "MAX_TOKENS" in caplog.text
