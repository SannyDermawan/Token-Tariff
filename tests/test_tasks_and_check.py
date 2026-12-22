from collections import Counter

from harness.check import check, misreads, parse_result, retries
from tasks.build_tasks import build, load


def test_tasks_file_matches_the_builder():
    assert load() == build()


def test_thirty_balanced_pairs():
    rows = load()
    assert len(rows) == 30 and len({r["id"] for r in rows}) == 30
    assert Counter(r["category"] for r in rows) == {"documents": 8, "fees": 10, "schedule": 7, "multi_turn": 5}
    for r in rows:
        assert len(r["en"]) == len(r["id_text"])
        assert (3 <= len(r["en"]) <= 5) == (r["category"] == "multi_turn")
        assert r["key"]


def test_both_sides_of_a_pair_use_the_same_form():
    import re
    forms = {"date_digits": r"\d+/\d+/\d{4}", "rp_digits": r"Rp[\d.,]+", "short_thousands": r"\d(k|rb)\b",
             "millions": r"\d (million|juta)\b", "words": r"(hundred|ratus) ", "half": r"(half a million|setengah juta)"}
    for r in load():
        en, idn = " ".join(r["en"]), " ".join(r["id_text"])
        for name, rx in forms.items():
            assert len(re.findall(rx, en)) == len(re.findall(rx, idn)), (r["id"], name)
        for d, m, _ in re.findall(r"(\d+)/(\d+)/(\d{4})", idn):
            assert int(d) > 12 and int(m) <= 12, r["id"]
        for m, d, _ in re.findall(r"(\d+)/(\d+)/(\d{4})", en):
            assert int(d) > 12 and int(m) <= 12, r["id"]


KEY = {"total_idr": 875000, "change_idr": -525000}


def test_result_line():
    assert parse_result('Hi\nRESULT {"total_idr": 5}') == {"total_idr": 5}
    assert parse_result('**RESULT** `{"total_idr": 5}`') == {"total_idr": 5}
    assert parse_result('RESULT {"a": 1}\n...\nRESULT {"a": 2}') == {"a": 2}
    assert parse_result("no result here") is None
    assert parse_result("RESULT {broken") is None


def test_check():
    assert check('RESULT {"total_idr": 875000, "change_idr": -525000}', KEY)["correct"]
    c = check('RESULT {"total_idr": 875000, "change_idr": 525000}', KEY)
    assert not c["correct"] and c["wrong_fields"] == ["change_idr"]
    assert not check('RESULT {"total_idr": "875.000", "change_idr": -525000}', KEY)["correct"]
    assert check("875000", KEY) == {"correct": False, "format_ok": False, "wrong_fields": ["change_idr", "total_idr"]}
    docs = {"documents": ["a", "b"]}
    assert check('RESULT {"documents": ["b", "a"]}', docs)["correct"]
    assert not check('RESULT {"documents": ["a", "b", "c"]}', docs)["correct"]


def test_misreads_and_retries():
    log = [{"tool": "calc_fee", "ok": False, "turn": 1, "args": "", "parsed": {}},
           {"tool": "calc_fee", "ok": True, "turn": 1, "args": "", "parsed": {"cash": 350}},
           {"tool": "calc_fee", "ok": True, "turn": 2, "args": "", "parsed": {"cash": 350000}}]
    assert retries(log) == 1
    assert [m["read_as"] for m in misreads(log, {"cash": 350000})] == [350]


def test_reply_language():
    from harness.check import reply_language, wrong_language_replies
    en, idn = "You will need the following documents to renew your passport", "Untuk memperpanjang paspor, Anda perlu menyiapkan dokumen berikut"
    assert reply_language(en) == "en" and reply_language(idn) == "id"
    assert reply_language('RESULT {"date": ""}') is None
    msgs = [{"role": "user", "content": en}, {"role": "assistant", "content": "", "tool_calls": [1]}, {"role": "assistant", "content": idn}]
    assert wrong_language_replies(msgs, "en") == 1 and wrong_language_replies(msgs, "id") == 0


def test_task_texts_are_recognised_as_their_own_language():
    from harness.check import reply_language
    from tasks.build_tasks import load
    for t in load():
        assert reply_language(" ".join(t["en"])) in ("en", None)
        assert reply_language(" ".join(t["id_text"])) in ("id", None)
