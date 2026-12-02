"""HTTPX policy and Hermes socket-introspection behavior."""

import ssl

import httpx
import pytest
from conftest import chunk, posts, sse

from hermes_provider_anonrouter.transport import IncompleteInferenceError, classify_api_error


def test_supplied_client_retains_tls_keepalive_proxy_mounts_and_hooks(profile, server, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    context = ssl.create_default_context()
    observed = []
    supplied = httpx.Client(
        verify=context,
        timeout=3,
        limits=httpx.Limits(max_connections=3),
        event_hooks={"response": [lambda response: observed.append(response.status_code)]},
    )
    transport, mounts = supplied._transport, dict(supplied._mounts)
    assert any(t is not None for t in mounts.values()), "test must configure a real proxy mount"
    with profile.create_client(api_key="ar_synthetic", base_url=server.url, http_client=supplied) as client:
        assert client._client is supplied
        assert supplied._transport is transport
        assert supplied._mounts == mounts
        assert supplied._transport._pool._ssl_context is context
        assert supplied._transport._pool._max_connections == 3
        assert supplied.timeout.read == 3
        result = client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "hi"}]
        )
        assert result.choices[0].message.content == "Test answer."
    assert observed == [200, 200]
    assert supplied.is_closed


def test_new_client_honors_environment_proxy_mounts(profile, server, monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with profile.create_client(api_key="ar_synthetic", base_url=server.url) as client:
        assert any(t is not None for t in client._client._mounts.values())


def test_socket_is_visible_to_hermes_and_can_be_aborted(profile, server):
    from agent.agent_runtime_helpers import _socket_from_response, force_close_tcp_sockets

    def stall(h, body):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        h.wfile.write(sse(chunk(body["model"], {"role": "assistant", "content": "hi"})))
        h.wfile.flush()
        server.stop.wait(8)

    server.post_handler = stall
    with profile.create_client(api_key="ar_synthetic", base_url=server.url, timeout=2) as client:
        stream = client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "hi"}], stream=True
        )
        assert next(stream).choices
        assert _socket_from_response(stream.response) is not None
        assert force_close_tcp_sockets(client) == 1
        with pytest.raises(IncompleteInferenceError):
            list(stream)
        stream.close()
    assert len(posts(server)) == 1


@pytest.mark.parametrize(
    "error", [TimeoutError("watchdog"), RuntimeError("unknown failure"), ValueError("parse")]
)
def test_non_http_errors_are_terminal(error):
    verdict = classify_api_error(error)
    assert verdict["retryable"] is False
    assert verdict["should_fallback"] is False


@pytest.mark.parametrize("status", [400, 401, 402, 403, 404, 429])
def test_plain_4xx_keeps_hermes_handling(status):
    assert classify_api_error(Exception(), status_code=status) is None
