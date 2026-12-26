"""Sentry setup and the raw-response probe.

The probe sits below both the OpenAI SDK and Sentry: it reads the HTTP body that the
provider sent, so its numbers do not pass through any code that Sentry instruments.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import openai
import sentry_sdk

AGENT_NAME = "Loket"
_lock = threading.Lock()


def init_sentry(transport=None, dsn: str | None = None) -> bool:
    dsn = dsn or os.environ.get("SENTRY_DSN")
    if not dsn:
        return False
    kw = {"transport": transport} if transport else {}
    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=1.0,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "benchmark"),
        release=os.environ.get("GITHUB_SHA", "local")[:12],
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        send_client_reports=False,
        server_name="harness",
        **kw,
    )
    _count_receipts()
    return True


RECEIPTS: dict = {"accepted": 0, "refused": 0, "limits": []}


def _count_receipts() -> None:
    """Note how Sentry's server answered each delivery, so a run never goes on without its traces."""
    RECEIPTS.update(accepted=0, refused=0, limits=[])
    t = sentry_sdk.get_client().transport
    original = getattr(t, "_update_rate_limits", None)
    if original is None:
        return

    def noted(response):
        RECEIPTS["accepted" if 200 <= response.status < 300 else "refused"] += 1
        if limit := response.headers.get("x-sentry-rate-limits"):
            RECEIPTS["limits"].append(limit)
        return original(response)
    t._update_rate_limits = noted


def sentry_accepts() -> bool:
    """Send one small span and see whether Sentry takes it."""
    with sentry_sdk.traces.start_span(name="delivery check", attributes={"sentry.op": "check"}, parent_span=None):
        pass
    sentry_sdk.flush(timeout=20)
    return RECEIPTS["accepted"] > 0 and not RECEIPTS["refused"] and not RECEIPTS["limits"]


def append_jsonl(path: Path, row: dict) -> None:
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


_KEEP_HEADERS = ("x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
                 "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
                 "retry-after")


def _error(e) -> dict:
    if not isinstance(e, dict):
        return {"error": None}
    return {"error": e.get("code"), "error_message": re.sub(r"org_\w+", "org_…", str(e.get("message")))[:400]}


def _usage_from_body(text: str, streaming: bool) -> dict:
    if not streaming:
        try:
            body = json.loads(text)
        except ValueError:
            return {"usage": None}
        msg = ((body.get("choices") or [{}])[0].get("message") or {})
        return {"id": body.get("id"), "model": body.get("model"), "usage": body.get("usage"),
                "tool_calls": [c["function"]["name"] for c in msg.get("tool_calls") or []],
                **_error(body.get("error"))}
    out = {"id": None, "model": None, "usage": None, "usage_location": None, "tool_calls": []}
    for line in text.splitlines():
        if not line.startswith("data: ") or line == "data: [DONE]":
            continue
        ch = json.loads(line[6:])
        out["id"], out["model"] = ch.get("id") or out["id"], ch.get("model") or out["model"]
        if ch.get("usage"):
            out["usage"], out["usage_location"] = ch["usage"], "usage"
        elif (ch.get("x_groq") or {}).get("usage"):
            if out["usage"] is None:
                out["usage"], out["usage_location"] = ch["x_groq"]["usage"], "x_groq.usage"
        for c in ch.get("choices") or []:
            for t in (c.get("delta") or {}).get("tool_calls") or []:
                if (t.get("function") or {}).get("name"):
                    out["tool_calls"].append(t["function"]["name"])
    return out


class Probe:
    """One per model worker. Keeps the last rate-limit headers and logs every raw response."""

    def __init__(self, raw_path: Path | None = None):
        self.raw_path = raw_path
        self.ctx: dict = {}
        self.last: dict = {}
        self.rows: list[dict] = []

    def on_response(self, response) -> None:
        response.read()
        span = sentry_sdk.get_current_span()
        span_id = getattr(span, "span_id", None)
        if span is not None and span.get_attributes().get("sentry.op") == "http.client":
            span_id = span._parent_span_id  # Sentry nests an HTTP span inside the gen_ai.chat span we want
        streaming = "text/event-stream" in response.headers.get("content-type", "")
        req = json.loads(response.request.content or b"{}")
        row = {
            "ts": time.time(), **self.ctx,
            "trace_id": getattr(span, "trace_id", None), "span_id": span_id,
            "status": response.status_code, "streaming": bool(req.get("stream")),
            "include_usage": bool((req.get("stream_options") or {}).get("include_usage")),
            "request_model": req.get("model"),
            **_usage_from_body(response.text, streaming),
            "headers": {h: response.headers[h] for h in _KEEP_HEADERS if h in response.headers},
        }
        self.rows.append(row | {"seconds": response.elapsed.total_seconds()})
        self.last = row
        if self.raw_path:
            append_jsonl(self.raw_path, row)


def make_client(probe: Probe, base_url: str | None = None, api_key: str | None = None) -> openai.OpenAI:
    return openai.OpenAI(
        base_url=base_url or os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
        api_key=api_key or os.environ["GROQ_API_KEY"],
        max_retries=0,  # one HTTP request per span, so raw rows and spans pair up one to one
        timeout=90,
        http_client=openai.DefaultHttpxClient(event_hooks={"response": [probe.on_response]}),
    )
