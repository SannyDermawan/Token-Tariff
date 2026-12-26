"""Did the slip check's errors arrive? Reads the marked spans back from Sentry and compares them with our own log.

    python -m harness.red   # needs SENTRY_AUTH_TOKEN, scope org:read. Writes results/check/in_sentry.json
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

from harness.run_matrix import ROOT, load_env, read_jsonl
from harness.verify import fetch

FIELDS = ["id", "trace", "span.op", "span.status", "error.type", "error.message", "slip.mismatch"]


def compare(fresh: list[dict], spans: list[dict]) -> dict:
    """One marked span per tool call that differs and one per answer that differs, in the same trace."""
    ours = Counter()
    for r in fresh:
        n = sum(bool(e.get("mismatch")) for e in r["tool_log"]) + len(r["answer_mismatch"])
        if n:
            ours[r["trace_id"]] = n
    there = Counter(s["trace"] for s in spans if s.get("span.status") not in (None, "", "ok"))
    return {"conversations": len(ours), "spans": sum(ours.values()), "found_red": sum(min(n, there[t]) for t, n in ours.items()),
            "other_traces": len(set(there) - set(ours)), "statuses": dict(Counter(str(s.get("span.status")) for s in spans)),
            "messages": sorted({str(s.get("error.message")) for s in spans if s.get("trace") in ours})}


def main() -> int:
    load_env()
    if not os.environ.get("SENTRY_AUTH_TOKEN"):
        print("SENTRY_AUTH_TOKEN is needed")
        return 2
    d = ROOT / "results" / "check"
    spans = fetch(os.environ["SENTRY_DSN"], os.environ["SENTRY_AUTH_TOKEN"], "has:slip.mismatch", FIELDS)
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **compare(read_jsonl(d / "fresh.jsonl"), spans)}
    (d / "in_sentry.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
