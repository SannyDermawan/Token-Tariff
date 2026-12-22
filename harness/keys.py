"""Check that the keys work, without printing them. Costs one short request per model.

    python -m harness.keys
"""
import json
import os
import sys
from pathlib import Path

import httpx2 as httpx

BASE = "https://api.groq.com/openai/v1"
TOOL = {"type": "function", "function": {"name": "ping", "description": "Answer the ping", "parameters": {
    "type": "object", "properties": {"word": {"type": "string"}}, "required": ["word"]}}}


def say(level, text):
    print(f"::{level}::{text}" if os.environ.get("GITHUB_ACTIONS") else text)


def main():
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        say("error", "GROQ_API_KEY is not set")
        return 1
    if key != key.strip():
        say("warning", "GROQ_API_KEY has a space or a line break around it")
        key = key.strip()
    plan = json.loads((Path(__file__).parent / "plan.json").read_text())
    ok = True
    with httpx.Client(base_url=BASE, headers={"Authorization": f"Bearer {key}"}, timeout=60) as c:
        r = c.get("/models")
        if r.status_code != 200:
            say("error", f"Groq refused the key: HTTP {r.status_code}")
            return 1
        listed = {m["id"] for m in r.json()["data"]}
        for m in plan["models"]:
            if m not in listed:
                say("error", f"{m}: not offered to this account")
                ok = False
                continue
            r = c.post("/chat/completions", json={"model": m, "temperature": 0, "max_completion_tokens": 300, "tools": [TOOL],
                                                  "messages": [{"role": "user", "content": "Call ping with the word halo."}]})
            left = r.headers.get("x-ratelimit-remaining-requests", "?"), r.headers.get("x-ratelimit-limit-requests", "?")
            called = r.status_code == 200 and bool(r.json()["choices"][0]["message"].get("tool_calls"))
            ok &= called
            say("notice" if called else "error", f"{m}: HTTP {r.status_code}, tool call {'works' if called else 'missing'}, {left[0]} of {left[1]} requests left")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
