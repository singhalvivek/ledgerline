"""Every predict run saves the raw replies; --replay reruns the pipeline on them with no requests."""
import json

import pytest

from ledgerline import cli, extraction
from ledgerline.llm.fake import CANNED_EXTRACTION, FakeClient
from ledgerline.llm.recording import ReplayMiss

GOOD = json.dumps(CANNED_EXTRACTION)


@pytest.fixture
def folder(tmp_path):
    docs = tmp_path / "in"
    docs.mkdir()
    (docs / "a.txt").write_text("document one", encoding="utf-8")
    (docs / "b.txt").write_text("document two", encoding="utf-8")
    return docs


def use(monkeypatch, client):
    monkeypatch.setattr(extraction, "get_client", lambda: client)


def no_provider(monkeypatch):
    def fail():
        raise AssertionError("replay must not create a provider client")
    monkeypatch.setattr(extraction, "get_client", fail)


def predict(folder, output, *extra):
    cli.main(["predict", "--input", str(folder), "--output", str(output), *extra])
    return output.read_text(encoding="utf-8")


def test_run_saves_every_raw_reply_untouched(folder, tmp_path, monkeypatch):
    fenced = f"```json\n{GOOD}\n```"
    use(monkeypatch, FakeClient([fenced, GOOD, "not json"]))
    predict(folder, tmp_path / "out.jsonl")
    lines = (tmp_path / "out.jsonl.replies").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [(r["document_id"], r["text"]) for r in records] == [("a", fenced), ("a", GOOD), ("b", "not json")]


def test_replay_gives_the_same_predictions_without_a_provider(folder, tmp_path, monkeypatch):
    use(monkeypatch, FakeClient([GOOD, GOOD, "not json"]))
    live = predict(folder, tmp_path / "live.jsonl")
    no_provider(monkeypatch)
    replayed = predict(folder, tmp_path / "replayed.jsonl", "--replay", str(tmp_path / "live.jsonl.replies"))
    assert replayed == live  # including tokens and latency, and b's processing_error
    assert not (tmp_path / "replayed.jsonl.replies").exists()


def test_provider_errors_are_recorded_and_replayed(folder, tmp_path, monkeypatch):
    class Down:
        def complete(self, system, prompt, max_tokens=2000):
            raise RuntimeError("503 Service Unavailable")

    use(monkeypatch, Down())
    live = predict(folder, tmp_path / "live.jsonl")
    no_provider(monkeypatch)
    assert predict(folder, tmp_path / "again.jsonl", "--replay", str(tmp_path / "live.jsonl.replies")) == live


def test_replay_stops_when_the_prompt_has_changed(folder, tmp_path, monkeypatch):
    use(monkeypatch, FakeClient())
    predict(folder, tmp_path / "live.jsonl")
    no_provider(monkeypatch)
    monkeypatch.setattr(extraction, "SYSTEM_PROMPT", "A different prompt")
    with pytest.raises(ReplayMiss, match="prompt"):
        predict(folder, tmp_path / "again.jsonl", "--replay", str(tmp_path / "live.jsonl.replies"))
