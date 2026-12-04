"""Run two commits over the same documents, back to back, on the live model. THIS SPENDS REQUESTS.

    python eval/compare_live.py --starter 2f756a6 --mine 2867fdd --input ../data/invoices/dev \
        --output ../submission/evidence/<folder> --max-requests 90

Each version runs in its own process from its own commit, so uncommitted work in this folder can't change the
result. For each document both versions run within seconds of each other, and which goes first alternates, so a
slow minute at the provider hits both. Leave out --starter to run only my version.

The limit counts every request sent, retries included, and is checked before sending.

The starter never retries, so a single 503 loses the document. Here its failed requests are retried the way my
version does it, and both results are kept:
    starter_predictions.jsonl            with retries: what the starter's logic does
    starter_as_built_predictions.jsonl   without the documents whose first attempt at a call failed
Other files: mine_predictions.jsonl, mine_predictions.jsonl.replies (for `predict --replay`) and calls.jsonl, which
has every request with its time, status, tokens and reply. Score the predictions with eval/score.py.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import random
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

# The same retry rules as ledgerline/llm/openai_compat.py (a test compares them). Copied because the starter's
# process can only import the starter's code.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_ATTEMPTS = 4


def wait_seconds(attempt: int, retry_after: str | None) -> float:
    try:
        return min(max(float(retry_after), 0.0), 30.0)
    except (TypeError, ValueError):
        return min(2.0 * 2 ** (attempt - 1) + random.uniform(0, 1), 30.0)


class LimitReached(BaseException):
    """Not an Exception: the pipeline turns those into processing_error, and this must stop the run instead."""


class Meter:
    """Stands in for httpx.post: limits, times and records every request."""

    def __init__(self, post, add_retries: bool, sleep=time.sleep):
        self.post, self.add_retries, self.sleep = post, add_retries, sleep
        self.start(0)

    def start(self, budget: int) -> None:
        self.budget, self.requests = budget, []

    def __call__(self, url, **kwargs):
        import httpx

        if not self.add_retries:
            return self._send(url, kwargs)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            retry_after = None
            try:
                response = self._send(url, kwargs)
                if response.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
                    return response
                retry_after = response.headers.get("Retry-After")
            except httpx.ConnectError:
                if attempt == MAX_ATTEMPTS:
                    raise
            self.sleep(wait_seconds(attempt, retry_after))
        raise AssertionError("unreachable")

    def _send(self, url, kwargs):
        if self.budget <= 0:
            raise LimitReached
        self.budget -= 1
        prompt = hashlib.sha256(json.dumps(kwargs["json"]["messages"]).encode("utf-8")).hexdigest()
        record = {"prompt_sha256": prompt, "attempt": 1 + sum(r["prompt_sha256"] == prompt for r in self.requests),
                  "sent_at": datetime.now(UTC).isoformat(timespec="milliseconds"), "status": None}
        self.requests.append(record)
        started = time.monotonic()
        try:
            response = self.post(url, **kwargs)
        except Exception as exc:
            record.update(ms=int((time.monotonic() - started) * 1000), error=type(exc).__name__)
            raise
        record.update(ms=int((time.monotonic() - started) * 1000), status=response.status_code)
        if response.status_code == 200:
            body = response.json()
            choice = (body.get("choices") or [{}])[0]
            record.update(usage=body.get("usage"), text=(choice.get("message") or {}).get("content"))
        return response


# --- one version, in its own process --------------------------------------------------------------------------

def worker() -> None:
    """Reads a config line, then one job per line, and answers each with one line."""
    channel, sys.stdout = sys.stdout, sys.stderr  # nothing but answers may reach the pipe
    config = json.loads(sys.stdin.readline())

    import httpx

    import ledgerline
    from ledgerline import db, extraction, pipeline
    from ledgerline.cli import to_contract
    from ledgerline.reference import load_reference

    code = Path(ledgerline.__file__).resolve().parents[2]
    if code != Path(config["code"]).resolve():
        raise SystemExit(f"loaded ledgerline from {code}, not {config['code']}")
    meter = httpx.post = Meter(httpx.post, config["add_retries"])
    conn, ref = db.connect(config["db"]), load_reference()
    client = None
    if config["replies"]:
        from ledgerline.llm.recording import RecordingClient

        client = RecordingClient(extraction.get_client(), config["replies"])
    print(json.dumps({"ready": True}), file=channel, flush=True)

    for line in sys.stdin:
        job = json.loads(line)
        path = Path(job["path"])
        meter.start(job["budget"])
        answer = {"prediction": None, "error": None, "limit_reached": False}
        started = time.monotonic()
        try:
            if client:
                client.document_id = path.stem
                invoice = pipeline.process_bytes(conn, ref, path.read_bytes(), path.stem, filename=path.name,
                                                 client=client)
            else:  # as the starter's batch command calls it
                invoice = pipeline.process_document(conn, ref, path.read_text(encoding="utf-8"), path.stem,
                                                    filename=path.name)
            answer["prediction"] = to_contract(invoice)
        except LimitReached:
            answer["limit_reached"] = True
        except Exception as exc:  # noqa: BLE001  the starter's batch command skips on any error
            answer["error"] = f"{type(exc).__name__}: {exc}".splitlines()[0]
        answer.update(requests=meter.requests, wall_ms=int((time.monotonic() - started) * 1000))
        print(json.dumps(answer), file=channel, flush=True)


class Version:
    def __init__(self, name: str, commit: str, folder: Path, replies: Path | None):
        self.name = name
        code = folder / name
        code.mkdir()
        archive = subprocess.run(["git", "-C", str(REPO), "archive", commit, "backend/ledgerline", "data", "docs"],
                                 check=True, capture_output=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(code, filter="data")
        env = {k: v for k, v in os.environ.items() if not k.startswith("LEDGERLINE_")}
        env.update(PYTHONPATH=str(code / "backend"), PYTHONUTF8="1")
        self.process = subprocess.Popen([sys.executable, __file__, "--worker"], env=env, cwd=code / "backend",
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self._ask({"code": str(code), "db": str(folder / f"{name}.db"), "add_retries": replies is None,
                   "replies": str(replies) if replies else None})

    def _ask(self, message: dict) -> dict:
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise SystemExit(f"{self.name} stopped unexpectedly (see the error above)")
        return json.loads(line)

    def run(self, path: Path, budget: int) -> dict:
        return self._ask({"path": str(path.resolve()), "budget": budget})

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=30)


# --- the comparison -------------------------------------------------------------------------------------------

def billed_tokens(requests: list[dict]) -> tuple[int, int]:
    """Input and output tokens from the provider's own counts. The starter's client leaves out thinking tokens."""
    usage = [r.get("usage") or {} for r in requests]
    tokens_in = [u.get("prompt_tokens") or 0 for u in usage]
    tokens_out = [max(u.get("completion_tokens") or 0, (u.get("total_tokens") or 0) - i)
                  for u, i in zip(usage, tokens_in)]
    return sum(tokens_in), sum(tokens_out)


def lost_as_built(requests: list[dict]) -> bool:
    return any(r["attempt"] == 1 and r["status"] != 200 for r in requests)


def summary(calls: list[dict]) -> str:
    """Requests and response times per version, from calls.jsonl."""
    from score import p95

    titles = ["", "Requests", "Failed attempts", "Documents with a failed attempt", "Time p50 / p95, waits included",
              "Time p50 / p95, successful requests only", "Thinking tokens"]
    lines = ["| " + " | ".join(titles) + " |", "|---" * len(titles) + "|"]
    for name in dict.fromkeys(c["version"] for c in sorted(calls, key=lambda c: c["version"] == "mine")):
        documents = [c for c in calls if c["version"] == name]
        requests = [r for c in documents for r in c["requests"]]
        failed = [r for r in requests if r["status"] != 200]
        done = [c for c in documents if c["prediction_written"]]
        waited = [c["wall_ms"] / 1000 for c in done]
        working = [sum(r["ms"] for r in c["requests"] if r["status"] == 200) / 1000 for c in done]
        thinking = sum(max(0, (u.get("total_tokens") or 0) - (u.get("prompt_tokens") or 0)
                           - (u.get("completion_tokens") or 0)) for u in (r.get("usage") or {} for r in requests))
        times = [f"{statistics.median(t):.1f} s / {p95(t):.1f} s" if t else "n/a" for t in (waited, working)]
        lines.append(f"| {name} | {len(requests)} | {len(failed)} | "
                     f"{sum(any(r['status'] != 200 for r in c['requests']) for c in documents)} of {len(documents)} | "
                     f"{times[0]} | {times[1]} | {thinking:,} |")
    return "\n".join(lines) + "\n"


def compare(args: argparse.Namespace) -> int:
    documents = sorted(p for p in Path(args.input).iterdir() if p.suffix in {".txt", ".eml", ".json"})
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "calls.jsonl").exists():
        raise SystemExit(f"{out} already holds a run. Use a new folder: results are never overwritten.")
    starter_files = ("starter_predictions", "starter_as_built_predictions") if args.starter else ()
    for name in (*starter_files, "mine_predictions", "calls"):
        (out / f"{name}.jsonl").touch()  # a version that writes nothing still gets a file

    def write(name: str, row: dict) -> None:
        with open(out / f"{name}.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    left, stopped, calls = args.max_requests, None, []
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} starter {args.starter}, mine {args.mine}, "
          f"{os.environ['LLM_MODEL']}, {len(documents)} documents, at most {args.max_requests} requests", flush=True)
    with tempfile.TemporaryDirectory(prefix="ledgerline-compare-", ignore_cleanup_errors=True) as folder:
        versions = [Version("starter", args.starter, Path(folder), None)] if args.starter else []
        versions.append(Version("mine", args.mine, Path(folder), (out / "mine_predictions.jsonl.replies").resolve()))
        try:
            for number, path in enumerate(documents):
                for version in versions if number % 2 == 0 else versions[::-1]:
                    answer = version.run(path, left)
                    requests, prediction = answer["requests"], answer["prediction"]
                    left -= len(requests)
                    call = {"document_id": path.stem, "version": version.name, "prediction_written": bool(prediction),
                            "wall_ms": answer["wall_ms"], "error": answer["error"], "requests": requests}
                    calls.append(call)
                    write("calls", call)
                    if answer["limit_reached"]:
                        stopped = f"the limit of {args.max_requests} requests was reached"
                    elif requests and requests[-1]["status"] == 429:
                        stopped = "the provider kept answering 429 (quota or rate limit)"
                    if stopped:
                        break
                    if prediction:
                        tokens_in, tokens_out = billed_tokens(requests)
                        prediction["usage"].update(input_tokens=tokens_in, output_tokens=tokens_out)
                        write(f"{version.name}_predictions", prediction)
                        if version.name == "starter" and not lost_as_built(requests):
                            write("starter_as_built_predictions", prediction)
                    routed = "LOST: " + str(answer["error"]) if not prediction else (
                        "review " + ",".join(prediction["review_reasons"]) if prediction["needs_review"] else "ready")
                    print(f"{path.stem} {version.name:<7} {len(requests)} requests {answer['wall_ms'] / 1000:5.1f} s  "
                          f"{routed}", flush=True)
                if stopped:
                    break
        finally:
            for version in versions:
                version.close()
    if stopped:
        print(f"STOPPED at {path.stem}: {stopped}. This run is INCOMPLETE: don't score it as it is.")
    print(f"{datetime.now().astimezone().isoformat(timespec='seconds')} {args.max_requests - left} requests used")
    print("\n" + summary(calls))
    return 1 if stopped else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare two commits on the live model. Spends requests.")
    parser.add_argument("--starter", help="commit without retries of its own; leave out to run only --mine")
    parser.add_argument("--mine", required=True, help="commit to compare with it")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True, help="a new folder for the results")
    parser.add_argument("--max-requests", required=True, type=int, help="hard limit, retries included")
    args = parser.parse_args()
    from dotenv import load_dotenv

    load_dotenv(REPO / ".env")  # the exported copies have no .env; they inherit these settings
    if os.getenv("LLM_PROVIDER") != "openai_compat":
        raise SystemExit("needs LLM_PROVIDER=openai_compat: requests are counted in that client")
    sys.exit(compare(args))


if __name__ == "__main__":
    worker() if sys.argv[1:] == ["--worker"] else main()
