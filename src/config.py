"""
Configuration for the AI Roleplay Chatbot.
Loads project settings from JSON and deployment configuration from the environment.
"""

import json
import os
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from dotenv import load_dotenv

from src.paths import DATABASE_PATH, PROJECT_ROOT, SETTINGS_PATH
from src.utils.enums import Provider

# Load .env file into os.environ before reading config
# interpolate=True enables ${VAR} variable expansion within .env
load_dotenv(PROJECT_ROOT / ".env", interpolate=True)

SECRET_FIELDS = frozenset({"gemini_api_key", "openai_api_key", "openai_embed_api_key"})
ENV_ONLY_FIELDS = SECRET_FIELDS | {
    "api_host",
    "api_port",
    "ollama_base_url",
    "openai_base_url",
    "openai_embed_base_url",
    "database_path",
}


def _env_value(name: str, default: str | int | float | bool) -> str | int | float | bool:
    raw = os.getenv(name.upper())
    if raw is None:
        return default
    if isinstance(default, bool):
        return raw.lower() == "true"
    return type(default)(raw)


def _url_origin(url: str) -> tuple[str, str, int] | None:
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.hostname:
        return None
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    port = parts.port or (443 if scheme == "https" else 80 if scheme == "http" else 0)
    return scheme, host, port


def _canonical_endpoint(url: str) -> str:
    """Return a credential-free normalized URL for archive key namespacing."""
    cleaned = url.strip().rstrip("/").removesuffix("/embeddings").removesuffix("/chat/completions")
    if not cleaned:
        return ""
    parts = urlsplit(cleaned)
    if not parts.scheme or not parts.hostname:
        return cleaned.lower()
    scheme = parts.scheme.lower()
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    default_port = 443 if scheme == "https" else 80 if scheme == "http" else None
    netloc = host if port in (None, default_port) else f"{host}:{port}"
    path = parts.path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


def normalize_openai_embed_base_url(embed_base_url: str, chat_base_url: str) -> str:
    raw = (embed_base_url or chat_base_url).strip().rstrip("/")
    return raw.removesuffix("/embeddings").removesuffix("/chat/completions")


def resolve_openai_embed_api_key(
    embed_api_key: str,
    chat_api_key: str,
    embed_base_url: str,
    chat_base_url: str,
) -> str:
    """Fall back to chat_api_key only when the embedding endpoint shares the same origin."""
    if embed_api_key:
        return embed_api_key
    if not embed_base_url.strip():
        return chat_api_key
    embed_origin = _url_origin(embed_base_url)
    chat_origin = _url_origin(chat_base_url)
    if embed_origin is not None and embed_origin == chat_origin:
        return chat_api_key
    return ""


def format_embed_storage_key(provider: str, model: str, *, openai_base_url: str = "") -> str:
    """Build the canonical archive key isolating vectors across providers, endpoints, and models."""
    name = provider.strip().lower()
    clean_model = model.strip()
    if not clean_model:
        return ""
    if name == Provider.OLLAMA:
        return clean_model
    if name == Provider.GEMINI:
        return f"gemini:{clean_model.removeprefix('models/')}"
    if name == Provider.OPENAI:
        endpoint = _canonical_endpoint(openai_base_url)
        return f"openai:{endpoint}:{clean_model}" if endpoint else f"openai:{clean_model}"
    return f"{name}:{clean_model}"


