"""The agent: a plain tool loop on the OpenAI SDK, traced with Sentry.

Model calls are traced by Sentry's OpenAI integration. The agent span and the tool spans
are created here, following Sentry's manual instrumentation guide.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import openai
import sentry_sdk
import sentry_sdk.ai

from .slip import compare_answer, compare_call, mark
from .tools import SCHEMAS, ToolError, run_tool
from .tracing import AGENT_NAME, Probe

PROMPTS = {p.stem: p.read_text(encoding="utf-8").strip() for p in (Path(__file__).parent / "prompts").glob("*.md")}
MAX_CALLS_PER_TURN = 6
SHORT_WAIT_S = 90  # a per-minute limit is waited out, a per-day limit ends the session
USER_ID = {"id": "id-speaker", "en": "en-speaker"}


class Quota(Exception):
    """The provider said stop. The unfinished conversation is thrown away and retried later."""

    def __init__(self, retry_after: float | None):
        super().__init__(f"quota, retry after {retry_after}")
        self.retry_after = retry_after


def model_params(model: str) -> dict:
    p: dict = {"temperature": 0, "max_completion_tokens": 1500}
    if model.startswith("openai/gpt-oss"):
        p["reasoning_effort"] = "low"
    elif model.startswith("qwen/"):
        p["reasoning_effort"] = "none"
    return p


def _wait(seconds: float) -> None:
    """Free-tier pacing gets its own span, so waiting never looks like model latency."""
    if seconds > 0.05:
        with sentry_sdk.start_span(name="wait for free-tier quota", attributes={"sentry.op": "harness.wait"}):
            time.sleep(seconds)


def _call(client, model, messages, tools, stats, before_call):
    while True:
        _wait(before_call() or 0)
        t0 = time.perf_counter()
        try:
            r = client.chat.completions.create(model=model, messages=messages, tools=tools, **model_params(model))
        except openai.RateLimitError as e:
            ra = float(e.response.headers.get("retry-after") or 0) or None
            stats["rate_limited"] += 1
            if ra is None and e.response.headers.get("x-ratelimit-remaining-requests", "0") != "0":
                ra = 20.0  # refused while the daily quota is not used up: a passing limit, so wait and ask again
            if ra is None or ra > SHORT_WAIT_S or stats["rate_limited"] > 5:
                raise Quota(ra) from e
            _wait(ra + 1)
            continue
        except openai.APIStatusError:
            stats["model_calls"] += 1
            stats["model_latency_s"] += time.perf_counter() - t0
            raise
        stats["model_calls"] += 1
        stats["model_latency_s"] += time.perf_counter() - t0
        break
    u = r.usage
    if u:
        stats["input_tokens"] += u.prompt_tokens
        stats["output_tokens"] += u.completion_tokens
        d = getattr(u, "completion_tokens_details", None)
        stats["reasoning_tokens"] += getattr(d, "reasoning_tokens", None) or 0
        d = getattr(u, "prompt_tokens_details", None)
        stats["cached_tokens"] += getattr(d, "cached_tokens", None) or 0
    return r


def _execute(tc, version, stats, log, slip=None):
    name, raw = tc.function.name, tc.function.arguments
    t0 = time.perf_counter()
    entry = {"tool": name, "args": raw, "ok": True}
    with sentry_sdk.start_span(name=f"execute_tool {name}", attributes={
        "sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool",
        "gen_ai.tool.name": name, "gen_ai.agent.name": AGENT_NAME, "gen_ai.tool.call.arguments": raw or "{}",
    }) as span:
        try:
            out, entry["parsed"] = run_tool(name, raw, version)
            if diffs := compare_call(name, raw, out, entry["parsed"], slip):
                entry["mismatch"] = diffs
                mark(span, name, diffs)
        except ToolError as e:
            out = {"error": str(e)}
            entry |= {"ok": False, "error": str(e)}
            stats["tool_failures"] += 1
            span.status = "error"
            span.set_attribute("error.type", "ToolError")
            span.set_attribute("error.message", str(e))
        body = json.dumps(out, ensure_ascii=False)
        span.set_attribute("gen_ai.tool.call.result", body)
    entry["result"] = out
    stats["tool_calls"] += 1
    stats["tool_latency_s"] += time.perf_counter() - t0
    log.append(entry)
    return {"role": "tool", "tool_call_id": tc.id, "content": body}


def run_conversation(client, probe: Probe, *, model: str, version: str, lang: str, task_id: str, turns: list[str],
                     repeat: int = 1, before_call=lambda: None, check=None, tags: dict | None = None,
                     user: str | None = None) -> dict:
    """Run one conversation as one trace and return everything measured on our side.

    `check` is a slip.SlipCheck. With it, every turn is compared with the user's own words and silent
    mistakes are marked as errors in Sentry. The agent itself is never told, so its behaviour stays the same."""
    conv = f"{version}-{task_id}-{lang}-{model.split('/')[-1].replace('.', '-')}-r{repeat}-{uuid.uuid4().hex[:6]}"
    tags = {"lang": lang, "model": model, "prompt_version": version, "task_id": task_id, "repeat": repeat, **(tags or {})}
    probe.ctx = {"conversation_id": conv, **tags}
    stats = dict.fromkeys(("model_calls", "input_tokens", "output_tokens", "reasoning_tokens", "cached_tokens",
                           "tool_calls", "tool_failures", "bad_generations", "rate_limited"), 0) | {
        "model_latency_s": 0.0, "tool_latency_s": 0.0}
    log: list[dict] = []
    slip, answer_mismatch = None, []
    messages = [{"role": "system", "content": PROMPTS[version]}]
    tools, reply, trace_id, status = SCHEMAS[version], "", None, "ok"

    with sentry_sdk.isolation_scope():
        sentry_sdk.new_trace()
        who = user or USER_ID[lang]
        sentry_sdk.set_user({"id": who, "username": who})
        sentry_sdk.set_tags({k: str(v) for k, v in tags.items()})
        sentry_sdk.set_attributes({k: str(v) for k, v in tags.items()})
        sentry_sdk.ai.set_conversation_id(conv)
        with sentry_sdk.start_span(name=f"conversation {task_id} {lang}", attributes={"sentry.op": "conversation"}) as root:
            trace_id = root.trace_id
            for turn, text in enumerate(turns, 1):
                messages.append({"role": "user", "content": text})
                if check:
                    slip = check.read(turns[:turn], conv)
                with sentry_sdk.start_span(name=f"invoke_agent {AGENT_NAME}", attributes={
                    "sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
                    "gen_ai.agent.name": AGENT_NAME, "gen_ai.request.model": model, "turn": turn,
                }) as agent_span:
                    for _ in range(MAX_CALLS_PER_TURN):
                        try:
                            r = _call(client, model, messages, tools, stats, before_call)
                        except openai.BadRequestError as e:
                            code = (e.body or {}).get("code") if isinstance(e.body, dict) else None
                            if code != "tool_use_failed":
                                raise
                            stats["bad_generations"] += 1  # the model wrote a call the provider could not parse
                            log.append({"tool": None, "args": str((e.body or {}).get("failed_generation"))[:500],
                                        "ok": False, "error": "tool_use_failed", "turn": turn})
                            if version != "v1":  # v1 asks again unchanged, which at temperature 0 fails the same way
                                messages.append({"role": "system", "content": "Your last tool call was not valid JSON and "
                                                 "did not run. Write it again with only the arguments you need."})
                            continue
                        msg = r.choices[0].message
                        reply = msg.content or ""
                        entry = {"role": "assistant", "content": reply}
                        if msg.tool_calls:
                            entry["tool_calls"] = [{"id": t.id, "type": "function", "function": {
                                "name": t.function.name, "arguments": t.function.arguments}} for t in msg.tool_calls]
                        messages.append(entry)
                        if not msg.tool_calls:
                            if diffs := compare_answer(reply, [x["result"] for x in log if x["ok"]], slip):
                                answer_mismatch.append({"turn": turn, "diffs": diffs})
                                mark(agent_span, "the answer", diffs)
                            break
                        n = len(log)
                        messages += [_execute(t, version, stats, log, slip) for t in msg.tool_calls]
                        for x in log[n:]:
                            x["turn"] = turn
                    else:
                        status = "max_calls"
                        agent_span.status = "error"
    return {"conversation_id": conv, "trace_id": trace_id, **tags, "turns": len(turns), "status": status,
            **stats, "tool_log": log, "reply": reply, "messages": messages[1:],
            **({"slip": slip, "answer_mismatch": answer_mismatch} if check else {})}
