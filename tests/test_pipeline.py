"""End to end on a scripted fake provider: agent, Sentry spans, raw probe, verify, summary."""
import json

import pytest

from agent.loket import Quota, run_conversation
from agent.tracing import Probe, make_client
from harness import probe as probe_mod
from harness import run_matrix, summarize, verify
from harness.run_matrix import read_jsonl, seconds
from tasks.build_tasks import load
from tests.fake_groq import USAGE, Fake

MODEL = "openai/gpt-oss-20b"


def scripted(messages):
    """Passes the user's own words to the tool, then reports what the tool said."""
    last = messages[-1]
    if last["role"] == "user":
        cash = "Rp500.000" if "Biaya" in last["content"] else "Rp500,000"
        return "tool", "calc_fee", {"service": "passport_renewal", "options": {"cash": cash}}
    out = json.loads(last["content"])
    return "text", "Done.\nRESULT " + json.dumps({k: out.get(k) for k in ("total_idr", "change_idr")})


@pytest.fixture
def fake():
    f = Fake(scripted)
    yield f
    f.close()


def run(fake, tmp_path, lang="en", **kw):
    p = Probe(tmp_path / "raw_usage.jsonl")
    t = next(t for t in load() if t["id"] == "f01")
    return run_conversation(make_client(p, fake.url, "k"), p, model=MODEL, version="v1", lang=lang, task_id="f01",
                            turns=t["en" if lang == "en" else "id_text"], **kw)


def test_spans_reach_sentry_with_everything_the_prd_asks_for(sentry, fake, tmp_path):
    r = run(fake, tmp_path, "id")
    spans = sentry.spans()
    ops = [s["span.op"] for s in spans]
    assert ops.count("gen_ai.chat") == 2 and ops.count("gen_ai.execute_tool") == 1 and ops.count("gen_ai.invoke_agent") == 1
    assert {s["trace"] for s in spans} == {r["trace_id"]}
    for s in spans:
        assert (s["lang"], s["model"], s["prompt_version"], s["task_id"]) == ("id", MODEL, "v1", "f01")
        assert s["user.id"] == "id-speaker"
        if s["span.op"].startswith("gen_ai."):
            assert s["gen_ai.conversation.id"] == r["conversation_id"]
    chat = next(s for s in spans if s["span.op"] == "gen_ai.chat")
    assert chat["gen_ai.usage.input_tokens"] == USAGE["prompt_tokens"]
    assert chat["gen_ai.usage.output_tokens"] == USAGE["completion_tokens"]
    assert chat["gen_ai.response.model"] == MODEL


def test_failed_tool_is_an_error_span(sentry, tmp_path):
    def script(m):
        return ("tool", "calc_fee", {"service": "passport_renewal", "options": {"cash": "500rb"}}) \
            if m[-1]["role"] == "user" else ("text", "sorry")
    f = Fake(script)
    r = run(f, tmp_path, "id")
    f.close()
    assert r["tool_failures"] == 1
    tool = next(s for s in sentry.spans() if s["span.op"] == "gen_ai.execute_tool")
    assert tool["status"] == "error" and "500rb" in tool["error.message"]


def test_raw_probe_is_independent_and_matches(sentry, fake, tmp_path):
    run(fake, tmp_path)
    raw = read_jsonl(tmp_path / "raw_usage.jsonl")
    assert len(raw) == 2 and raw[0]["usage"] == USAGE and raw[0]["tool_calls"] == ["calc_fee"]
    v = verify.compare(raw, sentry.spans())
    assert v["exact"] == v["calls"] == 2 and not v["differences"]


def test_verify_reports_differences(sentry, fake, tmp_path):
    run(fake, tmp_path)
    raw, spans = read_jsonl(tmp_path / "raw_usage.jsonl"), sentry.spans()
    for s in spans:
        if s["id"] == raw[0]["span_id"]:
            s["gen_ai.usage.output_tokens"] = 1
    v = verify.compare(raw, [s for s in spans if s["id"] != raw[1]["span_id"]])
    assert v["exact"] == 0 and v["found"] == 1
    assert {d["field"] for d in v["differences"]} == {"gen_ai.usage.output_tokens", "span"}


