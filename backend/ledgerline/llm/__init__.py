"""LLM provider clients."""
from __future__ import annotations

from ..config import Settings, get_settings
from .base import LLMClient, LLMResponse

__all__ = ["LLMClient", "LLMResponse", "get_client", "get_fallback_client"]


def _client(settings: Settings, provider: str, model: str) -> LLMClient:
    if provider == "anthropic":
        from .anthropic_client import AnthropicClient

        return AnthropicClient(settings.anthropic_api_key, model)
    if provider == "openai_compat":
        from .openai_compat import OpenAICompatClient

        return OpenAICompatClient(settings.openai_base_url, settings.openai_api_key, model)
    if provider == "fake":
        from .fake import FakeClient

        return FakeClient(model=model)
    raise ValueError(f"Unknown LLM provider {provider!r}")


def get_client() -> LLMClient:
    settings = get_settings()
    if settings.llm_provider == "fake":
        from .fake import FakeClient

        return FakeClient()
    return _client(settings, settings.llm_provider, settings.llm_model)


def get_fallback_client() -> LLMClient | None:
    """The model tried once when the main one fails (pipeline.py), or None if LLM_FALLBACK_MODEL isn't set.

    Its provider is LLM_FALLBACK_PROVIDER, or the main one. It uses that provider's key and base URL from the same
    settings, so two OpenAI-compatible hosts can't be mixed.
    """
    settings = get_settings()
    if not settings.llm_fallback_model:
        return None
    return _client(settings, settings.llm_fallback_provider, settings.llm_fallback_model)
