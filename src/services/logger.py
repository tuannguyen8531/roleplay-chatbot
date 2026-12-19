"""Daily provider request, response, and error logs."""

import json
import logging
import os
import traceback
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from threading import Lock
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from src.config import SECRET_FIELDS, config
from src.paths import LOG_DIR, LOG_LOCK_PATH
from src.utils.locks import file_lock

_FILES = ("request.log", "response.log", "error.log")
_SECRET_KEYS = SECRET_FIELDS | {"authorization", "x-goog-api-key", "api_key", "key", "password", "token", "secret"}
_lock = Lock()
_active_directory: Path | None = None
_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LogCall:
    call_type: str
    call_id: str = field(default_factory=lambda: uuid4().hex)
    character_slug: str = ""
    thread_id: str = ""


def _prune_logs(active_directory: Path) -> None:
    days = []
    for directory in LOG_DIR.iterdir():
        if directory == active_directory or directory.is_symlink() or not directory.is_dir():
            continue
        try:
            log_date = date.fromisoformat(directory.name)
        except ValueError:
            continue
        if log_date.isoformat() == directory.name:
            days.append(directory)

    for directory in sorted(days, reverse=True)[config.log_retention_days - 1 :]:
        for filename in _FILES:
            try:
                (directory / filename).unlink(missing_ok=True)
            except OSError:
                continue
        try:
            directory.rmdir()
        except OSError:
            continue


def _redact(value: Any, api_keys: tuple[str, ...]) -> Any:
    if isinstance(value, Mapping):
        return {
            key: "***REDACTED***" if str(key).lower() in _SECRET_KEYS else _redact(item, api_keys) for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item, api_keys) for item in value]
    if isinstance(value, str):
        for key in api_keys:
            value = value.replace(key, "***REDACTED***")
    return value


def safe_url(url: str) -> str:
    """Remove URL credentials, query parameters, and fragments from logs."""
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.rsplit("@", 1)[-1], parts.path, "", ""))


def _write(filename: str, entry: dict[str, Any]) -> None:
    global _active_directory
    now = datetime.now()
    directory = LOG_DIR / now.date().isoformat()
    api_keys = tuple(
        key
        for key in (config.gemini_api_key, config.openai_api_key, config.openai_embed_api_key, os.getenv("GOOGLE_API_KEY"))
        if key
    )
    sanitized = _redact(entry, api_keys)
    for key in ("call_id", "character_slug", "thread_id"):
        if key in entry:
            sanitized[key] = entry[key]
    line = f"{now:%Y-%m-%d %H:%M:%S} {json.dumps(sanitized, ensure_ascii=False)}\n"
    try:
        with _lock, file_lock(LOG_LOCK_PATH):
            if _active_directory != directory or not directory.is_dir():
                directory.mkdir(parents=True, exist_ok=True)
                _prune_logs(directory)
                _active_directory = directory
            with (directory / filename).open("a", encoding="utf-8") as log_file:
                log_file.write(line)
    except OSError:
        _logger.warning("Unable to write %s", directory / filename, exc_info=True)


def log_ai_request(call: LogCall, **details: Any) -> None:
    _write("request.log", {"direction": "request", "type": call.call_type, "call_id": call.call_id, **details})


def log_ai_response(call: LogCall, **details: Any) -> None:
    _write("response.log", {"direction": "response", "type": call.call_type, "call_id": call.call_id, **details})


def log_ai_call(call_type: str, **details: Any) -> None:
    _write("request.log", {"direction": "event", "type": call_type, "call_id": uuid4().hex, **details})


def log_error(context: str, error: Exception, *, url: str = "", **details: Any) -> None:
    message = str(error)
    stack = "".join(traceback.format_exception(error))
    if url:
        sanitized = safe_url(url)
        message = message.replace(url, sanitized)
        stack = stack.replace(url, sanitized)
    _write("error.log", {"context": context, "error": message, "traceback": stack, **details})
