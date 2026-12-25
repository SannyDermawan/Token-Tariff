"""results/runs.jsonl -> results/summary.json, summary.md, summary.csv

Every number on the site and in the article comes from summary.json. English and
Indonesian are only compared on complete pairs: same task, model, version and repeat.
"""
from __future__ import annotations

import csv
import json
import math
import random
import statistics as st
import sys
import time
from pathlib import Path

from harness.check import parse_result, wrong_language_replies
from harness.run_matrix import PLAN, ROOT, matrix, read_jsonl, run_key
from tasks.build_tasks import load

PRICES = json.loads((ROOT / "harness" / "prices.json").read_text())


def cost(r: dict) -> float:
    p = PRICES["models"][r["model"]]
    return (r["input_tokens"] * p["input"] + r["output_tokens"] * p["output"]) / 1e6


def side(rows: list[dict]) -> dict:
    n = len(rows)
    tot = lambda k: sum(r[k] for r in rows)  # noqa: E731
    return {
        "runs": n,
        "input_tokens": tot("input_tokens"), "output_tokens": tot("output_tokens"),
        "reasoning_tokens": tot("reasoning_tokens"), "cached_tokens": tot("cached_tokens"),
        "tokens": tot("input_tokens") + tot("output_tokens"),
        "tokens_per_run": round((tot("input_tokens") + tot("output_tokens")) / n, 1),
        "output_tokens_per_run": round(tot("output_tokens") / n, 1),
        "model_calls": tot("model_calls"), "model_calls_per_run": round(tot("model_calls") / n, 2),
        "median_model_latency_s": round(st.median(r["model_latency_s"] for r in rows), 3),
        "mean_model_latency_s": round(tot("model_latency_s") / n, 3),
        "tool_calls": tot("tool_calls"), "tool_failures": tot("tool_failures"),
        "tool_failure_rate": round(tot("tool_failures") / tot("tool_calls"), 4) if tot("tool_calls") else None,
        "retries": tot("retries"), "bad_generations": tot("bad_generations"),
        "misread_calls": sum(len(r["misreads"]) for r in rows),
        "runs_with_misread": sum(bool(r["misreads"]) for r in rows),
        "correct": sum(r["correct"] for r in rows), "wrong": sum(not r["correct"] for r in rows),
        "wrong_rate": round(sum(not r["correct"] for r in rows) / n, 4),
        # wrong although no tool call failed and no call was rejected: nothing in the trace is red
        "silent_wrong": sum(not r["correct"] and not r["tool_failures"] and not r["bad_generations"] for r in rows),
        "missing_result_line": sum(not r["format_ok"] for r in rows),
        "wrong_language_replies": sum(wrong_language_replies(r["messages"], r["lang"]) for r in rows),
        "est_cost_usd": round(sum(map(cost, rows)), 6),
        "est_cost_usd_per_1000_runs": round(sum(map(cost, rows)) / n * 1000, 4),
    }


def pct(a: float, b: float) -> float | None:
    return round((b / a - 1) * 100, 1) if a else None


def bootstrap(pairs: list[tuple[dict, dict]], f, n: int = 2000) -> list[float] | None:
    """95% interval for the ID/EN ratio, resampling whole pairs. Fixed seed."""
    if len(pairs) < 5:
        return None
    rng, out = random.Random(7), []
    for _ in range(n):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        a, b = sum(f(e) for e, _ in s), sum(f(i) for _, i in s)
        if a:
            out.append((b / a - 1) * 100)
    out.sort()
    return [round(out[int(len(out) * q)], 1) for q in (0.025, 0.975)] if out else None


def sign_p(a: int, b: int) -> float | None:
    """How often a split at least this uneven happens if both directions are equally likely."""
    n = a + b
    return round(min(1.0, 2 * sum(math.comb(n, k) for k in range(min(a, b) + 1)) / 2 ** n), 4) if n else None


def sign_test(pairs: list[tuple[dict, dict]]) -> dict:
    """Pairs where only one side was wrong, and how surprising the split is if language made no difference."""
    a = sum(not e["correct"] and i["correct"] for e, i in pairs)
    b = sum(e["correct"] and not i["correct"] for e, i in pairs)
    return {"only_en_wrong": a, "only_id_wrong": b, "sign_test_p": sign_p(a, b)}


