"""A local stand-in for the Groq API, for tests only. It is scripted, not a model,
and nothing it produces is ever written to results/."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USAGE = {"prompt_tokens": 812, "completion_tokens": 57, "total_tokens": 869, "queue_time": 0.01, "total_time": 0.2,
         "prompt_tokens_details": {"cached_tokens": 128}, "completion_tokens_details": {"reasoning_tokens": 21}}


class Fake:
    """`script(messages) -> ("tool", name, args) | ("text", content) | ("status", code, headers, body)`"""

    def __init__(self, script, headers=None):
        self.script, self.headers, self.requests = script, headers or {}, []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["content-length"])))
                outer.requests.append(req)
                kind, *rest = outer.script(req["messages"])
                if kind == "status":
                    code, hdr, body = rest
                    return self._send(code, "application/json", json.dumps(body), hdr)
                msg = {"role": "assistant", "content": None}
                if kind == "tool":
                    msg["tool_calls"] = [{"id": f"call_{len(outer.requests)}", "type": "function",
                                          "function": {"name": rest[0], "arguments": json.dumps(rest[1])}}]
                else:
                    msg["content"] = rest[0]
                base = {"id": f"chatcmpl-{len(outer.requests)}", "created": 1, "model": req["model"]}
                if not req.get("stream"):
                    return self._send(200, "application/json", json.dumps({
                        **base, "object": "chat.completion", "usage": USAGE,
                        "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}]}))
                delta = dict(msg)
                if delta.get("tool_calls"):
                    delta["tool_calls"][0]["index"] = 0
                chunks = [{**base, "object": "chat.completion.chunk",
                           "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                          {**base, "object": "chat.completion.chunk", "x_groq": {"id": "req", "usage": USAGE},
                           "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}]
                if (req.get("stream_options") or {}).get("include_usage"):
                    chunks.append({**base, "object": "chat.completion.chunk", "choices": [], "usage": USAGE})
                self._send(200, "text/event-stream",
                           "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n")

            def _send(self, code, ctype, body, extra=None):
                b = body.encode()
                self.send_response(code)
                for k, v in {"content-type": ctype, "content-length": str(len(b)), **outer.headers, **(extra or {})}.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(b)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
