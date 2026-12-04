"""Client for any OpenAI-compatible /chat/completions endpoint.

Works with OpenAI, Gemini's OpenAI-compatible endpoint, Groq, OpenRouter, vLLM and local
Ollama (OPENAI_BASE_URL=http://localhost:11434/v1, no key needed).
"""
from __future__ import annotations

import logging
import random
import time

import httpx

from .base import LLMResponse

logger = logging.getLogger(__name__)

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS = 4  # each attempt can count against the provider's request quota
BASE_WAIT_S = 2.0
MAX_WAIT_S = 30.0


def _wait_seconds(attempt: int, response: httpx.Response | None) -> float:
    """The provider's Retry-After if it sends one in seconds, else about 2, 4, 8 s with some jitter."""
    if response is not None:
        try:
            return min(max(float(response.headers["Retry-After"]), 0.0), MAX_WAIT_S)
        except (KeyError, ValueError):
            pass
    return min(BASE_WAIT_S * 2 ** (attempt - 1) + random.uniform(0, 1), MAX_WAIT_S)


class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str | None, model: str, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def _post(self, payload: dict) -> httpx.Response:
        """POST, retrying temporary errors. Read timeouts aren't retried: the request may have been billed."""
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            response = None
            try:
                response = httpx.post(f"{self.base_url}/chat/completions", headers=headers,
                                      timeout=self.timeout, json=payload)
                if response.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
                    response.raise_for_status()
                    return response
                problem = f"HTTP {response.status_code}"
            except httpx.ConnectError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise
                problem = f"connection error: {exc}"
            wait = _wait_seconds(attempt, response)
            logger.warning("[retry] %s on attempt %d of %d, waiting %.1f s", problem, attempt, MAX_ATTEMPTS, wait)
            time.sleep(wait)
        raise AssertionError("unreachable")

    def complete(self, system: str, prompt: str, max_tokens: int = 2000) -> LLMResponse:
        started = time.monotonic()  # latency includes retries: it is what the document waited
        response = self._post({
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        })
        body = response.json()
        usage = body.get("usage") or {}
        input_tokens, output_tokens = usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        # A blocked reply has no text but is still billed, so it must not fail here and lose its tokens.
        choice = (body.get("choices") or [{}])[0]
        return LLMResponse(
            text=(choice.get("message") or {}).get("content") or "",
            model=self.model,
            input_tokens=input_tokens,
            # Some providers leave thinking tokens out of completion_tokens, but bill them as output.
            output_tokens=max(output_tokens, (usage.get("total_tokens") or 0) - input_tokens),
            latency_ms=int((time.monotonic() - started) * 1000),
        )
