"""Real AIAgent and auxiliary-client integration, talking only to loopback."""

import json

import pytest
from providers import register_provider


def prepare(profile, server, monkeypatch, tmp_path):
    monkeypatch.setenv("ANONROUTER_BASE_URL", server.url)
    monkeypatch.setenv("ANONROUTER_API_KEY", "ar_synthetic")
    home = tmp_path / "hermes"
    home.mkdir(exist_ok=True)
    (home / "config.yaml").write_text(
        "model:\n  provider: anonrouter\n  default: acme/agent\n"
        "  context_length: 131072\n"
        "agent:\n  max_turns: 3\n"
        "compression:\n  enabled: false\n"
        "memory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
    )
    profile.fetch_models(api_key="ar_synthetic", base_url=server.url)
    register_provider(profile)


@pytest.mark.parametrize("streaming", [False, True])
def test_aiagent_executes_tool_and_returns_final_answer(profile, server, monkeypatch, tmp_path, streaming):
    prepare(profile, server, monkeypatch, tmp_path)
    config = tmp_path / "hermes" / "config.yaml"
    config.write_text(
        config.read_text().replace(
            "  context_length: 131072\n",
            f"  context_length: 131072\n  streaming: {str(streaming).lower()}\n",
        )
    )
    from run_agent import AIAgent
    from tools.registry import registry

    executed = []

    def echo(args, **kwargs):
        executed.append(args["value"])
        return json.dumps({"value": args["value"]})

    registry.register(
        name="echo",
        toolset="anonrouter_test",
        schema={
            "name": "echo",
            "description": "Echo a test value",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "string"}},
                "required": ["value"],
            },
        },
        handler=echo,
        check_fn=lambda: True,
    )
    server.tool_first = True
    deltas = []
    agent = AIAgent(
        provider="anonrouter",
        api_mode="chat_completions",
        model="acme/agent",
        base_url=server.url,
        api_key="ar_synthetic",
        max_iterations=3,
        enabled_toolsets=["anonrouter_test"],
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=True,
        skip_background_review=True,
        save_trajectories=False,
        max_tokens=512,
        stream_delta_callback=deltas.append if streaming else None,
    )
    try:
        result = agent.run_conversation(
            "Echo ok with the echo tool, then answer.", system_message="Use echo once."
        )
        assert result.get("final_response") == "Test answer.", result
        assert executed == ["ok"]
        posts = [r for r in server.requests if r["method"] == "POST"]
        assert len(posts) == 2
        assert bool(posts[0]["body"].get("stream")) is streaming
        assert any(m["role"] == "tool" for m in posts[-1]["body"]["messages"])
        assert agent.client.max_retries == 0
    finally:
        agent.close()


@pytest.mark.parametrize("status", [500, 503])
def test_aiagent_does_not_repeat_ambiguous_paid_failure(profile, server, monkeypatch, tmp_path, status):
    prepare(profile, server, monkeypatch, tmp_path)
    from run_agent import AIAgent

    server.status = status
    agent = AIAgent(
        provider="anonrouter",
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
    try:
        result = agent.run_conversation("hello", system_message="Answer briefly.")
        assert result.get("error") or result.get("api_error"), result
        assert len([r for r in server.requests if r["method"] == "POST"]) == 1
    finally:
        agent.close()


def test_real_auxiliary_resolver_uses_protected_client(profile, server, monkeypatch, tmp_path):
    prepare(profile, server, monkeypatch, tmp_path)
    from agent.auxiliary_client import call_llm

    result = call_llm(
        task="compression",
        provider="anonrouter",
        model="acme/agent",
        base_url=server.url,
        api_key="ar_synthetic",
        messages=[{"role": "user", "content": "Summarize this."}],
        max_tokens=64,
        timeout=2,
    )
    assert result.choices[0].message.content == "Test answer."
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1
    assert server.requests[-1]["body"].get("max_tokens") == 64


@pytest.mark.parametrize("tool_first", [False, True])
def test_aiagent_does_not_execute_unsettled_tool_or_reissue_truncated_stream(
    profile, server, monkeypatch, tmp_path, tool_first
):
    prepare(profile, server, monkeypatch, tmp_path)
    from run_agent import AIAgent

    server.done = False
    server.tool_first = tool_first
    agent = AIAgent(
        provider="anonrouter",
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
    try:
        result = agent.run_conversation("hello", system_message="Answer briefly.")
        assert result.get("error") or result.get("api_error"), result
        assert len([r for r in server.requests if r["method"] == "POST"]) == 1
    finally:
        agent.close()


def test_auxiliary_ambiguous_failure_is_not_replayed(profile, server, monkeypatch, tmp_path):
    prepare(profile, server, monkeypatch, tmp_path)
    from agent.auxiliary_client import call_llm

    from hermes_provider_anonrouter.transport import AmbiguousInferenceError

    server.status = 503
    with pytest.raises(AmbiguousInferenceError):
        call_llm(
            task="compression",
            provider="anonrouter",
            model="acme/agent",
            base_url=server.url,
            api_key="ar_synthetic",
            messages=[{"role": "user", "content": "Summarize."}],
            max_tokens=64,
            timeout=2,
        )
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1


def test_aiagent_does_not_replay_after_server_drops_the_request(profile, server, monkeypatch, tmp_path):
    prepare(profile, server, monkeypatch, tmp_path)
    import socket

    from run_agent import AIAgent

    def drop(handler, body):
        handler.close_connection = True
        handler.connection.shutdown(socket.SHUT_RDWR)
        handler.connection.close()

    server.post_handler = drop
    agent = AIAgent(
        provider="anonrouter",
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
    try:
        result = agent.run_conversation("hello", system_message="Answer briefly.")
        assert result.get("error") or result.get("api_error"), result
        assert len([r for r in server.requests if r["method"] == "POST"]) == 1
    finally:
        agent.close()


def test_aiagent_does_not_replay_malformed_sse(profile, server, monkeypatch, tmp_path):
    prepare(profile, server, monkeypatch, tmp_path)
    from run_agent import AIAgent

    server.malformed = True
    agent = AIAgent(
        provider="anonrouter",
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
    try:
        result = agent.run_conversation("hello", system_message="Answer briefly.")
        assert result.get("error") or result.get("api_error"), result
        assert len([r for r in server.requests if r["method"] == "POST"]) == 1
    finally:
        agent.close()


def test_auxiliary_streaming_uses_protected_protocol(profile, server, monkeypatch, tmp_path):
    prepare(profile, server, monkeypatch, tmp_path)
    from agent.auxiliary_client import call_llm

    from hermes_provider_anonrouter.transport import IncompleteInferenceError

    stream = call_llm(
        task="compression",
        provider="anonrouter",
        model="acme/agent",
        base_url=server.url,
        api_key="ar_synthetic",
        messages=[{"role": "user", "content": "Summarize."}],
        max_tokens=64,
        timeout=2,
        stream=True,
    )
    try:
        assert list(stream)[0].choices[0].delta.content == "Test answer."
    finally:
        stream.close()
    server.malformed = True
    stream = call_llm(
        task="compression",
        provider="anonrouter",
        model="acme/agent",
        base_url=server.url,
        api_key="ar_synthetic",
        messages=[{"role": "user", "content": "Summarize."}],
        max_tokens=64,
        timeout=2,
        stream=True,
    )
    try:
        with pytest.raises(IncompleteInferenceError):
            list(stream)
    finally:
        stream.close()
    assert len([r for r in server.requests if r["method"] == "POST"]) == 2