def test_daily_quota_stops_and_minute_limit_waits(sentry, tmp_path, monkeypatch):
    monkeypatch.setattr("agent.loket.time.sleep", lambda s: None)
    n = {"i": 0}

    def script(m):
        n["i"] += 1
        if n["i"] == 1:
            return "status", 429, {"retry-after": "3"}, {"error": {"message": "slow down", "code": "rate_limit_exceeded"}}
        return scripted(m)
    f = Fake(script)
    r = run(f, tmp_path)
    assert r["rate_limited"] == 1 and r["model_calls"] == 2
    f.script = lambda m: ("status", 429, {"retry-after": "4000"}, {"error": {"message": "day", "code": "x"}})
    with pytest.raises(Quota):
        run(f, tmp_path)
    f.close()


def test_matrix_resumes_and_summary_counts(sentry, fake, tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"versions": ["v1"], "models": [MODEL], "repeats": 1}))
    monkeypatch.setattr(run_matrix, "init_sentry", lambda: True)
    monkeypatch.setattr(run_matrix, "load", lambda: [t for t in load() if t["id"] in ("f01", "f04")])
    args = ["--plan", str(plan), "--results", str(tmp_path), "--base-url", fake.url, "--rpm", "100000"]
    run_matrix.main(args + ["--limit", "1"])
    assert len(read_jsonl(tmp_path / "runs.jsonl")) == 1
    run_matrix.main(args)
    run_matrix.main(args)
    runs = read_jsonl(tmp_path / "runs.jsonl")
    assert len(runs) == 4
    s = summarize.summarize(runs, json.loads(plan.read_text()), load())
    assert s["status"] == "partial" and s["runs_done"] == 4 and s["runs_planned"] == 60
    c = s["versions"]["v1"]["overall"]
    assert c["pairs"] == 2 and c["en"]["runs"] == c["id"]["runs"] == 2
    f01 = {r["lang"]: r for r in runs if r["task_id"] == "f01"}
    assert f01["en"]["correct"] and not f01["id"]["correct"]  # Rp500.000 was read as 500, with no tool error
    assert f01["id"]["tool_failures"] == 0 and f01["id"]["misreads"][0]["read_as"] == 500
    assert c["id"]["runs_with_misread"] == 1
    show = s["versions"]["v1"]["showcase"]
    assert show["en"]["question"] and show["id"]["tokens"] == show["en"]["tokens"]


