"""Select the HTTP provider and model for a chat request."""

from src.config import config
from src.services.llm.base import BaseProvider
from src.services.llm.gemini import GeminiProvider
from src.services.llm.ollama import OllamaProvider
from src.services.llm.openai import OpenAIProvider
from src.utils.enums import Provider

_PROVIDERS = {
    Provider.OLLAMA.value: OllamaProvider,
    Provider.GEMINI.value: GeminiProvider,
    Provider.OPENAI.value: OpenAIProvider,
}


def get_llm(model_name: str | None = None, provider: str | None = None) -> BaseProvider:
    name = (provider or config.llm_provider).strip().lower()
    provider_class = _PROVIDERS.get(name)
    if provider_class is None:
        raise ValueError(f"Unsupported LLM provider: {name}")
    return provider_class(model_name or config.model_for(name))
