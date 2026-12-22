"""Does Sentry record what the provider sent, in every way of calling it?

Sends the same small question in four modes and logs the raw HTTP usage for each.
Run harness.verify afterwards to compare with what Sentry stored.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import openai
import sentry_sdk
import sentry_sdk.ai

from agent.loket import PROMPTS, model_params
from agent.tools import SCHEMAS
from agent.tracing import Probe, init_sentry, make_client
from harness.run_matrix import ROOT, Pacer, load_env

MODES = {
    "plain": {},
    "stream": {"stream": True},
    "stream_include_usage": {"stream": True, "stream_options": {"include_usage": True}},
    "with_raw_response": {},
}
QUESTIONS = ["What documents do I need to renew my passport?", "Berapa biaya bikin SIM baru?",
             "Say hello in one short sentence.", "Syarat akta kelahiran apa saja?", "How much is a new ID card?"]


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="openai/gpt-oss-20b")
    p.add_argument("--n", type=int, default=5, help="calls per mode")
    p.add_argument("--results", type=Path, default=ROOT / "results")
    p.add_argument("--base-url")
    p.add_argument("--rpm", type=float, default=9.5)
    a = p.parse_args(argv)
    load_env()
    if not init_sentry():
        print("SENTRY_DSN is not set")
        return 2
    probe = Probe(a.results / "raw_usage.jsonl")
    client, pacer = make_client(probe, a.base_url), Pacer(probe, a.rpm)
    for i in range(a.n):
        for mode, extra in MODES.items():
            time.sleep(pacer())
            conv = f"probe-{mode.replace('_', '-')}-{int(time.time() * 1000)}"
            probe.ctx = {"conversation_id": conv, "probe_mode": mode, "model": a.model, "lang": "probe"}
            kw = dict(model=a.model, tools=SCHEMAS["v1"], **model_params(a.model), **extra, messages=[
                {"role": "system", "content": PROMPTS["v1"]}, {"role": "user", "content": QUESTIONS[i % len(QUESTIONS)]}])
            with sentry_sdk.isolation_scope():
                sentry_sdk.new_trace()
                sentry_sdk.set_attributes({"probe_mode": mode, "lang": "probe"})
                sentry_sdk.set_user({"id": "probe"})
                sentry_sdk.ai.set_conversation_id(conv)
                with sentry_sdk.start_span(name=f"probe {mode}", attributes={"sentry.op": "probe"}):
                    try:
                        if mode == "with_raw_response":
                            client.chat.completions.with_raw_response.create(**kw).parse()
                        else:
                            r = client.chat.completions.create(**kw)
                            if extra.get("stream"):
                                for _ in r:
                                    pass
                    except openai.RateLimitError as e:
                        print("quota reached:", e.response.headers.get("retry-after"))
                        sentry_sdk.flush(timeout=15)
                        return 0
            print(mode, (probe.last.get("usage") or {}).get("total_tokens"), "tokens")
    sentry_sdk.flush(timeout=15)
    return 0


if __name__ == "__main__":
    sys.exit(main())
