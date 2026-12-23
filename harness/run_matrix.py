"""Run tasks x languages x models x repeats, resuming where the last session stopped.

    python -m harness.run_matrix                 # follow harness/plan.json
    python -m harness.run_matrix --max-minutes 20 --limit 4

Groq's free plan stops you after a daily number of requests. When that happens the
unfinished conversation is dropped, everything already finished stays in
results/runs.jsonl, and the next session continues from there.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import sentry_sdk

from agent.loket import Quota, run_conversation
from agent.tracing import RECEIPTS, Probe, append_jsonl, init_sentry, make_client, sentry_accepts
from harness.check import check, misreads, retries
from tasks.build_tasks import load

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "harness" / "plan.json"
NEED = {"multi_turn": 9}  # requests to have left before starting; other categories need 3


def load_env(path: Path = ROOT / ".env") -> None:
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and not k.strip().startswith("#") and v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def run_key(r: dict) -> tuple:
    return (r["prompt_version"], r["task_id"], r["lang"], r["model"], int(r["repeat"]))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def matrix(plan: dict, tasks: list[dict]) -> list[tuple]:
    """Both languages of a pair run back to back, and which goes first alternates."""
    out = []
    for rep in range(1, plan["repeats"] + 1):
        for v in plan["versions"]:
            for i, t in enumerate(tasks):
                langs = ("en", "id") if (i + rep) % 2 else ("id", "en")
                for m in plan["models"]:
                    out += [(v, t["id"], lang, m, rep) for lang in langs]
    return out


def seconds(s: str | None) -> float:
    """'2m59.56s' or '7.66s' or '120ms' -> seconds"""
    if not s:
        return 0.0
    if re.fullmatch(r"[\d.]+", s):
        return float(s)
    unit = {"d": 86400, "h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * unit[u] for n, u in re.findall(r"([\d.]+)(ms|d|h|m|s)", s))


class Pacer:
    """Stay under requests-per-minute and tokens-per-minute using the headers Groq returns."""

    def __init__(self, probe: Probe, rpm: float):
        self.probe, self.gap, self.last = probe, 60.0 / rpm, 0.0

    def __call__(self) -> float:
        wait = self.last + self.gap - time.time()
        h = self.probe.last.get("headers", {})
        left, reset = h.get("x-ratelimit-remaining-tokens"), seconds(h.get("x-ratelimit-reset-tokens"))
        if left is not None:
            used = (self.probe.last.get("usage") or {}).get("total_tokens") or 1500
            if int(left) < used * 1.4 + 300:
                wait = max(wait, reset - (time.time() - self.probe.last["ts"]))
        wait = min(max(wait, 0.0), 65.0)
        self.last = time.time() + wait
        return wait

    def requests_left(self) -> int | None:
        v = self.probe.last.get("headers", {}).get("x-ratelimit-remaining-requests")
        return int(v) if v is not None else None


def worker(model: str, jobs: list[tuple], tasks: dict, a, results: Path, deadline: float, say, counts: dict):
    probe = Probe(results / "raw_usage.jsonl")
    client, pacer = make_client(probe, a.base_url), Pacer(probe, a.rpm)
    for v, tid, lang, m, rep in jobs:
        t = tasks[tid]
        if time.time() > deadline:
            return say(model, "time is up for this session")
        left = pacer.requests_left()
        if left is not None and left < NEED.get(t["category"], 3):
            return say(model, f"{left} requests left today, stopping before {tid}")
        try:
            r = run_conversation(client, probe, model=m, version=v, lang=lang, task_id=tid, repeat=rep,
                                 turns=t["en"] if lang == "en" else t["id_text"], before_call=pacer)
        except Quota as q:
            append_jsonl(results / "aborted.jsonl", {"ts": time.time(), **probe.ctx, "why": "quota"})
            return say(model, f"quota reached during {tid} {lang}, retry after {q.retry_after}s")
        except Exception as e:  # keep the other models going; the run is retried next session
            append_jsonl(results / "aborted.jsonl", {"ts": time.time(), **probe.ctx, "why": type(e).__name__,
                                                     "detail": str(e)[:300]})
            say(model, f"{tid} {lang} failed: {type(e).__name__}")
            counts["errors"] += 1
            if counts["errors"] > 6:
                return say(model, "too many errors, stopping")
            continue
        r |= {"category": t["category"], **check(r["reply"], t["key"]),
              "misreads": misreads(r["tool_log"], t["canonical"]), "retries": retries(r["tool_log"]), "ts": time.time()}
        append_jsonl(results / "runs.jsonl", r)
        counts["done"] += 1
        say(model, f"{v} {tid} {lang} r{rep}: {'ok ' if r['correct'] else 'BAD'} "
                   f"{r['input_tokens']}+{r['output_tokens']} tok, {r['tool_failures']}/{r['tool_calls']} tools failed")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--plan", type=Path, default=PLAN)
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--max-minutes", type=float, default=45)
    p.add_argument("--limit", type=int, help="conversations per model")
    p.add_argument("--rpm", type=float, default=9.5)
    p.add_argument("--base-url")
    p.add_argument("--no-sentry", action="store_true")
    a = p.parse_args(argv)
    load_env()
    if not os.environ.get("GROQ_API_KEY"):
        print("GROQ_API_KEY is not set. Put it in .env, or in the repository's Actions secrets.")
        return 2
    if not a.no_sentry and not init_sentry():
        print("SENTRY_DSN is not set. Put it in .env, or pass --no-sentry.")
        return 2
    if not a.no_sentry and not a.base_url and not sentry_accepts():
        print(f"::error::Sentry did not accept a test span, so nothing was run: {RECEIPTS}")
        return 3
    plan = json.loads(a.plan.read_text())
    tasks = {t["id"]: t for t in load()}
    done = {run_key(r) for r in read_jsonl(a.results / "runs.jsonl")}
    jobs = [j for j in matrix(plan, list(tasks.values())) if j not in done]
    total = len(matrix(plan, list(tasks.values())))
    first = next((v for v in plan["versions"] if any(j[0] == v for j in jobs)), None)
    jobs = [j for j in jobs if j[0] == first]  # one version is finished for every model before the next one starts
    jobs.sort(key=lambda j: j[1] in plan.get("last", []))  # tasks whose wording is under review run last in each version
    print(f"{len(done)}/{total} conversations already done, {len(jobs)} to go in {first}")
    counts = {"done": 0, "errors": 0}
    deadline = time.time() + a.max_minutes * 60
    say = lambda m, s: print(f"[{m.split('/')[-1]}] {s}", flush=True)  # noqa: E731
    threads = [threading.Thread(target=worker, args=(m, [j for j in jobs if j[3] == m][:a.limit], tasks, a, a.results,
                                                     deadline, say, counts)) for m in plan["models"]]
    [t.start() for t in threads]
    [t.join() for t in threads]
    sentry_sdk.flush(timeout=15)
    if not a.no_sentry:
        print(f"::notice::Sentry deliveries: {RECEIPTS['accepted']} accepted, {RECEIPTS['refused']} refused, limits {RECEIPTS['limits'][:3]}")
    print(f"finished {counts['done']} conversations, {len(jobs) - counts['done']} left in {first}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
