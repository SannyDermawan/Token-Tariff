"""The live demo's endpoint: the real agent behind a small, shared budget."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from api import ask as live
from tests.fake_groq import Fake
from tests.test_slip import ASK, script


@pytest.fixture
def site(sentry, monkeypatch):
    s = ThreadingHTTPServer(("127.0.0.1", 0), live.handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setitem(live._sentry, "on", True)
    for x in (live._visits, live._all, live._left):
        x.clear()

    def post(question, ip="1.1.1.1", **body):
        req = urllib.request.Request(f"http://127.0.0.1:{s.server_port}/api/ask", json.dumps({"question": question, **body}).encode(),
                                     {"content-type": "application/json", "x-real-ip": ip})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)
    yield post
    s.shutdown()


@pytest.fixture
def groq(monkeypatch):
    made = []

    def start(s):
        f = Fake(s)
        made.append(f)
        monkeypatch.setenv("GROQ_BASE_URL", f.url)
        return f
    yield start
    [f.close() for f in made]


def test_a_visitor_sees_the_steps_and_the_red_one(site, groq, sentry):
    groq(script())
    code, r = site(ASK)
    assert code == 200 and r["live"] and r["red"]
    assert [s["kind"] for s in r["steps"]] == ["reader", "model", "tool", "model"]
    assert r["steps"][2]["mismatch"] == [{"field": "copies", "asked": 3, "used": 1}]
    assert "RESULT" not in r["reply"] and r["trace_id"]
    assert {s["user.id"] for s in sentry.spans()} == {"visitor"}


def test_a_right_answer_is_green(site, groq):
    groq(script(copies=3))
    assert site(ASK)[1]["red"] is False


def test_limits(site, groq):
    f = groq(script(copies=3))
    assert site("hi")[0] == 400 and site("x" * 301)[0] == 400 and not f.requests
    assert [site(ASK)[0] for _ in range(live.PER_VISITOR)] == [200] * live.PER_VISITOR
    assert site(ASK) == (429, {"error": "visitor_limit"})
    assert site(ASK, ip="2.2.2.2")[0] == 200  # one visitor's limit is not the next one's


def test_when_the_quota_is_gone_it_says_so(site, groq):
    f = groq(lambda m: ("status", 429, {"retry-after": "3000"}, {"error": {"message": "daily limit", "code": "rate_limit_exceeded"}}))
    code, r = site(ASK)
    assert code == 503 and r["error"] == "quota" and len(f.requests) == len(live.MODELS)


def test_without_keys_nothing_is_sent(site, groq, monkeypatch):
    f = groq(script())
    monkeypatch.delenv("GROQ_API_KEY")
    assert site(ASK) == (503, {"error": "not_ready"}) and not f.requests
