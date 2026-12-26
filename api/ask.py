"""The live demo: one question to the real agent, on Groq, traced in Sentry, with the slip check on.

GET  /api/ask  -> is it ready
POST /api/ask  {"question": "...", "version": "v1" | "v2"} -> the steps, the answer and what the check found

The Groq key is on the free plan (100 requests a day per model), so visitors share a small budget: a few
questions each, and an hourly cap for everybody. When it is used up the page plays a recorded run instead.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("SENTRY_ENVIRONMENT", "live-demo")

import openai  # noqa: E402
import sentry_sdk  # noqa: E402

from agent import loket  # noqa: E402
from agent.slip import READER, SlipCheck  # noqa: E402
from agent.story import story  # noqa: E402
from agent.tracing import Probe, init_sentry, make_client  # noqa: E402
from agent.words import leaning  # noqa: E402

loket.SHORT_WAIT_S = 6  # a visitor does not wait a minute for the per-minute limit
MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
MAX_CHARS, WINDOW_S, PER_VISITOR, PER_VISITOR_DAY, PER_HOUR = 300, 600, 6, 15, 40
_visits: dict[str, deque] = defaultdict(deque)
_all: deque = deque()
_left: dict[str, tuple[int, float]] = {}  # model -> requests left when last seen, and when
_sentry = {"on": None}


def allow(visitor: str, now: float) -> str | None:
    """None when this question may run, otherwise which limit it hit."""
    mine = _visits[visitor]
    while mine and now - mine[0] > 86400:
        mine.popleft()
    while _all and now - _all[0] > 3600:
        _all.popleft()
    if sum(now - t <= WINDOW_S for t in mine) >= PER_VISITOR or len(mine) >= PER_VISITOR_DAY:
        return "visitor_limit"
    if len(_all) >= PER_HOUR:
        return "busy"
    mine.append(now)
    _all.append(now)
    return None


def ready() -> bool:
    if _sentry["on"] is None:
        _sentry["on"] = init_sentry()
    return bool(os.environ.get("GROQ_API_KEY")) and _sentry["on"]


def ask(question: str, version: str) -> tuple[int, dict]:
    last: Exception | None = None
    now = time.time()
    fresh = lambda m: _left.get(m, (99, 0))[0] >= 4 or now - _left[m][1] > 1800  # noqa: E731
    for model in [m for m in MODELS if fresh(m)]:
        probe = Probe()
        client = make_client(probe).with_options(timeout=20)
        try:
            run = loket.run_conversation(client, probe, model=model, version=version, lang=leaning(question), task_id="live",
                                         turns=[question], check=SlipCheck(client), tags={"source": "live demo", "check": "on"},
                                         user="visitor")
        except (loket.Quota, openai.RateLimitError) as e:
            last = e
            continue
        finally:
            for r in probe.rows:
                if (n := r["headers"].get("x-ratelimit-remaining-requests")) is not None:
                    _left[r["request_model"]] = (int(n), now)
        return 200, {"live": True, "question": question, **story(run, probe.rows, READER)}
    return 503, {"error": "quota", "detail": type(last).__name__ if last else "no requests left"}


class handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict) -> None:
        b = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("content-type", "application/json; charset=utf-8"), ("cache-control", "no-store"), ("content-length", str(len(b)))):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send(200, {"ready": ready()})

    def do_POST(self):
        try:
            n = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(n)) if 0 < n < 4000 else {}
            question = re.sub(r"\s+", " ", str(body.get("question") or "")).strip()
        except (ValueError, AttributeError):
            body, question = {}, ""
        if not 3 <= len(question) <= MAX_CHARS:
            return self._send(400, {"error": "length", "max": MAX_CHARS})
        if not ready():
            return self._send(503, {"error": "not_ready"})
        visitor = (self.headers.get("x-real-ip") or self.headers.get("x-forwarded-for") or "?").split(",")[0].strip()
        if why := allow(visitor, time.time()):
            return self._send(429, {"error": why})
        try:
            code, out = ask(question, "v2" if body.get("version") == "v2" else "v1")
        except Exception as e:
            sentry_sdk.capture_exception(e)
            code, out = 502, {"error": "failed"}
        sentry_sdk.flush(timeout=4)  # the function may freeze right after the reply
        self._send(code, out)

    def log_message(self, *a):  # no visitor addresses in the logs
        pass
