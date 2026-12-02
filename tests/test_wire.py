import json

import httpx
import pytest
from agent.transports.chat_completions import ChatCompletionsTransport
from openai import APIStatusError

from hermes_provider_anonrouter.transport import (
    AmbiguousInferenceError,
    IncompleteInferenceError,
    classify_api_error,
)


def make_client(profile, server):
    return profile.create_client(
        api_key="ar_synthetic", base_url=server.url, timeout=2.0, max_retries=9, auxiliary_chain=True
    )


def test_nonstreaming_round_trip_and_no_ticket_header(profile, server):
    with make_client(profile, server) as client:
        response = client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "hello"}]
        )
        assert response.choices[0].message.content == "Test answer."
        assert client.max_retries == 0
    assert server.requests[-1]["authorization"] == "Bearer ar_synthetic"


@pytest.mark.parametrize("compressed,split", [(False, False), (False, True), (True, False)])
def test_streaming_requires_settlement_with_fragmented_and_compressed_wire(
    profile, server, compressed, split
):
    server.compressed, server.split = compressed, split
    with make_client(profile, server) as client:
        with client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "hello"}], stream=True
        ) as stream:
            chunks = list(stream)
    assert chunks[0].choices[0].delta.content == "Test answer."
    assert chunks[-1].usage.total_tokens == 12


def test_finish_reason_without_done_is_incomplete_and_not_retried(profile, server):
    server.done = False
    with make_client(profile, server) as client:
        with pytest.raises(IncompleteInferenceError, match="settlement"):
            list(
                client.chat.completions.create(
                    model="acme/agent", messages=[{"role": "user", "content": "hello"}], stream=True
                )
            )
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1


@pytest.mark.parametrize("status", [401, 402, 429])
def test_sdk_does_not_retry_error_responses(profile, server, status):
    server.status = status
    with make_client(profile, server) as client:
        with pytest.raises(APIStatusError) as error:
            client.chat.completions.create(
                model="acme/agent", messages=[{"role": "user", "content": "hello"}]
            )
    assert error.value.status_code == status
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1


@pytest.mark.parametrize("status", [408, 409, 500, 503])
def test_ambiguous_sdk_errors_are_terminal_for_the_entire_hermes_stack(profile, server, status):
    server.status = status
    with make_client(profile, server) as client:
        with pytest.raises(AmbiguousInferenceError, match="uncertain"):
            client.chat.completions.create(
                model="acme/agent", messages=[{"role": "user", "content": "hello"}]
            )
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1


def test_inference_redirect_is_not_followed(profile, server):
    server.redirect = server.url + "/stolen"
    with make_client(profile, server) as client:
        with pytest.raises(APIStatusError):
            client.chat.completions.create(
                model="acme/agent", messages=[{"role": "user", "content": "hello"}]
            )
    assert len([r for r in server.requests if r["method"] == "POST"]) == 1


def test_stream_can_be_cancelled_and_client_reused(profile, server):
    with make_client(profile, server) as client:
        stream = client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "hello"}], stream=True
        )
        assert next(stream).choices
        stream.close()
        assert client.chat.completions.create(
            model="acme/agent", messages=[{"role": "user", "content": "next"}]
        ).choices
    assert len([r for r in server.requests if r["method"] == "POST"]) == 2


def test_real_hermes_transport_two_turn_tool_loop(profile, server, monkeypatch):
    monkeypatch.setenv("ANONROUTER_BASE_URL", server.url)
    profile.fetch_models(api_key="ar_synthetic", base_url=server.url)
    server.tool_first = True
    messages = [{"role": "user", "content": "Echo ok using the tool."}]
    tools = [
        {
            "type": "function",
            "function": {
                "name": "echo",
                "description": "Echo a value",
                "parameters": {
                    "type": "object",
                    "properties": {"value": {"type": "string"}},
                    "required": ["value"],
                },
            },
        }
    ]
    transport = ChatCompletionsTransport()
    params = dict(
        provider_profile=profile,
        base_url=server.url,
        max_tokens=512,
        reasoning_config={"effort": "low"},
        supports_reasoning=True,
    )
    with make_client(profile, server) as client:
        kwargs = transport.build_kwargs("acme/agent", messages, tools, **params)
        first = client.chat.completions.create(**kwargs)
        call = first.choices[0].message.tool_calls[0]
        assert json.loads(call.function.arguments) == {"value": "ok"}
        messages.extend(
            [
                first.choices[0].message.model_dump(exclude_none=True),
                {"role": "tool", "tool_call_id": call.id, "content": "ok"},
            ]
        )
        second = client.chat.completions.create(
            **transport.build_kwargs("acme/agent", messages, tools, **params)
        )
        assert second.choices[0].message.content == "Test answer."
    assert len([r for r in server.requests if r["method"] == "POST"]) == 2
    assert server.requests[-1]["body"]["reasoning"] == {"effort": "low"}
    assert server.requests[-1]["body"]["messages"][-1]["role"] == "tool"


@pytest.mark.parametrize("status", [408, 409, 500, 502, 503])
def test_ambiguous_statuses_stop_hermes_retries(status):
    result = classify_api_error(Exception(), status_code=status)
    assert result["retryable"] is False
    assert result["should_fallback"] is False


def test_ambiguous_network_failure_stops_hermes_retries():
    result = classify_api_error(httpx.ReadTimeout("synthetic"))
    assert result["retryable"] is False
    assert classify_api_error(Exception(), status_code=429) is None


def test_invalid_endpoint_cannot_fall_back_to_unprotected_client(profile):
    assert profile.strict_client is True
    with pytest.raises(ValueError):
        profile.create_client(api_key="ar_synthetic", base_url="http://untrusted.example/v1")
