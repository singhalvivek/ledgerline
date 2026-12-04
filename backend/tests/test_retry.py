"""The OpenAI-compatible client retries temporary provider errors (Gemini's 503s dropped documents)."""
import httpx
import pytest

from ledgerline.llm import openai_compat
from ledgerline.llm.openai_compat import OpenAICompatClient

OK = {"choices": [{"message": {"content": "{}"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 2}}


@pytest.fixture
def provider(monkeypatch):
    """Queue provider results; records the number of requests and the waits between them."""
    class Provider:
        results: list = []
        requests = 0
        waits: list = []

        def post(self, url, **kwargs):
            self.requests += 1
            result = self.results.pop(0)
            if isinstance(result, Exception):
                raise result
            status, headers = result
            return httpx.Response(status, headers=headers, json=OK, request=httpx.Request("POST", url))

    p = Provider()
    p.results, p.waits = [], []
    monkeypatch.setattr(openai_compat.httpx, "post", p.post)
    monkeypatch.setattr(openai_compat.time, "sleep", p.waits.append)
    return p


def complete():
    return OpenAICompatClient("http://llm.test/v1", "key", "model").complete("system", "prompt")


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_temporary_error_is_retried(provider, status):
    provider.results = [(status, {}), (200, {})]
    assert complete().text == "{}"
    assert provider.requests == 2


def test_connection_error_is_retried(provider):
    provider.results = [httpx.ConnectError("refused"), (200, {})]
    assert complete().text == "{}"


def test_gives_up_after_four_attempts_with_growing_waits(provider):
    provider.results = [(503, {})] * 10
    with pytest.raises(httpx.HTTPStatusError):
        complete()
    assert provider.requests == 4
    assert len(provider.waits) == 3
    assert provider.waits[0] < provider.waits[1] < provider.waits[2]


@pytest.mark.parametrize("status", [400, 401, 404])
def test_permanent_error_is_not_retried(provider, status):
    provider.results = [(status, {})] * 2
    with pytest.raises(httpx.HTTPStatusError):
        complete()
    assert provider.requests == 1


@pytest.mark.parametrize("header, wait", [("7", 7.0), ("3600", 30.0)], ids=["honoured", "capped"])
def test_retry_after_header(provider, header, wait):
    provider.results = [(503, {"Retry-After": header}), (200, {})]
    complete()
    assert provider.waits == [wait]
