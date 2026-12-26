"""One conversation as a list of steps that a person can read. The live demo and its recordings share it."""
from __future__ import annotations


def steps(rows: list[dict], log: list[dict], reader: str) -> list[dict]:
    """rows: model calls in order, with request_model, usage, seconds, status and the tools they called."""
    left, out = list(log), []
    for r in rows:
        usage = r.get("usage") or {}
        step = {"kind": "reader" if r.get("request_model") == reader else "model", "ms": round((r.get("seconds") or 0) * 1000),
                "tokens": usage.get("total_tokens")}
        if r.get("status") != 200:
            if r.get("error") != "tool_use_failed":
                continue  # a passing rate limit, asked again
            step["error"] = "The tool call was not valid JSON"
            if left and left[0]["tool"] is None:
                left.pop(0)
        out.append(step)
        for _ in r.get("tool_calls") or []:
            if left:
                e = left.pop(0)
                out.append({"kind": "tool", "name": e["tool"], "args": e["args"], "ok": e["ok"], "error": e.get("error"),
                            "result": e.get("result"), "mismatch": e.get("mismatch", [])})
    return out


def story(run: dict, rows: list[dict], reader: str) -> dict:
    wrong = [d for a in run.get("answer_mismatch", []) for d in a["diffs"]]
    s = steps(rows, run["tool_log"], reader)
    return {"model": run["model"].split("/")[-1], "version": run["prompt_version"], "steps": s, "reply": run["reply"].split("RESULT")[0].strip("*` \n"),
            "slip": run.get("slip"), "answer_mismatch": wrong, "red": bool(wrong or any(x.get("mismatch") for x in s)),
            "finished": run["status"] == "ok", "trace_id": run["trace_id"],
            "tokens": sum(x.get("tokens") or 0 for x in s), "ms": sum(x.get("ms") or 0 for x in s)}
