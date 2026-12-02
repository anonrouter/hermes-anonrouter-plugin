"""Exercise the real Hermes registry in an isolated home, never a stub module."""

import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
# Run via the Hermes test runner; do not read the owner's Hermes configuration.
_collection_home = tempfile.TemporaryDirectory(prefix="hermes-plugin-collection-")
os.environ["HERMES_HOME"] = _collection_home.name
os.environ["HERMES_TEST_MODE"] = "1"


@pytest.fixture(autouse=True)
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    monkeypatch.delenv("ANONROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ANONROUTER_BASE_URL", raising=False)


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


def posts(server):
    return [r for r in server.requests if r["method"] == "POST"]


def sse(obj):
    return b"data: " + json.dumps(obj).encode() + b"\n\n"


def chunk(model, delta, finish=None):
    return {
        "id": "chatcmpl-review",
        "created": 1,
        "model": model,
        "object": "chat.completion.chunk",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }


def prepare_agent(profile, server, monkeypatch, tmp_path, *, warm=True, model_extra="", agent_extra=""):
    from providers import register_provider

    monkeypatch.setenv("ANONROUTER_BASE_URL", server.url)
    monkeypatch.setenv("ANONROUTER_API_KEY", "ar_synthetic")
    home = tmp_path / "hermes"
    home.mkdir(exist_ok=True)
    (home / "config.yaml").write_text(
        "model:\n  provider: anonrouter\n  default: acme/agent\n  context_length: 131072\n"
        + model_extra
        + "agent:\n  max_turns: 3\n"
        + agent_extra
        + "compression:\n  enabled: false\nmemory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
    )
    if warm:
        profile.fetch_models(api_key="ar_synthetic", base_url=server.url)
    register_provider(profile)


def make_agent(server, **kwargs):
    from run_agent import AIAgent

    options = dict(
        provider="anonrouter",
        api_mode="chat_completions",
        model="acme/agent",
        base_url=server.url,
        api_key="ar_synthetic",
        max_iterations=2,
        enabled_toolsets=[],
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=True,
        skip_background_review=True,
        save_trajectories=False,
        max_tokens=256,
    )
    options.update(kwargs)
    return AIAgent(**options)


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
        catalog_status = None
        redirect = None
        done = True
        compressed = False
        split = False
        tool_first = False
        content = "Test answer."
        post_handler = None
        malformed = False

    state = State()
    state.stop = threading.Event()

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
                self.respond(
                    state.status if state.catalog_status is None else state.catalog_status,
                    json.dumps(state.catalog).encode(),
                )

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.record(body)
            if state.malformed:
                return self.respond(200, b"data: not-json\n\n", "text/event-stream")
            if state.post_handler:
                try:
                    return state.post_handler(self, body)
                except OSError:
                    return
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
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    state.url = f"http://127.0.0.1:{httpd.server_port}/v1"
    try:
        yield state
    finally:
        state.stop.set()
        httpd.shutdown()
        httpd.server_close()
        thread.join(5)
