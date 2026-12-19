import json

import pytest

from src.config import ENV_ONLY_FIELDS, Config, ensure_settings_file


def test_settings_seed_once_and_keep_deployment_config_in_the_environment(tmp_path, monkeypatch):
    path = tmp_path / "runtime" / "settings.json"
    monkeypatch.setenv("OLLAMA_MODEL", "first-model")
    monkeypatch.setenv("OPENAI_API_KEY", "first-key")
    monkeypatch.setenv("OPENAI_EMBED_API_KEY", "first-embed-key")
    monkeypatch.setenv("DATABASE_PATH", "/tmp/env-chatbot.db")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://first.example/v1")
    monkeypatch.setenv("OPENAI_EMBED_BASE_URL", "https://embed-first.example/v1")
    monkeypatch.setenv("API_PORT", "8090")
    settings = Config.load(path)
    ensure_settings_file(settings, path)

    initial = json.loads(path.read_text(encoding="utf-8"))
    assert initial["ollama_model"] == "first-model"
    assert not ENV_ONLY_FIELDS.intersection(initial)

    path.write_text(
        json.dumps(
            initial
            | {
                "ollama_model": "saved-model",
                "embed_provider": "openai",
                "openai_embed_model": "text-embedding-3-small",
                "openai_api_key": "ignored",
                "openai_embed_api_key": "ignored",
                "api_port": "legacy",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OLLAMA_MODEL", "later-model")
    monkeypatch.setenv("OPENAI_API_KEY", "new-key")
    monkeypatch.setenv("OPENAI_EMBED_API_KEY", "new-embed-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://updated.example/v1")
    monkeypatch.setenv("OPENAI_EMBED_BASE_URL", "https://embed-updated.example/v1")
    monkeypatch.setenv("API_PORT", "8091")
    ensure_settings_file(Config(), path)

    loaded = Config.load(path)
    assert loaded.ollama_model == "saved-model"
    assert loaded.embed_provider == "openai"
    assert loaded.openai_embed_model == "text-embedding-3-small"
    assert loaded.openai_api_key == "new-key"
    assert loaded.openai_embed_api_key == "new-embed-key"
    assert loaded.database_path == "/tmp/env-chatbot.db"
    assert loaded.openai_base_url == "https://updated.example/v1"
    assert loaded.openai_embed_base_url == "https://embed-updated.example/v1"
    assert loaded.api_port == 8091


def test_settings_reject_invalid_log_retention(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"log_retention_days": 0}', encoding="utf-8")

    with pytest.raises(ValueError, match="log_retention_days must be a positive integer"):
        Config.load(path)
