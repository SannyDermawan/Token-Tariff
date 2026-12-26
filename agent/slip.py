"""The slip check: did the tools get what the user asked for?

A tool that never hears about the 3 copies returns "ok", so nothing in the trace turns red. This check
adds a second pair of eyes. A separate small model call reads only the user's words and fills in an order
slip. It never sees the agent, its tool calls or its answer. Plain code then compares the slip with what the
tools really used. When they differ, the tool span becomes an error in Sentry and an issue is opened.

The rule when in doubt is to stay silent: a value that the slip does not hold, or that code cannot read,
is not compared.
"""
from __future__ import annotations

import json

import openai
import sentry_sdk
import sentry_sdk.ai

from .parsing import PARSERS, ParseError
from .tools import OFFICES, SERVICES
from .words import parse_result, reply_language

READER = "qwen/qwen3.8-27b"  # not one of the models that dropped things in the first run
READER_NAME = "Slip reader"
NAMES = {"en": "English", "id": "Indonesian"}

PROMPT = f"""You read what a user asked a city service office for and fill in an order slip. You do not answer the user. Copy what they said, never guess.

The messages are one conversation, oldest first. Later messages add to earlier ones or change them.

Reply with one JSON object with exactly these fields:
"language": language code of the last message, for example "en" or "id"
"service": the service they need, one of {", ".join(SERVICES)}, or null
"office": the office they name, one of {", ".join(OFFICES)}, or null
"copies": how many copies they ask for, as a number, or null if they do not say
"express": true if they ask for a faster service in any wording, otherwise false
"declared_value": the vehicle value, business capital or monthly salary they give, in their own words, or null
"cash": the money they have or pay with, in their own words, or null
"day": the day of the appointment, in their own words, or null
"from_time": the time from which they can come, in their own words, or null
"wants": what they want to know, a list with any of "documents", "total", "change", "slot\""""


def _read(parse, value):
    if value in (None, ""):
        return None
    try:
        return parse(value)
    except (ParseError, ValueError, TypeError):
        return None


def read_slip(client, texts: list[str], conversation_id: str | None = None, before_call=lambda: None) -> dict | None:
    """The user's words -> slip. None when the reader's answer is not usable, which means no check."""
    before_call()
    with sentry_sdk.isolation_scope():  # its own conversation, so the user's transcript stays clean, in the same trace
        if conversation_id:
            sentry_sdk.ai.set_conversation_id(f"{conversation_id}-slip")
        with sentry_sdk.start_span(name=f"invoke_agent {READER_NAME}", attributes={
            "sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": READER_NAME, "gen_ai.request.model": READER,
        }):
            r = client.chat.completions.create(
                model=READER, temperature=0, max_completion_tokens=400, reasoning_effort="none",
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": PROMPT},
                          {"role": "user", "content": "\n".join(f"{i}. {t}" for i, t in enumerate(texts, 1))}])
    try:
        slip = json.loads(r.choices[0].message.content or "")
    except ValueError:
        return None
    return slip if isinstance(slip, dict) else None


def compare_call(tool: str, raw_args: str, out: dict, parsed: dict, slip: dict | None) -> list[dict]:
    """What the user asked for against what a successful tool call used."""
    if not slip:
        return []
    amount, day, clock = PARSERS["v2"]
    pairs: list[tuple] = []
    if tool in ("get_requirements", "calc_fee"):
        pairs.append(("service", slip.get("service"), out.get("service")))
    if tool == "calc_fee":
        args = json.loads(raw_args or "{}")
        used = args.get("options") if isinstance(args.get("options"), dict) else args
        copies = slip.get("copies")
        pairs += [("copies", copies if isinstance(copies, int) and copies > 0 else None, int(used.get("copies") or 1)),
                  ("express", slip["express"] if isinstance(slip.get("express"), bool) else None, bool(used.get("express")))]
        # money the tool was not given is not a mistake: some models do that subtraction themselves
        for f in ("declared_value", "cash"):
            if f in parsed:
                pairs.append((f, _read(amount, slip.get(f)), parsed[f]))
    if tool == "find_slot":
        d = _read(day, slip.get("day"))
        pairs += [("office", slip.get("office"), out.get("office")), ("date", d.isoformat() if d else None, out.get("date"))]
        if "time" in parsed:
            pairs.append(("time", _read(clock, slip.get("from_time")), parsed["time"]))
    return [{"field": f, "asked": a, "used": u} for f, a, u in pairs if a is not None and a != u]


def compare_answer(reply: str, tool_outputs: list[dict], slip: dict | None) -> list[dict]:
    """What the user asked for and what the tools returned, against the final answer."""
    if not slip:
        return []
    wants, res, out = slip.get("wants") or [], parse_result(reply) or {}, []
    docs = next((o["documents"] for o in reversed(tool_outputs) if "documents" in o), None)
    total = next((o["total_idr"] for o in reversed(tool_outputs) if "total_idr" in o), None)
    need = slip.get("service") if slip.get("service") in SERVICES else slip.get("office")
    if need and wants and not tool_outputs and "?" not in reply:  # asking the user something first is fine, answering from nothing is not
        out.append({"field": "lookup", "asked": need, "used": "no tool result"})
    if "documents" in wants:
        said = res.get("documents") or []
        if not said or (docs is not None and sorted(map(str, said)) != sorted(docs)):
            out.append({"field": "documents", "asked": docs or "the list", "used": said or "none"})
    if "total" in wants and total is not None and res.get("total_idr") != total:
        out.append({"field": "total", "asked": total, "used": res.get("total_idr")})
    said_in, asked_in = reply_language(reply), slip.get("language")
    if said_in and asked_in in NAMES and said_in != asked_in:
        out.append({"field": "language", "asked": NAMES[asked_in], "used": NAMES[said_in]})
    return out


def _show(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    return ", ".join(map(str, v)) if isinstance(v, list) else str(v)


def describe(diffs: list[dict]) -> str:
    return "; ".join(f"{d['field']}: asked {_show(d['asked'])}, got {_show(d['used'])}" for d in diffs)


def mark(span, where: str, diffs: list[dict]) -> None:
    """Turn a silent mistake red: an error on the span, and an issue that alerts can watch."""
    if not diffs:
        return
    text, fields = describe(diffs), sorted(d["field"] for d in diffs)
    span.status = "error"
    span.set_attribute("error.type", "SilentMismatch")
    span.set_attribute("error.message", text)
    span.set_attribute("slip.mismatch", json.dumps(diffs, ensure_ascii=False))
    with sentry_sdk.new_scope() as scope:
        scope.fingerprint = ["silent-mismatch", where, *fields]
        scope.set_tag("mismatch", ",".join(fields))
        scope.set_context("slip check", {"where": where, "difference": text})
        sentry_sdk.capture_message(f"{where} did not get what the user asked for: {', '.join(fields)}", level="error")


class SlipCheck:
    """Hand one to run_conversation(check=...). `known` keeps slips that were already read."""

    def __init__(self, client, before_call=lambda: None, known: dict | None = None):
        self.client, self.before_call, self.known = client, before_call, known if known is not None else {}

    def read(self, texts: list[str], conversation_id: str | None = None) -> dict | None:
        k = tuple(texts)
        if k not in self.known:
            try:
                self.known[k] = read_slip(self.client, texts, conversation_id, self.before_call)
            except openai.APIStatusError as e:
                if isinstance(e, openai.RateLimitError):
                    raise
                return None  # the check is an extra: it must never break the conversation it watches
        return self.known[k]
