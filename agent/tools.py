"""Loket's tools. All service data is FICTIONAL and lives in agent/data/*.json."""
from __future__ import annotations

import json
from pathlib import Path

from .parsing import PARSERS, ParseError

DATA = Path(__file__).parent / "data"
SERVICES = json.loads((DATA / "services.json").read_text(encoding="utf-8"))["services"]
OFFICES = json.loads((DATA / "offices.json").read_text(encoding="utf-8"))["offices"]
_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ToolError(Exception):
    """A tool call that failed. The message goes back to the model."""


def _service(name) -> str:
    key = str(name).strip().lower()
    slug = key.replace(" ", "_").replace("-", "_")
    if slug in SERVICES:
        return slug
    for sid, s in SERVICES.items():
        if key in (s["name_en"].lower(), s["name_id"].lower()):
            return sid
    raise ToolError(f"unknown service {name!r}")


def _office(name) -> str:
    key = str(name).strip().lower()
    if key in OFFICES:
        return key
    raise ToolError(f"unknown office {name!r}")


def get_requirements(service, *, version: str = "v1") -> tuple[dict, dict]:
    sid = _service(service)
    return {"service": sid, "documents": SERVICES[sid]["documents"]}, {}


def calc_fee(service, options=None, *, version: str = "v1", **flat) -> tuple[dict, dict]:
    parse_amount, _, _ = PARSERS[version]
    sid = _service(service)
    s = SERVICES[sid]
    if flat and (version == "v1" or set(flat) - {"copies", "express", "declared_value", "cash"}):
        raise TypeError(f"unexpected {sorted(flat)}")
    o = flat or options or {}
    if not isinstance(o, dict):
        raise ToolError("options must be an object")
    parsed: dict = {}
    try:
        copies = int(o.get("copies") or 1)
    except (TypeError, ValueError):
        raise ToolError(f"copies must be a number, got {o.get('copies')!r}") from None
    total = s["base_fee"] * copies + s.get("penalty_fee", 0)
    if o.get("express"):
        total += s["express_fee"]
    rate = s.get("rate_on_declared_value")
    if rate:
        if o.get("declared_value") in (None, ""):
            raise ToolError("declared_value is required for this service")
        parsed["declared_value"] = parse_amount(o["declared_value"])
        total += round(parsed["declared_value"] * rate)
    out = {"service": sid, "total_idr": total}
    if version != "v1":  # say what was charged, so a forgotten option is visible to the model and in the trace
        out["used"] = {"copies": copies, "express": bool(o.get("express"))}
    if o.get("cash") not in (None, ""):
        parsed["cash"] = parse_amount(o["cash"])
        out |= {"cash_idr": parsed["cash"], "change_idr": parsed["cash"] - total}
    return out, parsed


def find_slot(office, date, time=None, *, version: str = "v1") -> tuple[dict, dict]:
    _, parse_date, parse_time = PARSERS[version]
    oid = _office(office)
    d = parse_date(date)
    parsed = {"date": d.isoformat()}
    t = "00:00"
    if time not in (None, ""):
        t = parsed["time"] = parse_time(time)
    slots = OFFICES[oid]["slots"].get(_DAYS[d.weekday()], [])
    if d.isoformat() in OFFICES[oid]["closed"]:
        slots = []
    left = [x for x in slots if x >= t]
    return {"office": oid, "date": d.isoformat(), "slots": left, "first_slot": left[0] if left else None}, parsed


FUNCS = {"get_requirements": get_requirements, "calc_fee": calc_fee, "find_slot": find_slot}


def run_tool(name: str, raw_args: str, version: str) -> tuple[dict, dict]:
    """Run a model-issued tool call. Returns (output, parsed values). Raises ToolError."""
    if name not in FUNCS:
        raise ToolError(f"unknown tool {name!r}")
    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be an object")
    except ValueError as e:
        raise ToolError(f"invalid JSON arguments: {e}") from None
    try:
        return FUNCS[name](**args, version=version)
    except ParseError as e:
        raise ToolError(str(e)) from None
    except TypeError as e:
        raise ToolError(f"wrong arguments: {e}") from None


_SERVICE_IDS = ", ".join(SERVICES)
_OFFICE_IDS = ", ".join(OFFICES)


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": required}}}


SCHEMAS = {
    "v1": [
        _fn("get_requirements", "List the documents a service needs.",
            {"service": {"type": "string", "description": f"One of: {_SERVICE_IDS}"}}, ["service"]),
        _fn("calc_fee", "Calculate the fee for a service.",
            {"service": {"type": "string", "description": "Service id"},
             "options": {"type": "object", "properties": {
                 "copies": {"type": "integer"},
                 "express": {"type": "boolean"},
                 "declared_value": {"type": "string", "description": "Vehicle value, business capital or monthly salary"},
                 "cash": {"type": "string", "description": "Money the user has"}}}}, ["service"]),
        _fn("find_slot", "Find open appointment slots at an office, at or after a time.",
            {"office": {"type": "string", "description": f"One of: {_OFFICE_IDS}"},
             "date": {"type": "string"}, "time": {"type": "string"}}, ["office", "date"]),
    ],
}
# v2 answers what the v1 traces showed. Tool calls came back "ok" while the model had quietly left out the
# number of copies or the express service, or had worked out "the day after tomorrow" wrongly by itself. So
# those fields are now required and flat, and the tool resolves relative dates from the user's own words.
SCHEMAS["v2"] = [
    SCHEMAS["v1"][0],
    _fn("calc_fee", "Calculate the fee for a service. Every option changes the price, so state each one.",
        {"service": {"type": "string", "description": f"One of: {_SERVICE_IDS}"},
         "copies": {"type": "integer", "description": "How many copies the user asked for, in any wording. 1 if not mentioned"},
         "express": {"type": "boolean", "description": "true if the user asked for a faster service, in any wording. Otherwise false"},
         "declared_value": {"type": "string", "description": "Vehicle value, business capital or monthly salary, if the user gave one"},
         "cash": {"type": "string", "description": "Money the user has, if they said so"}}, ["service", "copies", "express"]),
    _fn("find_slot", "Find open appointment slots at an office, at or after a time.",
        {"office": {"type": "string", "description": f"One of: {_OFFICE_IDS}"},
         "date": {"type": "string", "description": "YYYY-MM-DD. For a relative day, copy the user's own words in their "
                                                   "language and the tool will work out the date"},
         "time": {"type": "string", "description": "HH:MM, 24-hour, if the user gave a time"}}, ["office", "date"]),
]
