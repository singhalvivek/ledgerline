"""The live comparison must never send more requests than allowed, and must keep both versions' results apart.

The end-to-end test uses a stand-in provider on localhost. No real provider is ever called.
"""
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "eval"))

import compare_live
import score

from ledgerline.llm import openai_compat
from ledgerline.llm.fake import CANNED_EXTRACTION

STARTER, MINE = "2f756a6", "2867fdd"
PAYLOAD = {"messages": [{"role": "user", "content": "x"}]}


def reply(status=200, text="{}", usage=None):
    usage = usage or {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}
    return httpx.Response(status, json={"choices": [{"message": {"content": text}}], "usage": usage})


def meter(answers, add_retries=True, budget=10):
    answers = iter(answers)

    def post(url, **kwargs):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    m = compare_live.Meter(post, add_retries, sleep=lambda s: None)
    m.start(budget)
    return m


def test_the_limit_is_checked_before_sending():
    m = meter([reply(503), reply(503), reply(503)], budget=2)  # a third request would be answered
    with pytest.raises(compare_live.LimitReached):
        m("url", json=PAYLOAD)
    assert len(m.requests) == 2


def test_reaching_the_limit_is_not_mistaken_for_a_failed_document():
    assert not issubclass(compare_live.LimitReached, Exception)


def test_failed_attempts_are_retried_for_the_starter_and_recorded():
    m = meter([reply(503), httpx.ConnectError("down"), reply(200, "hello")])
    assert m("url", json=PAYLOAD).status_code == 200
    assert [(r["attempt"], r["status"]) for r in m.requests] == [(1, 503), (2, None), (3, 200)]
    assert m.requests[-1]["text"] == "hello"
    assert compare_live.lost_as_built(m.requests)


def test_my_version_does_its_own_retries():
    m = meter([reply(503), reply(200)], add_retries=False)
    assert m("url", json=PAYLOAD).status_code == 503
    assert m("url", json=PAYLOAD).status_code == 200
    assert [r["attempt"] for r in m.requests] == [1, 2]


def test_two_good_calls_are_not_a_lost_document():
    m = meter([reply(), reply()])
    m("url", json=PAYLOAD)
    m("url", json={"messages": [{"role": "user", "content": "second call"}]})
    assert [r["attempt"] for r in m.requests] == [1, 1]
    assert not compare_live.lost_as_built(m.requests)


def test_the_starter_gets_the_same_retry_rules_as_mine(monkeypatch):
    monkeypatch.setattr("random.uniform", lambda a, b: 0.5)
    assert compare_live.RETRY_STATUSES == openai_compat.RETRY_STATUSES
    assert compare_live.MAX_ATTEMPTS == openai_compat.MAX_ATTEMPTS
    for attempt in (1, 2, 3):
        for header in (None, "7", "900", "soon"):
            response = httpx.Response(503, headers={"Retry-After": header} if header else {})
            assert compare_live.wait_seconds(attempt, header) == openai_compat._wait_seconds(attempt, response)


def test_thinking_tokens_are_billed_as_output():
    thinking = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 150}
    assert compare_live.billed_tokens([{"usage": thinking}, {"status": 503}, {"usage": None}]) == (100, 50)


@pytest.fixture
def provider():
    """Answers every call with the canned extraction. The second request it gets is a 503."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status = 503 if len(seen) == 2 else 200
            body = reply(status, "```json\n" + json.dumps(CANNED_EXTRACTION) + "\n```").content
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", seen
    server.shutdown()


def has_commits() -> bool:
    return all(subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{commit}^{{commit}}"],
                              capture_output=True, check=False).returncode == 0 for commit in (STARTER, MINE))


def run(provider_url, tmp_path, limit, starter=True):
    documents = tmp_path / "in"
    documents.mkdir()
    for name in ("dev_001.txt", "dev_002.txt"):
        (documents / name).write_bytes((ROOT / "data" / "invoices" / "dev" / name).read_bytes())
    env = {**os.environ, "LLM_PROVIDER": "openai_compat", "LLM_MODEL": "gemini-3.5-flash-lite",
           "OPENAI_BASE_URL": provider_url, "OPENAI_API_KEY": "not-a-key"}
    return subprocess.run(
        [sys.executable, str(ROOT / "backend" / "eval" / "compare_live.py"), "--mine", MINE,
         *(["--starter", STARTER] if starter else []), "--input", str(documents), "--output", str(tmp_path / "out"), "--max-requests", str(limit)],
        env=env, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)


needs_commits = pytest.mark.skipif(not has_commits(), reason="needs the git history (a shallow clone has none)")


@needs_commits
def test_both_versions_run_from_their_own_commit(provider, tmp_path):
    url, seen = provider
    result = run(url, tmp_path, limit=20)
    assert result.returncode == 0, result.stdout + result.stderr
    out = tmp_path / "out"
    ids = {name: list(score.load(out / f"{name}.jsonl")) for name in
           ("starter_predictions", "starter_as_built_predictions", "mine_predictions")}
    # dev_001's second request, the starter's verify call, got the 503.
    assert ids == {"starter_predictions": ["dev_001", "dev_002"], "starter_as_built_predictions": ["dev_002"],
                   "mine_predictions": ["dev_001", "dev_002"]}
    calls = [json.loads(line) for line in (out / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(c["document_id"], c["version"], len(c["requests"])) for c in calls] == [
        ("dev_001", "starter", 3), ("dev_001", "mine", 1), ("dev_002", "mine", 1), ("dev_002", "starter", 2)]
    assert len(seen) == 7 and "7 requests used" in result.stdout
    prompts = [request["messages"][1]["content"] for request in seen]
    assert ["VENDOR MASTER" in p for p in prompts] == [True, True, True, False, False, True, True]
    assert len((out / "mine_predictions.jsonl.replies").read_text(encoding="utf-8").splitlines()) == 2


@needs_commits
def test_the_run_stops_at_the_limit(provider, tmp_path):
    url, seen = provider
    result = run(url, tmp_path, limit=4)
    assert result.returncode == 1
    assert len(seen) == 4
    assert "INCOMPLETE" in result.stdout


@needs_commits
def test_my_version_can_run_alone(provider, tmp_path):
    url, seen = provider
    result = run(url, tmp_path, limit=20, starter=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(seen) == 3  # dev_002's first attempt got the 503
    assert list(score.load(tmp_path / "out" / "mine_predictions.jsonl")) == ["dev_001", "dev_002"]
    assert not list((tmp_path / "out").glob("starter*"))
