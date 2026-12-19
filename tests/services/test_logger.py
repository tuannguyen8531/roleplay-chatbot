from datetime import date

from src.config import config
from src.services import logger


def test_daily_retention_removes_only_owned_logs(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "log_retention_days", 1)
    old_day = tmp_path / "2001-01-01"
    old_day.mkdir()
    old_log = old_day / "request.log"
    old_log.write_text("old", encoding="utf-8")
    unrelated = old_day / "notes.txt"
    unrelated.write_text("keep", encoding="utf-8")
    legacy_log = tmp_path / "request.log"
    legacy_log.write_text("legacy", encoding="utf-8")

    logger.log_ai_call("rag_search", thread_id="test")

    assert (tmp_path / date.today().isoformat() / "request.log").is_file()
    assert not old_log.exists()
    assert unrelated.is_file()
    assert legacy_log.is_file()


def test_logger_redacts_openai_embed_api_key(monkeypatch, tmp_path):
    monkeypatch.setattr(logger, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logger, "LOG_LOCK_PATH", tmp_path / "locks" / "logs.lock")
    monkeypatch.setattr(config, "openai_embed_api_key", "embed-secret-token")

    logger.log_ai_call("embed_test", note="Bearer embed-secret-token", openai_embed_api_key="embed-secret-token")

    contents = (tmp_path / date.today().isoformat() / "request.log").read_text(encoding="utf-8")
    assert "embed-secret-token" not in contents
    assert "***REDACTED***" in contents
