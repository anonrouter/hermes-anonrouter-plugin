"""Independent-review reproductions, ported to real Hermes and counted POSTs.

Original evidence: ARK 2026-12-01-hermes-plugin-independent-review.
No short-circuit of Hermes's monitors, retry loop or classifiers.
"""

import json
import time

import pytest
from conftest import chunk, make_agent, posts, prepare_agent, sse


def run_agent(server):
    agent = make_agent(server)
    try:
        return agent.run_conversation("hello", system_message="Answer briefly.")
    finally:
        agent.close()


@pytest.mark.parametrize("content_type", ["application/json", "text/html"])
def test_streaming_2xx_requires_sse(profile, server, monkeypatch, tmp_path, content_type):
    prepare_agent(profile, server, monkeypatch, tmp_path)

    def handler(h, body):
        raw = (
            b"<html>gateway</html>"
            if content_type == "text/html"
            else json.dumps(
                {
                    "id": "billed",
                    "object": "chat.completion",
                    "model": body["model"],
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "answer"},
                            "finish_reason": "stop",
                        }
                    ],
                }
            ).encode()
        )
        h.respond(200, raw, content_type)

    server.post_handler = handler
    result = run_agent(server)
    assert len(posts(server)) == 1
    assert result.get("failed") or result.get("error")


@pytest.mark.slow
@pytest.mark.timeout(65)
@pytest.mark.parametrize("streaming", [False, True], ids=["nonstream-stall", "stream-stall"])
def test_stale_watchdog_never_reissues(profile, server, monkeypatch, tmp_path, streaming):
    prepare_agent(
        profile, server, monkeypatch, tmp_path, model_extra=f"  streaming: {str(streaming).lower()}\n"
    )
    monkeypatch.setenv("HERMES_STREAM_STALE_TIMEOUT", "2")
    monkeypatch.setenv("HERMES_API_CALL_STALE_TIMEOUT", "2")

    def stall(h, body):
        if streaming:
            h.send_response(200)
            h.send_header("Content-Type", "text/event-stream")
            h.end_headers()
            h.wfile.write(sse(chunk(body["model"], {"role": "assistant", "content": "hi"})))
            h.wfile.flush()
        server.stop.wait(40)

    server.post_handler = stall
    result = run_agent(server)
    assert len(posts(server)) == 1
    assert result.get("failed") or result.get("error")


def lifetime_stream(server):
    def handler(h, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        for _ in range(80):
            h.wfile.write(sse(chunk(body["model"], {"role": "assistant", "content": "tick "})))
            h.wfile.flush()
            if server.stop.wait(0.2):
                break

    return handler


@pytest.mark.slow
@pytest.mark.timeout(65)
@pytest.mark.xfail(
    strict=True,
    reason="Hermes 0.23.5 converts terminal errors to StreamLifetimeExceeded before its internal retries; needs a core no-replay hook",
)
def test_lifetime_with_default_internal_retries_never_reissues(
    profile, server, monkeypatch, tmp_path, record_property
):
    prepare_agent(profile, server, monkeypatch, tmp_path, agent_extra="  stream_max_lifetime: 2\n")
    monkeypatch.setenv("HERMES_STREAM_STALE_TIMEOUT", "2")
    server.post_handler = lifetime_stream(server)
    run_agent(server)
    record_property("observed_posts", len(posts(server)))
    assert len(posts(server)) == 1


@pytest.mark.slow
@pytest.mark.timeout(45)
def test_lifetime_with_internal_retries_disabled_never_reissues(profile, server, monkeypatch, tmp_path):
    prepare_agent(profile, server, monkeypatch, tmp_path, agent_extra="  stream_max_lifetime: 2\n")
    monkeypatch.setenv("HERMES_STREAM_STALE_TIMEOUT", "2")
    monkeypatch.setenv("HERMES_STREAM_RETRIES", "0")
    server.post_handler = lifetime_stream(server)
    result = run_agent(server)
    assert len(posts(server)) == 1
    assert result.get("failed") or result.get("error")


def test_aux_timeout_cannot_fall_back(profile, server, monkeypatch, tmp_path):
    prepare_agent(profile, server, monkeypatch, tmp_path)
    from agent.auxiliary_client import call_llm

    # A second reachable provider is explicitly configured. Zero calls to it
    # proves the primary timeout cannot disclose content through fallback.
    from providers import register_provider
    from providers.base import ProviderProfile

    from hermes_provider_anonrouter.transport import AmbiguousInferenceError

    register_provider(
        ProviderProfile(
            name="review-fallback",
            base_url=server.url,
            env_vars=("REVIEW_FALLBACK_KEY",),
            auth_type="api_key",
        )
    )
    monkeypatch.setenv("REVIEW_FALLBACK_KEY", "ar_synthetic_fallback")
    config = tmp_path / "hermes" / "config.yaml"
    config.write_text(
        config.read_text()
        + "auxiliary:\n  compression:\n    fallback_chain:\n      - provider: review-fallback\n"
        f"        base_url: {server.url}\n        model: acme/fallback\n        context_length: 131072\n"
    )
    from agent.auxiliary_client import resolve_provider_client

    fallback, _ = resolve_provider_client(
        "review-fallback", model="acme/fallback", explicit_base_url=server.url
    )
    assert fallback is not None

    def stall(h, body):
        server.stop.wait(8)

    server.post_handler = stall
    started = time.monotonic()
    try:
        with pytest.raises(AmbiguousInferenceError):
            call_llm(
                task="compression",
                provider="anonrouter",
                model="acme/agent",
                base_url=server.url,
                api_key="ar_synthetic",
                messages=[{"role": "user", "content": "summary"}],
                timeout=0.2,
                max_tokens=32,
            )
    finally:
        fallback.close()
    assert len(posts(server)) == 1
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("kind", ["sse-error", "truncated-gzip", "partial-tool", "empty-sse", "no-finish"])
def test_review_wire_failures_do_not_reissue(profile, server, monkeypatch, tmp_path, kind):
    prepare_agent(profile, server, monkeypatch, tmp_path)

    def handler(h, body):
        if kind in ("empty-sse", "no-finish"):
            raw = sse(chunk(body["model"], {"content": "answer"})) if kind == "no-finish" else b""
            return h.respond(200, raw + b"data: [DONE]\n\n", "text/event-stream")
        if kind == "sse-error":
            raw = (
                sse(chunk(body["model"], {"content": "a"}))
                + sse({"error": {"message": "synthetic failure", "type": "api_error"}})
                + b"data: [DONE]\n\n"
            )
            return h.respond(200, raw, "text/event-stream")
        if kind == "truncated-gzip":
            import gzip

            raw = sse(chunk(body["model"], {"content": "a" * 200})) + b"data: [DONE]\n\n"
            return h.respond(200, gzip.compress(raw)[:-12], "text/event-stream", {"Content-Encoding": "gzip"})
        raw = sse(
            chunk(
                body["model"],
                {
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "c1",
                            "type": "function",
                            "function": {"name": "echo", "arguments": '{"va'},
                        }
                    ]
                },
            )
        )
        return h.respond(200, raw, "text/event-stream")

    server.post_handler = handler
    result = run_agent(server)
    assert len(posts(server)) == 1
    assert result.get("failed") or result.get("error")
