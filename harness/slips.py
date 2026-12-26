"""Test the slip check (agent/slip.py). Two parts, both resumable, both on the free quota.

    python -m harness.slips            # new tasks first, then the slips for the recorded conversations
    python -m harness.slips --offline  # only recompute results/check/check.json from the files

1. New tasks. The unchanged first version of the agent answers 12 pairs it has never seen, with the check on.
   Silent mistakes show up in Sentry as errors on the tool that made them.
2. Recorded conversations. The reader fills in a slip for the user's words in each of the 60 recorded tasks,
   and code replays the tool calls of all 360 runs against it. No agent runs again.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import openai
import sentry_sdk

from agent.loket import Quota, run_conversation
from agent.slip import READER, SlipCheck, compare_answer, compare_call
from agent.tools import run_tool
from agent.tracing import Probe, append_jsonl, init_sentry, make_client, sentry_accepts
from harness.check import check, wrong_language_replies
from harness.run_matrix import ROOT, Pacer, load_env, read_jsonl
from tasks.build_tasks import FRESH_OUT, load

# Found when reading the results: today is a Tuesday in these tasks, so "next Thursday" can also mean this week's.
# The answer key takes the later one. Counting it would make the check look better than it is, so the score leaves it out.
SET_ASIDE = {"x08": "next Thursday can mean two dates"}
AGENTS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def replay(run: dict, texts: list[str], slips: dict) -> list[dict] | None:
    """Every difference the check would have marked in a recorded run. None when a slip has not been read yet.
    A slip that is null was tried and came back unusable. The live check is silent then, so this one is too."""
    found, outputs, answers = [], [], [m for m in run["messages"] if m["role"] == "assistant" and not m.get("tool_calls")]
    for turn in range(1, len(texts) + 1):
        key = tuple(texts[:turn])
        if key not in slips:
            return None
        slip = slips[key]
        for e in run["tool_log"]:
            if e.get("turn") != turn or not e["ok"]:
                continue
            out, parsed = run_tool(e["tool"], e["args"], run["prompt_version"])
            outputs.append(out)
            found += [{**d, "turn": turn, "where": e["tool"]} for d in compare_call(e["tool"], e["args"], out, parsed, slip)]
        if turn <= len(answers):
            found += [{**d, "turn": turn, "where": "answer"} for d in compare_answer(answers[turn - 1]["content"] or "", outputs, slip)]
    return found


def score(rows: list[dict]) -> dict:
    """rows: correct, silent, other_language, diffs. A reply in the wrong language counts as a real mistake too."""
    out: dict = {}
    values = lambda r: [d for d in r["diffs"] if d["field"] != "language"]  # noqa: E731
    silent = [r for r in rows if not r["correct"] and r["silent"]]
    right = [r for r in rows if r["correct"]]
    out["runs"] = len(rows)
    out["silent_wrong"], out["silent_caught"] = len(silent), sum(bool(values(r)) for r in silent)
    out["right"], out["false_alarms"] = len(right), sum(bool(values(r)) for r in right)
    other = [r for r in rows if r["other_language"]]
    out["other_language"], out["other_language_caught"] = len(other), sum(any(d["field"] == "language" for d in r["diffs"]) for r in other)
    out["language_false_alarms"] = sum(any(d["field"] == "language" for d in r["diffs"]) for r in rows if not r["other_language"])
    out["fields"] = dict(Counter(d["field"] for r in silent for d in {x["field"]: x for x in values(r)}.values()))
    out["missed"] = [r["id"] for r in silent if not values(r)]
    out["false_alarm_runs"] = [{"id": r["id"], "diffs": values(r)} for r in right if values(r)]
    return out


def evaluate(results: Path) -> dict:
    d = results / "check"
    slips = {tuple(r["texts"]): r["slip"] for r in read_jsonl(d / "slips.jsonl")}
    tasks = {t["id"]: t for t in load()}
    recorded, waiting = {}, 0
    for r in read_jsonl(results / "runs.jsonl"):
        t = tasks[r["task_id"]]
        diffs = replay(r, t["en"] if r["lang"] == "en" else t["id_text"], slips)
        if diffs is None:
            waiting += 1
            continue
        recorded.setdefault(r["prompt_version"], []).append(_row(r, diffs))
    fresh, new, changed = [], {t["id"]: t for t in load(FRESH_OUT)}, []
    for r in read_jsonl(d / "fresh.jsonl"):
        live = [x for e in r["tool_log"] for x in e.get("mismatch", [])] + [x for a in r["answer_mismatch"] for x in a["diffs"]]
        diffs = replay(r, new[r["task_id"]]["en" if r["lang"] == "en" else "id_text"], slips)
        if diffs is None:
            diffs = live
        elif {x["field"] for x in diffs} != {x["field"] for x in live}:  # the rules were edited after this run
            changed.append({"id": r["conversation_id"], "then": sorted({x["field"] for x in live}), "now": sorted({x["field"] for x in diffs})})
        fresh.append(_row(r, diffs) | {"task": r["task_id"]})
    counted = [x for x in fresh if x["task"] not in SET_ASIDE]
    return {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reader": READER, "waiting": waiting,
            "unreadable": sum(s is None for s in slips.values()),
            "recorded": {v: score(x) for v, x in sorted(recorded.items())}, "fresh": score(counted) if counted else None,
            "fresh_with_set_aside": score(fresh) if fresh else None, "set_aside": SET_ASIDE, "fresh_changed": changed,
            "fresh_planned": len(load(FRESH_OUT)) * 2 * len(AGENTS)}


def _row(r: dict, diffs: list[dict]) -> dict:
    return {"id": r["conversation_id"], "correct": r["correct"], "silent": not r["tool_failures"] and not r["bad_generations"],
            "other_language": wrong_language_replies(r["messages"], r["lang"]) > 0, "diffs": diffs}


def run_fresh(model: str, jobs: list[tuple], reader: SlipCheck, d: Path, a, say) -> None:
    probe = Probe(d / "raw_usage.jsonl")
    client, pacer = make_client(probe, a.base_url), Pacer(probe, a.rpm)
    for t, lang in jobs:
        left = pacer.requests_left()
        if left is not None and left < 4:
            return say(model, f"{left} requests left today")
        try:
            r = run_conversation(client, probe, model=model, version="v1", lang=lang, task_id=t["id"], check=reader,
                                 turns=t["en"] if lang == "en" else t["id_text"], before_call=pacer, tags={"check": "on"})
        except (Quota, openai.RateLimitError) as e:
            return say(model, f"quota: {type(e).__name__}")
        except Exception as e:  # one broken conversation must not stop the rest
            say(model, f"{t['id']} {lang} failed: {type(e).__name__} {str(e)[:200]}")
            continue
        append_jsonl(d / "fresh.jsonl", r | {"category": t["category"], **check(r["reply"], t["key"]), "ts": time.time()})
        n = [x for e in r["tool_log"] for x in e.get("mismatch", [])] + r["answer_mismatch"]
        say(model, f"{t['id']} {lang}: {'red' if n else 'green'}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--base-url")
    p.add_argument("--rpm", type=float, default=9.5)
    p.add_argument("--patient", type=float, default=0, help="hours to keep waiting for quota for the last slips")
    p.add_argument("--limit", type=int, help="new tasks per model and language")
    a = p.parse_args(argv)
    d = a.results / "check"
    if not a.offline:
        load_env()
        if not os.environ.get("GROQ_API_KEY") or not init_sentry():
            print("GROQ_API_KEY and SENTRY_DSN are needed")
            return 2
        if not a.base_url and not sentry_accepts():
            print("::error::Sentry did not accept a test span, so nothing was run")
            return 3
        say = lambda m, s: print(f"[{m.split('/')[-1]}] {s}", flush=True)  # noqa: E731
        known, saved, lock = {tuple(r["texts"]): r["slip"] for r in read_jsonl(d / "slips.jsonl")}, set(), threading.Lock()
        saved |= set(known)
        probe = Probe(d / "raw_usage.jsonl")
        probe.ctx = {"role": "reader"}
        pacer = Pacer(probe, a.rpm)
        reader = SlipCheck(make_client(probe, a.base_url), pacer_wait(pacer), known)

        class Shared(SlipCheck):
            """One reader for both agents, one call at a time, and every new slip is written down."""

            def read(self, texts, conversation_id=None):
                with lock:
                    slip = SlipCheck.read(self, texts, conversation_id)
                    k = tuple(texts)
                    if slip and k not in saved:
                        saved.add(k)
                        append_jsonl(d / "slips.jsonl", {"texts": list(k), "slip": slip, "reader": READER, "ts": time.time()})
                    return slip

        shared = Shared(reader.client, reader.before_call, known)
        done = {(r["task_id"], r["lang"], r["model"]) for r in read_jsonl(d / "fresh.jsonl")}
        jobs = {m: [(t, lang) for t in load(FRESH_OUT)[:a.limit] for lang in ("en", "id") if (t["id"], lang, m) not in done] for m in AGENTS}
        threads = [threading.Thread(target=run_fresh, args=(m, j, shared, d, a, say)) for m, j in jobs.items()]
        [t.start() for t in threads]
        [t.join() for t in threads]
        todo = [t[side][:n] for t in load() for side in ("en", "id_text") for n in range(1, len(t[side]) + 1)]
        until, n = time.time() + a.patient * 3600, 0
        while n < len(todo):
            try:
                if tuple(todo[n]) not in known:
                    shared.read(todo[n], f"recorded-{n}")
                n += 1
            except openai.RateLimitError:
                if time.time() > until:
                    say(READER, "quota reached, the rest of the slips follow next time")
                    break
                time.sleep(300)  # the daily quota comes back one request at a time
        sentry_sdk.flush(timeout=20)
    out = evaluate(a.results)
    d.mkdir(parents=True, exist_ok=True)
    (d / "check.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "generated_at"}, ensure_ascii=False)[:3000])
    return 0


def pacer_wait(pacer: Pacer):
    def wait():
        time.sleep(pacer())
    return wait


if __name__ == "__main__":
    sys.exit(main())
