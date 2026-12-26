"""Deterministic answer checking. No model is involved."""
from __future__ import annotations

from agent.words import parse_result, reply_language


def check(reply: str, key: dict) -> dict:
    res = parse_result(reply)
    if res is None:
        return {"correct": False, "format_ok": False, "wrong_fields": sorted(key)}
    wrong = []
    for f, want in key.items():
        got = res.get(f)
        if f == "documents":
            ok = isinstance(got, list) and sorted(map(str, got)) == sorted(want)
        elif f in ("total_idr", "change_idr"):
            ok = isinstance(got, (int, float)) and not isinstance(got, bool) and got == want
        else:
            ok = got == want
        if not ok:
            wrong.append(f)
    return {"correct": not wrong, "format_ok": True, "wrong_fields": sorted(wrong)}


def misreads(tool_log: list[dict], canonical: dict) -> list[dict]:
    """Tool calls that succeeded on a wrong value: "350.000" read as 350, 12/01 read as December 1."""
    out = []
    for e in tool_log:
        for f, got in (e.get("parsed") or {}).items():
            if f in canonical and got != canonical[f]:
                out.append({"tool": e["tool"], "field": f, "args": e["args"], "read_as": got, "meant": canonical[f]})
    return out


def retries(tool_log: list[dict]) -> int:
    """Calls to a tool that had already failed earlier in the same turn."""
    n, failed = 0, set()
    for e in tool_log:
        k = (e.get("turn"), e["tool"])
        if k in failed:
            n += 1
        if not e["ok"]:
            failed.add(k)
    return n


def wrong_language_replies(messages: list[dict], lang: str) -> int:
    """Final replies, one per turn, written in the other language than the user's."""
    return sum(reply_language(m.get("content")) not in (None, lang)
               for m in messages if m["role"] == "assistant" and not m.get("tool_calls"))
