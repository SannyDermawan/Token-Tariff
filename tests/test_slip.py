"""The slip check: silent mistakes turn red, everything else stays as it was."""
import json

import pytest

from agent.loket import run_conversation
from agent.slip import PROMPT, SlipCheck, compare_answer, compare_call, describe, read_slip
from agent.tools import run_tool
from agent.tracing import Probe, make_client
from harness import slips
from tasks.build_tasks import FRESH, FRESH_OUT, build, load
from tests.fake_groq import Fake

SLIP = {"language": "id", "service": "police_record", "office": None, "copies": 3, "express": False, "declared_value": None,
        "cash": "Rp150.000", "day": None, "from_time": None, "wants": ["total", "change"]}
ASK = "Saya butuh SKCK 3 rangkap. Saya bawa Rp150.000. Totalnya berapa dan kembaliannya berapa?"
ANSWER = 'Total biaya yang harus Anda bayar adalah Rp40.000 dan kembalian Anda Rp110.000.\nRESULT {"total_idr": 40000, "change_idr": 110000}'


def call(tool, args, slip, version="v1"):
    raw = json.dumps(args)
    out, parsed = run_tool(tool, raw, version)
    return [(d["field"], d["asked"], d["used"]) for d in compare_call(tool, raw, out, parsed, slip)]


def test_a_dropped_option_is_found():
    assert call("calc_fee", {"service": "police_record", "options": {"cash": "150000"}}, SLIP) == [("copies", 3, 1)]
    assert call("calc_fee", {"service": "police_record", "options": {"copies": 3, "cash": "150000"}}, SLIP) == []
    assert call("calc_fee", {"service": "police_record", "copies": 3, "express": True}, SLIP, "v2") == [("express", False, True)]
    assert call("calc_fee", {"service": "police_record", "options": {"copies": 3}}, SLIP) == []  # it can subtract the cash itself
    assert call("calc_fee", {"service": "police_record", "options": {"copies": 3, "cash": "15000"}}, SLIP) == [("cash", 150000, 15000)]


@pytest.mark.parametrize("words,ok", [("lusa", "2027-01-07"), ("the day after tomorrow", "2027-01-07"), ("Senin depan", "2027-01-11"),
                                      ("next Monday", "2027-01-11"), ("5 Maret 2027", "2027-03-05")])
def test_a_wrong_day_is_found_in_both_languages(words, ok):
    slip = {"day": words, "office": "sagara"}
    assert call("find_slot", {"office": "sagara", "date": ok}, slip) == []
    assert call("find_slot", {"office": "sagara", "date": "2027-01-05"}, slip) == [("date", ok, "2027-01-05")]


def test_when_in_doubt_it_stays_silent():
    args = {"service": "police_record", "options": {"cash": "150000"}}
    for slip in (None, {}, {"copies": None}, {"copies": "a few"}, {"cash": "some money"}):
        assert call("calc_fee", args, slip) == []
    assert call("find_slot", {"office": "sagara", "date": "2027-01-05"}, {"day": "sometime soon"}) == []


def test_the_answer_is_compared_with_the_tools_and_the_language():
    docs = [{"documents": ["id_card", "photo"]}]
    say = lambda docs: 'Here is what you need to bring to the office for your visit.\nRESULT ' + json.dumps({"documents": docs})  # noqa: E731
    want = {"language": "en", "wants": ["documents"]}
    assert compare_answer(say(["photo", "id_card"]), docs, want) == []
    assert [d["field"] for d in compare_answer(say([]), docs, want)] == ["documents"]
    assert [d["field"] for d in compare_answer(say(["photo"]), docs, want)] == ["documents"]
    assert [d["field"] for d in compare_answer(ANSWER, [{"total_idr": 40000}], SLIP | {"language": "en"})] == ["language"]
    assert [d["field"] for d in compare_answer(ANSWER, [{"total_idr": 50000}], SLIP)] == ["total"]
    assert describe([{"field": "express", "asked": True, "used": False}]) == "express: asked yes, got no"


def test_an_answer_that_never_looked_anything_up_is_red():
    sorry = "Maaf, saya tidak dapat menemukan layanan SKCK dalam daftar layanan yang tersedia."
    assert [d["field"] for d in compare_answer(sorry, [], SLIP)] == ["lookup"]
    assert compare_answer("Berapa nilai kendaraan Anda?", [], SLIP) == []  # it asks first
    assert compare_answer("Hello! How can I help you today?", [], {"language": "en", "service": None, "wants": []}) == []


