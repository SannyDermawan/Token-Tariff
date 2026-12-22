"""Compare what Sentry stored with what the provider sent, call by call.

Raw side:    results/raw_usage.jsonl, read from the HTTP body below the SDK.
Sentry side: the spans dataset of Sentry's Explore API, joined on span id.

    python -m harness.verify            # fetch from Sentry (needs SENTRY_AUTH_TOKEN, scope org:read)
    python -m harness.verify --offline  # reuse results/sentry_spans.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from harness.run_matrix import ROOT, load_env, read_jsonl

FIELDS = {  # Sentry attribute -> path in the provider's usage object
    "gen_ai.usage.input_tokens": ("prompt_tokens",),
    "gen_ai.usage.output_tokens": ("completion_tokens",),
    "gen_ai.usage.total_tokens": ("total_tokens",),
    "gen_ai.usage.cache_read.input_tokens": ("prompt_tokens_details", "cached_tokens"),
    "gen_ai.usage.reasoning.output_tokens": ("completion_tokens_details", "reasoning_tokens"),
}
OPTIONAL = {"gen_ai.usage.cache_read.input_tokens", "gen_ai.usage.reasoning.output_tokens"}  # absent means 0


def parse_dsn(dsn: str) -> tuple[str, str, str]:
    """-> (API host, organization id, project id)"""
    u = urllib.parse.urlparse(dsn)
    m = re.fullmatch(r"o(\d+)\.ingest(?:\.(\w+))?\.sentry\.io", u.hostname or "")
    if not m:
        raise SystemExit("SENTRY_DSN is not a sentry.io DSN")
    return (f"{m.group(2)}.sentry.io" if m.group(2) else "sentry.io"), m.group(1), u.path.strip("/")


def fetch(dsn: str, token: str, query: str, fields: list[str], period: str = "14d") -> list[dict]:
    host, org, project = parse_dsn(dsn)
    base = [("dataset", "spans"), ("project", project), ("query", query), ("statsPeriod", period), ("per_page", "100"),
            ("sort", "-timestamp")] + [("field", f) for f in fields + ["timestamp"]]
    rows, cursor = [], None
    while True:
        q = urllib.parse.urlencode(base + ([("cursor", cursor)] if cursor else []))
        req = urllib.request.Request(f"https://{host}/api/0/organizations/{org}/events/?{q}",
                                     headers={"Authorization": f"Bearer {token}"})
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    body, link = json.load(r), r.headers.get("Link", "")
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or attempt == 4:
                    raise SystemExit(f"Sentry API answered {e.code}: {e.read()[:300]!r}") from None
                time.sleep(2 ** attempt * 3)
        rows += body["data"]
        nxt = re.search(r'rel="next"; results="true"; cursor="([^"]+)"', link)
        if not nxt:
            return rows
        cursor = nxt.group(1)


def num(v):
    return None if v in (None, "") else int(float(v))


def compare(raw: list[dict], spans: list[dict]) -> dict:
    by_id = {s.get("id") or s.get("span_id"): s for s in spans}
    groups: dict = defaultdict(lambda: {"calls": 0, "found": 0, "exact": 0, "fields": defaultdict(Counter)})
    diffs = []
    for r in raw:
        if r.get("status") != 200:
            continue
        g = groups[r.get("probe_mode") or "matrix"]
        g["calls"] += 1
        s = by_id.get(r["span_id"])
        if s is None:
            diffs.append({"span_id": r["span_id"], "mode": r.get("probe_mode") or "matrix", "field": "span",
                          "raw": "sent", "sentry": None})
            continue
        g["found"] += 1
        good = True
        checks = []
        for f, path in FIELDS.items():
            want = r.get("usage") or {}
            for k in path:
                want = (want or {}).get(k) if isinstance(want, dict) else None
            got = num(s.get(f))
            if f in OPTIONAL:
                want, got = want or 0, got or 0
            checks.append((f, want, got))
        checks.append(("gen_ai.response.model", r.get("model"), s.get("gen_ai.response.model") or None))
        for f, want, got in checks:
            same = want == got
            g["fields"][f]["match" if same else ("missing" if got is None else "differs")] += 1
            if not same:
                good = False
                diffs.append({"span_id": r["span_id"], "trace_id": r.get("trace_id"),
                              "mode": r.get("probe_mode") or "matrix", "field": f, "raw": want, "sentry": got})
        g["exact"] += good
    return {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "groups": {k: {**v, "fields": {f: dict(c) for f, c in v["fields"].items()}} for k, v in groups.items()},
            "calls": sum(g["calls"] for g in groups.values()), "found": sum(g["found"] for g in groups.values()),
            "exact": sum(g["exact"] for g in groups.values()), "differences": diffs}


def compare_tools(runs: list[dict], tool_spans: list[dict]) -> dict:
    """Tool calls and failed tool calls per trace: our log against Sentry's execute_tool spans."""
    seen, bad = Counter(), Counter()
    for s in tool_spans:
        seen[s["trace"]] += 1
        bad[s["trace"]] += str(s.get("span.status")) not in ("ok", "None", "", "unknown")
    out = {"conversations": 0, "calls_match": 0, "failures_match": 0}
    for r in runs:
        out["conversations"] += 1
        out["calls_match"] += seen[r["trace_id"]] == r["tool_calls"]
        out["failures_match"] += bad[r["trace_id"]] == r["tool_failures"]
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--offline", action="store_true")
    a = p.parse_args(argv)
    load_env()
    chat_f, tool_f = a.results / "sentry_spans.jsonl", a.results / "sentry_tool_spans.jsonl"
    if not a.offline:
        dsn, token = os.environ.get("SENTRY_DSN"), os.environ.get("SENTRY_AUTH_TOKEN")
        if not dsn or not token:
            print("SENTRY_DSN and SENTRY_AUTH_TOKEN are needed to read spans back from Sentry")
            return 2
        chat = fetch(dsn, token, "span.op:gen_ai.chat",
                     ["id", "trace", "gen_ai.response.model", "gen_ai.conversation.id", "span.duration", *FIELDS])
        tools = fetch(dsn, token, "span.op:gen_ai.execute_tool", ["id", "trace", "gen_ai.tool.name", "span.status"])
        for f, rows in ((chat_f, chat), (tool_f, tools)):
            f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    out = compare(read_jsonl(a.results / "raw_usage.jsonl"), read_jsonl(chat_f))
    out["tools"] = compare_tools(read_jsonl(a.results / "runs.jsonl"), read_jsonl(tool_f))
    (a.results / "verify.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{out['exact']}/{out['calls']} calls match the provider on every field, {out['found']} found in Sentry")
    for k, g in out["groups"].items():
        print(f"  {k}: {g['exact']}/{g['calls']} exact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
