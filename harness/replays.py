"""site/src/replays.json: recorded runs that the live demo plays when the free quota is used up.

They come from results/ and go through the same check and the same steps as a live run. Nothing is made up.
"""
import json

from agent.slip import READER, compare_answer, compare_call
from agent.story import story
from agent.tools import run_tool
from harness.run_matrix import ROOT, read_jsonl
from tasks.build_tasks import load

SHOWN = [(t, lang) for t in ("s03", "f07", "f10") for lang in ("en", "id")]
MODEL = "openai/gpt-oss-20b"


def main() -> int:
    res = ROOT / "results"
    slips = {tuple(r["texts"]): r["slip"] for r in read_jsonl(res / "check" / "slips.jsonl")}
    secs = {s["id"]: s["span.duration"] / 1000 for s in read_jsonl(res / "sentry_spans.jsonl")}
    raw: dict = {}
    for u in read_jsonl(res / "raw_usage.jsonl"):
        raw.setdefault(u["conversation_id"], []).append(u | {"seconds": secs.get(u["span_id"])})
    tasks, out = {t["id"]: t for t in load()}, []
    for r in read_jsonl(res / "runs.jsonl"):
        t = tasks[r["task_id"]]
        if (r["task_id"], r["lang"]) not in SHOWN or r["model"] != MODEL:
            continue
        q = (t["en"] if r["lang"] == "en" else t["id_text"])[0]
        slip = slips.get((q,))
        if slip is None:
            print(f"no slip yet for {r['conversation_id']}")
            continue
        outputs = []
        for e in r["tool_log"]:
            if e["ok"]:
                e["result"], parsed = run_tool(e["tool"], e["args"], r["prompt_version"])
                outputs.append(e["result"])
                e["mismatch"] = compare_call(e["tool"], e["args"], e["result"], parsed, slip)
        diffs = compare_answer(r["reply"], outputs, slip)
        run = r | {"slip": slip, "answer_mismatch": [{"turn": 1, "diffs": diffs}] if diffs else []}
        rows = [{"request_model": READER, "status": 200}, *raw[r["conversation_id"]]]
        out.append({"live": False, "question": q, **story(run, rows, READER)})
    (ROOT / "site" / "src" / "replays.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(out), [(x["question"][:30], x["version"], x["red"]) for x in out])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
