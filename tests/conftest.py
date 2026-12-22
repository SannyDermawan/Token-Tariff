import json

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from agent.tracing import init_sentry


class Capture(Transport):
    """Keeps envelopes in memory instead of sending them to Sentry."""

    def __init__(self, options=None):
        super().__init__(options)
        self.envelopes = []

    def capture_envelope(self, envelope):
        self.envelopes.append(envelope)

    def spans(self):
        sentry_sdk.flush()
        out = []
        for e in self.envelopes:
            for i in e.items:
                if i.type == "span":
                    p = i.payload.json if i.payload.json is not None else json.loads(i.payload.get_bytes())
                    out += p["items"] if "items" in p else [p]
        rows = []
        for s in out:
            attrs = {k: (v["value"] if isinstance(v, dict) and "value" in v else v)
                     for k, v in (s.get("attributes") or s.get("data") or {}).items()}
            rows.append({**attrs, "id": s["span_id"], "trace": s["trace_id"], "name": s.get("name"),
                         "status": s.get("status"), "span.op": attrs.get("sentry.op")})
        return rows


@pytest.fixture
def sentry():
    t = Capture()
    init_sentry(transport=t, dsn="https://abc@o1.ingest.us.sentry.io/2")
    yield t
    sentry_sdk.get_client().close()