def script(copies=None, slip=SLIP):
    def f(m):
        if m[0]["content"] == PROMPT:
            return "text", json.dumps(slip) if isinstance(slip, dict) else slip
        if m[-1]["role"] == "user":
            return "tool", "calc_fee", {"service": "police_record", "options": {"cash": "150000"} | ({"copies": copies} if copies else {})}
        total = json.loads(m[-1]["content"])["total_idr"]
        return "text", ANSWER.replace("40000", str(total))
    return f


def go(tmp_path, s):
    f = Fake(s)
    p = Probe(tmp_path / "raw.jsonl")
    c = make_client(p, f.url, "k")
    r = run_conversation(c, p, model="openai/gpt-oss-20b", version="v1", lang="id", task_id="f07", turns=[ASK], check=SlipCheck(c))
    f.close()
    return r, f


def test_a_silent_mistake_turns_red_and_opens_an_issue(sentry, tmp_path):
    r, fake = go(tmp_path, script())
    assert r["tool_failures"] == 0  # the tool itself is fine with it
    tool = next(s for s in sentry.spans() if s["span.op"] == "gen_ai.execute_tool")
    assert tool["status"] == "error" and tool["error.message"] == "copies: asked 3, got 1"
    assert tool["error.type"] == "SilentMismatch"
    assert len({s["trace"] for s in sentry.spans()}) == 1
    convs = {s["gen_ai.agent.name"]: s["gen_ai.conversation.id"] for s in sentry.spans() if s["span.op"] == "gen_ai.invoke_agent"}
    assert convs == {"Loket": r["conversation_id"], "Slip reader": r["conversation_id"] + "-slip"}
    issues = [i.payload.json for e in sentry.envelopes for i in e.items if i.type == "event"]
    assert [i["message"] for i in issues] == ["calc_fee did not get what the user asked for: copies"]
    assert issues[0]["contexts"]["trace"]["span_id"] == tool["id"]  # the issue hangs on the call that made the mistake
    # the agent is never told, so what it does stays what it was
    assert all("asked" not in json.dumps(q["messages"][1:]) for q in fake.requests if q["messages"][0]["content"] != PROMPT)


def test_a_right_call_stays_green(sentry, tmp_path):
    r, _ = go(tmp_path, script(copies=3))
    assert "mismatch" not in r["tool_log"][0] and not r["answer_mismatch"]
    assert all(s["status"] != "error" for s in sentry.spans())


def test_a_reader_that_fails_never_breaks_the_conversation(sentry, tmp_path):
    r, _ = go(tmp_path, script(slip="not json"))
    assert r["status"] == "ok" and r["slip"] is None and "mismatch" not in r["tool_log"][0]


def test_the_reader_sees_only_the_users_words(tmp_path):
    f = Fake(script())
    read_slip(make_client(Probe(), f.url, "k"), [ASK, "Yang kilat ya"])
    f.close()
    assert [m["content"] for m in f.requests[0]["messages"]] == [PROMPT, f"1. {ASK}\n2. Yang kilat ya"]


def test_new_tasks_are_new():
    assert load(FRESH_OUT) == build(FRESH)
    old = {x for t in load() for x in t["en"] + t["id_text"]}
    assert not old & {x for t in load(FRESH_OUT) for x in t["en"] + t["id_text"]}


def test_score_counts_catches_and_false_alarms():
    row = lambda i, ok, diffs, other=False: {"id": i, "correct": ok, "silent": True, "other_language": other, "diffs": diffs}  # noqa: E731
    c, lang = {"field": "copies"}, {"field": "language"}
    s = slips.score([row("a", False, [c]), row("b", False, []), row("c", True, []), row("d", True, [c]), row("e", True, [lang], True)])
    assert (s["silent_wrong"], s["silent_caught"], s["missed"]) == (2, 1, ["b"])
    assert (s["right"], s["false_alarms"], s["other_language"], s["other_language_caught"]) == (3, 1, 1, 1)


def test_marked_spans_are_counted_per_trace():
    from harness.red import compare
    fresh = [{"trace_id": "a", "tool_log": [{"mismatch": [1]}, {}], "answer_mismatch": [{}]}, {"trace_id": "b", "tool_log": [{}], "answer_mismatch": []}]
    spans = [{"trace": "a", "span.status": "internal_error"}, {"trace": "a", "span.status": "ok"}, {"trace": "z", "span.status": "internal_error"}]
    r = compare(fresh, spans)
    assert (r["conversations"], r["spans"], r["found_red"], r["other_traces"]) == (1, 2, 1, 1)