def test_probe_modes(sentry, fake, tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(probe_mod, "init_sentry", lambda: True)
    probe_mod.main(["--n", "1", "--results", str(tmp_path), "--base-url", fake.url, "--rpm", "100000"])
    raw = read_jsonl(tmp_path / "raw_usage.jsonl")
    assert [r["probe_mode"] for r in raw] == list(probe_mod.MODES)
    assert all(r["usage"]["total_tokens"] == USAGE["total_tokens"] for r in raw)
    v = verify.compare(raw, sentry.spans())
    print(json.dumps({k: (g["exact"], g["fields"]) for k, g in v["groups"].items()}, indent=1))
    assert v["groups"]["plain"]["exact"] == 1 and v["groups"]["stream_include_usage"]["exact"] == 1


def test_empty_summary_has_no_numbers():
    s = summarize.summarize([], {"versions": ["v1"], "models": [MODEL], "repeats": 1}, load())
    assert s["status"] == "empty" and s["versions"] == {} and s["runs_done"] == 0


def test_helpers():
    assert seconds("2m59.56s") == pytest.approx(179.56) and seconds("120ms") == pytest.approx(0.12) and seconds("7.66s") == 7.66
    assert verify.parse_dsn("https://k@o12.ingest.us.sentry.io/34") == ("us.sentry.io", "12", "34")
    assert verify.parse_dsn("https://k@o12.ingest.sentry.io/34") == ("sentry.io", "12", "34")


def test_v2_fee_tool_is_flat_and_says_what_it_used():
    import json as j
    from agent.tools import SCHEMAS, ToolError, run_tool
    import pytest as pt
    out, _ = run_tool("calc_fee", j.dumps({"service": "police_record", "copies": 3, "express": False, "cash": "Rp150.000"}), "v2")
    assert out["total_idr"] == 120000 and out["change_idr"] == 30000 and out["used"] == {"copies": 3, "express": False}
    with pt.raises(ToolError):
        run_tool("calc_fee", j.dumps({"service": "police_record", "copies": 3}), "v1")
    assert run_tool("find_slot", j.dumps({"office": "tirtamaya", "date": "Lusa"}), "v2")[0]["date"] == "2027-01-07"
    assert {"copies", "express"} <= set(SCHEMAS["v2"][1]["function"]["parameters"]["required"])


def test_sign_test():
    from harness.summarize import sign_test
    ok, bad = {"correct": True}, {"correct": False}
    r = sign_test([(ok, bad)] * 6 + [(bad, bad)] * 3)
    assert r == {"only_en_wrong": 0, "only_id_wrong": 6, "sign_test_p": 0.0312}


def test_readme_blocks_come_from_the_result_files():
    from harness import readme
    side = {"runs": 4, "wrong": 1, "silent_wrong": 1, "tokens_per_run": 1200.4, "tool_calls": 5, "tool_failures": 0, "misread_calls": 2}
    s = {"status": "partial", "runs_done": 8, "runs_planned": 360, "first_run": "a", "last_run": "b", "versions": {"v1": {"overall": {
        "pairs": 4, "en": side, "id": {**side, "wrong": 3, "silent_wrong": 2}, "tariff": {"tokens_pct": 7.0, "tokens_pct_ci95": [2.0, 9.0]}}}}}
    v = {"calls": 9, "exact": 8, "groups": {"stream": {"calls": 9, "found": 9, "exact": 8, "fields": {"gen_ai.usage.input_tokens": {"match": 8}}}}}
    text = "x\n<!-- results:start -->\nold\n<!-- results:end -->\ny\n"
    out = readme.fill(text, "results", readme.block(s))
    assert "old" not in out and "**3 of 4**" in out and "Preliminary" in out and out.startswith("x\n") and out.endswith("y\n")
    g = readme.glance(s, v)
    assert "The token tariff" in g and "+7.0%" in g and "8 of 9 model calls" in g and "Preliminary" in g
    assert "| Streaming | 9 | 9 | 8 | 0 | 0 | 0 | **8 of 9** |" in readme.verify_block(v)
    assert readme.block({"versions": {}}).startswith("**No runs yet.**")


def test_the_check_table_shows_recorded_runs_only_when_all_slips_are_read():
    from harness import readme
    x = {"runs": 4, "silent_wrong": 2, "silent_caught": 1, "right": 2, "false_alarms": 0, "other_language": 1, "other_language_caught": 1}
    c = {"fresh": x, "fresh_with_set_aside": x, "recorded": {"v1": x}, "waiting": 3, "set_aside": {}}
    assert "**1 of 2** | 0 of 2 | 1 of 1" in readme.check_block(c) and "replayed" not in readme.check_block(c)
    assert "Recorded, v1, replayed" in readme.check_block(c | {"waiting": 0})


def test_before_and_after_uses_the_same_conversations():
    from harness import readme
    say = lambda t: [{"role": "user", "content": "q"}, {"role": "assistant", "content": t}]  # noqa: E731
    en, idn = "The fee is 5 and you will have change for the day", "Biaya yang harus Anda bayar untuk layanan ini adalah 5"
    r = lambda v, t, lang, ok, msg: {"prompt_version": v, "task_id": t, "model": "m", "lang": lang, "repeat": 1, "correct": ok, "messages": say(msg), "input_tokens": 90 if v == "v1" else 110, "output_tokens": 10}  # noqa: E731
    runs = [r("v1", "a", "en", False, en), r("v2", "a", "en", True, idn), r("v1", "a", "id", False, idn), r("v2", "a", "id", True, idn),
            r("v1", "b", "en", False, idn)]  # b has not run in v2, so it must not count
    m = summarize.matched(runs)
    assert m == {"en": {"runs": 1, "wrong": [1, 0], "slips": [0, 1]}, "id": {"runs": 1, "wrong": [1, 0], "slips": [0, 0]},
                 "all": {"runs": 2, "fixed": 2, "broke": 0, "sign_test_p": 0.5, "tokens_per_run": [100, 120], "tokens_pct": 20.0}}
    assert "| Asked in English, answered in Indonesian | 0 | 1 |" in readme.fix_block({"status": "partial", "matched": m})
    assert "| Tokens per conversation | 100 | 120 (+20%) |" in readme.fix_block({"status": "complete", "matched": m})
    assert summarize.matched(runs[:1]) is None