@dataclass
class Config:
    """Application configuration."""

    # General LLM settings
    llm_provider: str = Provider.OLLAMA.value
    embed_provider: str = Provider.OLLAMA.value
    log_retention_days: int = 30

    # API settings
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # Ollama settings
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_utility_model: str = ""  # Smaller model for summary/diary (empty = use main model)
    ollama_num_ctx: int = 8192  # Context window size
    ollama_embed_model: str = "nomic-embed-text"  # Embedding model for RAG

    # Gemini settings
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_utility_model: str = ""
    gemini_embed_model: str = "gemini-embedding-001"

    # OpenAI-compatible settings
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = ""
    openai_utility_model: str = ""
    openai_embed_base_url: str = ""
    openai_embed_api_key: str = ""
    openai_embed_model: str = ""

    def model_for(self, provider: str) -> str:
        if provider == Provider.GEMINI:
            return self.gemini_model
        if provider == Provider.OPENAI:
            return self.openai_model
        return self.ollama_model

    @property
    def active_model(self) -> str:
        """Get the configured main model name based on provider."""
        return self.model_for(self.llm_provider.strip().lower())

    @property
    def utility_model(self) -> str:
        """Model used for summarization and diary (falls back to main model)."""
        provider = self.llm_provider.strip().lower()
        if provider == Provider.GEMINI:
            return self.gemini_utility_model or self.gemini_model
        if provider == Provider.OPENAI:
            return self.openai_utility_model or self.openai_model
        return self.ollama_utility_model or self.ollama_model

    def embed_model_for(self, provider: str) -> str:
        if provider == Provider.GEMINI:
            return self.gemini_embed_model
        if provider == Provider.OPENAI:
            return self.openai_embed_model
        return self.ollama_embed_model

    @property
    def active_embed_model(self) -> str:
        """Get the configured embedding model name based on embed_provider."""
        return self.embed_model_for(self.embed_provider.strip().lower())

    @property
    def effective_openai_embed_base_url(self) -> str:
        return normalize_openai_embed_base_url(self.openai_embed_base_url, self.openai_base_url)

    @property
    def effective_openai_embed_api_key(self) -> str:
        return resolve_openai_embed_api_key(
            self.openai_embed_api_key,
            self.openai_api_key,
            self.openai_embed_base_url,
            self.openai_base_url,
        )

    @property
    def embed_model_key(self) -> str:
        """Canonical archive key isolating vectors across embedding providers, endpoints, and models."""
        provider = self.embed_provider.strip().lower()
        return format_embed_storage_key(
            provider,
            self.embed_model_for(provider),
            openai_base_url=self.effective_openai_embed_base_url if provider == Provider.OPENAI else "",
        )

    # Database settings (SQLite unified storage)
    database_path: str = str(DATABASE_PATH)

    # Chat settings
    max_history_messages: int = 20  # Keep last N messages before trimming
    diary_interval: int = 5  # Run diary extraction every N turns
    streaming: bool = True  # Stream responses token-by-token
    rag_score_threshold: float = 0.55  # Minimum cosine similarity for RAG results
    rag_min_message_length: int = 15  # Min chars for archive indexing

    def __post_init__(self) -> None:
        if type(self.log_retention_days) is not int or self.log_retention_days < 1:
            raise ValueError("log_retention_days must be a positive integer")

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables."""
        values = asdict(cls())
        for name, default in values.items():
            values[name] = _env_value(name, default)
        return cls(**values)

    @classmethod
    def load(cls, path: Path = SETTINGS_PATH) -> Config:
        """Use JSON for project settings and the environment for deployment configuration."""
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls.from_env()
        except (OSError, ValueError) as error:
            raise ValueError(f"Unable to read settings file {path}: {error}") from error
        if not isinstance(saved, dict):
            raise ValueError(f"Settings file {path} must contain a JSON object")

        values = asdict(cls())
        for name, value in saved.items():
            if name not in values or name in ENV_ONLY_FIELDS:
                continue
            expected = type(values[name])
            if type(value) is not expected and not (expected is float and type(value) is int):
                raise ValueError(f"Setting {name!r} in {path} must be a {expected.__name__}")
            values[name] = value
        for name in ENV_ONLY_FIELDS:
            values[name] = _env_value(name, values[name])
        return cls(**values)


def ensure_settings_file(settings: Config, path: Path = SETTINGS_PATH) -> None:
    """Seed missing runtime settings without overwriting another process's file."""
    if path.exists():
        return
    values = {name: value for name, value in asdict(settings).items() if name not in ENV_ONLY_FIELDS}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete_on_close=False) as temporary:
        json.dump(values, temporary, ensure_ascii=False, indent=2, sort_keys=True)
        temporary.write("\n")
        temporary.close()
        with suppress(FileExistsError):
            os.link(temporary.name, path)


# Global config instance
config = Config.load()
