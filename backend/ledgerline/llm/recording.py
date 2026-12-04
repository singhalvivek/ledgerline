"""Save raw model replies during a run, and replay them later without calling a provider.

Replies are stored as JSON Lines, keyed by a hash of the exact prompt they answered. A replay therefore
shows what a change to parsing, checks or routing does to real replies. If the prompt itself changed, no
recorded reply is valid any more: the replay stops with ReplayMiss and a live run is needed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .base import LLMClient, LLMResponse


class ReplayMiss(Exception):
    """The recording has no reply to this prompt. Stops the run; never becomes a processing_error."""


class RecordedError(Exception):
    """A provider error that happened in the recorded run."""


def _prompt_key(system: str, prompt: str) -> str:
    return hashlib.sha256(json.dumps([system, prompt]).encode("utf-8")).hexdigest()


class RecordingClient:
    """Wraps a real client and writes each reply, or final error, to `path` as it arrives."""

    def __init__(self, inner: LLMClient, path: str | Path):
        self.inner = inner
        self.path = Path(path)
        self.document_id: str | None = None  # set by the caller before each document
        self.path.write_text("", encoding="utf-8")

    def complete(self, system: str, prompt: str, **kwargs) -> LLMResponse:
        record = {"document_id": self.document_id, "prompt_sha256": _prompt_key(system, prompt)}
        try:
            response = self.inner.complete(system, prompt, **kwargs)
        except Exception as exc:
            self._write({**record, "error": f"{type(exc).__name__}: {exc}"})
            raise
        self._write({**record, "model": response.model, "input_tokens": response.input_tokens,
                     "output_tokens": response.output_tokens, "latency_ms": response.latency_ms,
                     "text": response.text})
        return response

    def _write(self, record: dict) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


class ReplayClient:
    """Answers from a recording. Makes no requests; tokens and latency are the recorded ones."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.document_id: str | None = None
        with open(self.path, encoding="utf-8") as f:
            records = [json.loads(line) for line in f if line.strip()]
        self._records = {(r["document_id"], r["prompt_sha256"]): r for r in records}

    def complete(self, system: str, prompt: str, **kwargs) -> LLMResponse:
        record = self._records.get((self.document_id, _prompt_key(system, prompt)))
        if record is None:
            raise ReplayMiss(f"{self.path} has no reply for {self.document_id} with this prompt. The prompt, its "
                             "reference data or the document changed since the recording: do a live run.")
        if "error" in record:
            raise RecordedError(record["error"])
        return LLMResponse(text=record["text"], model=record["model"], input_tokens=record["input_tokens"],
                           output_tokens=record["output_tokens"], latency_ms=record["latency_ms"])