def compare(rows: list[dict]) -> dict | None:
    by = {}
    for r in rows:
        by.setdefault((r["prompt_version"], r["task_id"], r["model"], r["repeat"]), {})[r["lang"]] = r
    pairs = [(p["en"], p["id"]) for p in by.values() if len(p) == 2]
    if not pairs:
        return None
    en, idn = side([e for e, _ in pairs]), side([i for _, i in pairs])
    tok = lambda r: r["input_tokens"] + r["output_tokens"]  # noqa: E731
    return {"pairs": len(pairs), "en": en, "id": idn, "tariff": {
        "tokens_pct": pct(en["tokens"], idn["tokens"]), "tokens_pct_ci95": bootstrap(pairs, tok),
        "output_tokens_pct": pct(en["output_tokens"], idn["output_tokens"]),
        "latency_pct": pct(en["mean_model_latency_s"], idn["mean_model_latency_s"]),
        "cost_pct": pct(en["est_cost_usd"], idn["est_cost_usd"]),
        "tool_failures_en": en["tool_failures"], "tool_failures_id": idn["tool_failures"],
        "wrong_en": en["wrong"], "wrong_id": idn["wrong"], **sign_test(pairs)}}


def breakdown(rows: list[dict]) -> dict:
    tools: dict = {}
    for r in rows:
        for e in r["tool_log"]:
            t = tools.setdefault(e["tool"] or "unparsable_call", {}).setdefault(r["lang"], {"calls": 0, "failed": 0})
            t["calls"] += 1
            t["failed"] += not e["ok"]
    return tools


def showcase(rows: list[dict]) -> dict | None:
    """The pair whose token tariff is closest to the median pair. Picked by rule, not by hand."""
    by: dict = {}
    for r in rows:
        by.setdefault((r["task_id"], r["model"], r["repeat"]), {})[r["lang"]] = r
    tok = lambda r: r["input_tokens"] + r["output_tokens"]  # noqa: E731
    pairs = [p for p in by.values() if len(p) == 2 and tok(p["en"]) and tok(p["id"])]
    if not pairs:
        return None
    ratio = lambda p: tok(p["id"]) / tok(p["en"])  # noqa: E731
    mid = st.median(map(ratio, pairs))
    p = min(pairs, key=lambda p: (abs(ratio(p) - mid), p["en"]["task_id"], p["en"]["model"]))
    pick = lambda r: {  # noqa: E731
        "question": [m["content"] for m in r["messages"] if m["role"] == "user"], "conversation_id": r["conversation_id"],
        "input_tokens": r["input_tokens"], "output_tokens": r["output_tokens"], "tokens": tok(r),
        "model_calls": r["model_calls"], "model_latency_s": round(r["model_latency_s"], 2), "tool_calls": r["tool_calls"],
        "tool_failures": r["tool_failures"], "misreads": len(r["misreads"]), "correct": r["correct"],
        "est_cost_usd": round(cost(r), 7),
        "tools": [{"tool": e["tool"], "ok": e["ok"]} for e in r["tool_log"]]}
    return {"task_id": p["en"]["task_id"], "model": p["en"]["model"], "rule": "pair closest to the median token tariff",
            "tokens_pct": pct(tok(p["en"]), tok(p["id"])), "en": pick(p["en"]), "id": pick(p["id"])}


def quiet_mistake(rows: list[dict], spans: list[dict]) -> dict | None:
    """The task most models got right in English and wrong in Indonesian with no failed step. Ties: first task, first model."""
    by: dict = {}
    for r in rows:
        by.setdefault((r["task_id"], r["model"], r["repeat"]), {})[r["lang"]] = r
    hits: dict = {}
    for (task, model, _), p in sorted(by.items()):
        i, e = p.get("id"), p.get("en")
        if i and e and e["correct"] and not i["correct"] and not i["tool_failures"] and not i["bad_generations"]:
            hits.setdefault(task, []).append((model, p))
    if not hits:
        return None
    task = max(sorted(hits), key=lambda t: len(hits[t]))
    model, p = hits[task][0]
    call = lambda r: [{"tool": e["tool"], "args": json.loads(e["args"] or "{}")} for e in r["tool_log"]  # noqa: E731
                      if e["ok"] and e["tool"] != "get_requirements"][-1:]
    pick = lambda r: {"question": [m["content"] for m in r["messages"] if m["role"] == "user"], "call": call(r),  # noqa: E731
                      "result": parse_result(r["reply"]), "steps": steps(r, spans), "conversation_id": r["conversation_id"]}
    return {"task_id": task, "model": model, "models": [m for m, _ in hits[task]], "wrong_fields": p["id"]["wrong_fields"],
            "en": pick(p["en"]), "id": pick(p["id"])}


def grid(rows: list[dict]) -> list[list]:
    """One entry per complete pair: task, model, English right, Indonesian right. Drives the dots on the site."""
    by: dict = {}
    for r in rows:
        by.setdefault((r["task_id"], r["model"], r["repeat"]), {})[r["lang"]] = r["correct"]
    return [[t, m, p["en"], p["id"]] for (t, m, _), p in sorted(by.items()) if len(p) == 2]


