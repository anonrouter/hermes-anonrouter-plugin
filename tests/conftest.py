"""Exercise the real Hermes registry in an isolated home, never a stub module."""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
# Run via the Hermes test runner; do not read the owner's Hermes configuration.
os.environ["HERMES_HOME"] = str(ROOT / "evidence" / "test-home")
os.environ["HERMES_TEST_MODE"] = "1"


def model_row(model_id="acme/agent", **changes):
    row = {
        "id": model_id,
        "model_type": "chat",
        "privacy_class": "private",
        "context_window": 131072,
        "max_output_tokens": 8192,
        "capabilities": {
            "streaming": True,
            "tools": True,
            "vision": True,
            "reasoning": {
                "supported": True,
                "can_disable": True,
                "effort_configurable": True,
                "supported_efforts": ["low", "medium", "high"],
            },
        },
    }
    row.update(changes)
    return row


@pytest.fixture
def profile(monkeypatch, tmp_path):
    from hermes_provider_anonrouter.profile import AnonRouterProfile

    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    monkeypatch.delenv("ANONROUTER_BASE_URL", raising=False)
    return AnonRouterProfile()


@pytest.fixture
def server():
    """Local wire server: records synthetic traffic, including deliberately broken SSE."""

    class State:
        requests = []
        catalog = {"data": [model_row()]}
        status = 200
        redirect = None
        done = True
        compressed = False
        split = False
        tool_first = False
        content = "Test answer."
        post_handler = None
        malformed = False

    state = State()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def respond(self, status, body, content_type="application/json", extra=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if state.split and content_type == "text/event-stream":
                for byte in body:
                    self.wfile.write(bytes([byte]))
                    self.wfile.flush()
            else:
                self.wfile.write(body)

        def record(self, body=None):
            state.requests.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "body": body,
                }
            )

        def do_GET(self):
            self.record()
            if state.redirect:
                self.respond(307, b"", extra={"Location": state.redirect})
            else:
                self.respond(state.status, json.dumps(state.catalog).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.record(body)
            if state.malformed:
                return self.respond(200, b"data: not-json\n\n", "text/event-stream")
            if state.post_handler:
                return state.post_handler(self, body)
            if state.redirect:
                return self.respond(307, b"", extra={"Location": state.redirect})
            if state.status != 200:
                return self.respond(
                    state.status, b'{"error":{"message":"Synthetic error","type":"api_error"}}'
                )
            tool = state.tool_first and not any(m["role"] == "tool" for m in body["messages"])
            message = {"role": "assistant", "content": None if tool else state.content}
            if tool:
                message["tool_calls"] = [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "echo", "arguments": '{"value":"ok"}'},
                    }
                ]
            base = {"id": "chatcmpl-test", "created": 1, "model": body["model"]}
            if not body.get("stream"):
                result = dict(
                    base,
                    object="chat.completion",
                    choices=[
                        {"index": 0, "message": message, "finish_reason": "tool_calls" if tool else "stop"}
                    ],
                    usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                )
                return self.respond(200, json.dumps(result).encode())
            if tool:
                message["tool_calls"][0]["index"] = 0
            chunks = [
                dict(
                    base,
                    object="chat.completion.chunk",
                    choices=[{"index": 0, "delta": message, "finish_reason": None}],
                ),
                dict(
                    base,
                    object="chat.completion.chunk",
                    choices=[{"index": 0, "delta": {}, "finish_reason": "tool_calls" if tool else "stop"}],
                ),
                dict(
                    base,
                    object="chat.completion.chunk",
                    choices=[],
                    usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                ),
            ]
            raw = b"".join(b"data: " + json.dumps(c).encode() + b"\r\n\r\n" for c in chunks)
            if state.done:
                raw += b"data: [DONE]\r\n\r\n"
            extra = {}
            if state.compressed:
                import gzip

                raw = gzip.compress(raw)
                extra["Content-Encoding"] = "gzip"
            self.respond(200, raw, "text/event-stream", extra)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{httpd.server_port}/v1"
    try:
        yield state
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
