"""Deterministic answer checking. No model is involved."""
from __future__ import annotations

import json
import re


def parse_result(reply: str) -> dict | None:
    """Read the last RESULT line. Tolerates markdown around it, nothing else."""
    found = None
    for m in re.finditer(r"RESULT[\s*`:]*", reply or ""):
        start = reply.find("{", m.end() - 1)
        if start == -1 or reply[m.end():start].strip("`* \n:json"):
            continue
        try:
            obj, _ = json.JSONDecoder().raw_decode(reply[start:])
        except ValueError:
            continue
        if isinstance(obj, dict):
            found = obj
    return found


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


_ID = set("yang untuk dan anda dengan dari ini itu di ke pada adalah tidak ada bisa akan atau jika sudah berikut biaya biayanya uang kembalian sisa slot tersedia kantor saya hari tanggal pukul jam mulai perlu harus juga oleh sebesar kurang".split())
_EN = set("the to and you of your for is are with from this that on at in a an will need it be if have can not available office day date starting costs cost fee change short total left i would please also".split())


def reply_language(text: str) -> str | None:
    """English or Indonesian, by counting everyday words. None when there is too little text to tell."""
    words = re.findall(r"[a-z]+", re.sub(r"RESULT.*", "", text or "", flags=re.S).lower())
    i, e = sum(w in _ID for w in words), sum(w in _EN for w in words)
    if i + e < 3 or max(i, e) < 2 * min(i, e):
        return None
    return "id" if i > e else "en"


def wrong_language_replies(messages: list[dict], lang: str) -> int:
    """Final replies, one per turn, written in the other language than the user's."""
    return sum(reply_language(m.get("content")) not in (None, lang)
               for m in messages if m["role"] == "assistant" and not m.get("tool_calls"))