def matched(runs: list[dict], a: str = "v1", b: str = "v2") -> dict | None:
    """Before and after on the conversations both versions have run: same task, language and model.
    "slips" are conversations with at least one reply in the other language than the user's."""
    by: dict = {}
    for r in runs:
        by.setdefault((r["task_id"], r["model"], r["lang"], r["repeat"]), {})[r["prompt_version"]] = r
    out, both = {}, [p for p in by.values() if a in p and b in p]
    for lang in ("en", "id"):
        rows = [p for p in both if p[a]["lang"] == lang]
        slip = lambda r: wrong_language_replies(r["messages"], r["lang"]) > 0  # noqa: E731
        out[lang] = {"runs": len(rows), "wrong": [sum(not p[v]["correct"] for p in rows) for v in (a, b)],
                     "slips": [sum(slip(p[v]) for p in rows) for v in (a, b)]}
    if not (out["en"]["runs"] and out["id"]["runs"]):
        return None
    fixed = sum(not p[a]["correct"] and p[b]["correct"] for p in both)
    broke = sum(p[a]["correct"] and not p[b]["correct"] for p in both)
    tok = [round(sum(p[v]["input_tokens"] + p[v]["output_tokens"] for p in both) / len(both), 1) for v in (a, b)]
    out["all"] = {"runs": len(both), "fixed": fixed, "broke": broke, "sign_test_p": sign_p(fixed, broke),
                  "tokens_per_run": tok, "tokens_pct": pct(*tok)}
    return out


def steps(r: dict, spans: list[dict]) -> list[dict]:
    """The steps of one conversation in order. Durations are the ones Sentry stored."""
    chats = sorted((s for s in spans if s["trace"] == r["trace_id"]), key=lambda s: (s["timestamp"], s["gen_ai.usage.input_tokens"]))
    out = [{"kind": "model", "ms": round(s["span.duration"], 1), "tokens": s["gen_ai.usage.total_tokens"]} for s in chats]
    for k, e in enumerate(r["tool_log"]):
        out.insert(min(len(out), 2 * k + 1), {"kind": "tool", "name": e["tool"], "ok": e["ok"], "ms": round(r["tool_latency_s"] * 1000 / len(r["tool_log"]), 2)})
    return out


def summarize(runs: list[dict], plan: dict, tasks: list[dict], spans: list[dict] | None = None) -> dict:
    want = set(matrix(plan, tasks))
    have = {run_key(r) for r in runs}
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "status": "empty" if not runs else ("complete" if want <= have else "partial"),
           "runs_done": len(have), "runs_planned": len(want | have), "tasks": len(tasks), "plan": plan,
           "prices": PRICES, "versions": {}}
    if runs:
        out["first_run"], out["last_run"] = (time.strftime("%Y-%m-%d", time.gmtime(f(r["ts"] for r in runs)))
                                             for f in (min, max))
    for v in sorted({r["prompt_version"] for r in runs}):
        rows = [r for r in runs if r["prompt_version"] == v]
        c = compare(rows)
        if not c:
            continue
        out["versions"][v] = {
            "overall": c,
            "by_model": {m: compare([r for r in rows if r["model"] == m]) for m in sorted({r["model"] for r in rows})},
            "by_category": {k: compare([r for r in rows if r["category"] == k])
                            for k in sorted({r["category"] for r in rows})},
            "tools": breakdown(rows), "showcase": showcase(rows), "quiet_mistake": quiet_mistake(rows, spans or []),
            "grid": grid(rows)}
    out["matched"] = matched(runs)
    return out


def table(s: dict) -> list[list]:
    head = ["version", "model", "lang", "runs", "tokens/run", "output/run", "median latency s", "tool calls",
            "tool failures", "retries", "misreads", "wrong", "est. USD per 1000 runs"]
    rows = [head]
    for v, d in s["versions"].items():
        for name, c in [("all", d["overall"]), *d["by_model"].items()]:
            for lang in ("en", "id") if c else ():
                x = c[lang]
                rows.append([v, name, lang, x["runs"], x["tokens_per_run"], x["output_tokens_per_run"],
                             x["median_model_latency_s"], x["tool_calls"], x["tool_failures"], x["retries"],
                             x["misread_calls"], x["wrong"], x["est_cost_usd_per_1000_runs"]])
    return rows


def main(results: Path = ROOT / "results") -> int:
    s = summarize(read_jsonl(results / "runs.jsonl"), json.loads(PLAN.read_text()), load(),
                  read_jsonl(results / "sentry_spans.jsonl"))
    (results / "summary.json").write_text(json.dumps(s, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    t = table(s)
    with (results / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(t)
    md = ["| " + " | ".join(map(str, r)) + " |" for r in t]
    md.insert(1, "|" + "---|" * len(t[0]))
    (results / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"{s['status']}: {s['runs_done']}/{s['runs_planned']} conversations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
