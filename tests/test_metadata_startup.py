"""Cold/expired/cache endpoint reproductions from the independent review."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import ROOT, make_agent, model_row, posts, prepare_agent


def test_cold_agent_warms_metadata_before_first_inference(profile, server, monkeypatch, tmp_path):
    server.catalog = {"data": [model_row(max_output_tokens=2048)]}
    prepare_agent(profile, server, monkeypatch, tmp_path, warm=False)
    agent = make_agent(server, max_tokens=None, reasoning_config={"enabled": True, "effort": "low"})
    try:
        result = agent.run_conversation("hello", system_message="Answer briefly.")
        assert not result.get("failed")
    finally:
        agent.close()
    assert posts(server)[0]["body"]["reasoning"] == {"effort": "low"}
    assert posts(server)[0]["body"]["max_tokens"] == 2048
    assert server.requests[0]["method"] == "GET"


def test_expired_metadata_remains_available_and_is_revalidated(profile, server, monkeypatch):
    import hermes_provider_anonrouter.profile as module

    server.catalog = {"data": [model_row(max_output_tokens=1024)]}
    profile.fetch_models(api_key="ar_synthetic", base_url=server.url)
    real_monotonic = time.monotonic
    monkeypatch.setattr(module.time, "monotonic", lambda: real_monotonic() + 301)
    assert profile.get_max_tokens("acme/agent") == 1024
    assert profile.build_api_kwargs_extras(reasoning_config={"effort": "low"}, model="acme/agent") == (
        {"reasoning": {"effort": "low"}},
        {},
    )
    before = len(server.requests)
    server.status = 503
    with profile.create_client(api_key="ar_synthetic", base_url=server.url):
        assert len(server.requests) == before + 1
        assert profile.get_max_tokens("acme/agent") == 1024
        assert profile.supported_reasoning_efforts("acme/agent") == ("none", "low", "medium", "high")


def test_configured_endpoint_binds_metadata_without_env(profile, server, monkeypatch):
    monkeypatch.delenv("ANONROUTER_BASE_URL", raising=False)
    server.catalog = {"data": [model_row(max_output_tokens=1024)]}
    with profile.create_client(api_key="ar_synthetic", base_url=server.url):
        assert profile.get_max_tokens("acme/agent") == 1024
        assert profile.get_model_context_length("acme/agent") == 131072
        assert profile.model_capabilities["acme/agent"]["supports_tools"]


def test_config_endpoint_takes_precedence_over_different_env_override(profile, server, monkeypatch):
    monkeypatch.setenv("ANONROUTER_BASE_URL", "https://different.invalid/v1")
    server.catalog = {"data": [model_row(max_output_tokens=1024)]}
    with profile.create_client(api_key="ar_synthetic", base_url=server.url):
        assert profile.get_max_tokens("acme/agent") == 1024
        assert profile.model_capabilities["acme/agent"]["context_window"] == 131072


def test_cold_effort_contract_is_unknown(profile):
    assert profile.supported_reasoning_efforts("acme/agent") is None


def test_expired_catalog_outage_does_not_change_real_agent_requests(profile, server, monkeypatch, tmp_path):
    import hermes_provider_anonrouter.profile as module

    server.catalog = {"data": [model_row(max_output_tokens=1024)]}
    prepare_agent(profile, server, monkeypatch, tmp_path)

    def turn():
        agent = make_agent(server, max_tokens=None, reasoning_config={"effort": "low"})
        try:
            result = agent.run_conversation("hello", system_message="Answer briefly.")
            assert not result.get("failed")
        finally:
            agent.close()

    turn()
    real_monotonic = time.monotonic
    monkeypatch.setattr(module.time, "monotonic", lambda: real_monotonic() + 301)
    server.catalog_status = 503
    turn()
    assert len(posts(server)) == 2
    for request in posts(server):
        assert request["body"]["max_tokens"] == 1024
        assert request["body"]["reasoning"] == {"effort": "low"}


def test_invalid_override_does_not_crash_metadata_surfaces(profile, monkeypatch):
    from agent.models_dev import _provider_model_capabilities
    from providers import register_provider

    register_provider(profile)
    monkeypatch.setenv("ANONROUTER_BASE_URL", "http://untrusted.invalid/v1")
    assert profile.model_capabilities == {}
    assert profile.get_max_tokens("x") == 4096
    assert profile.get_model_context_length("x") is None
    assert profile.fetch_models(api_key="ar_synthetic") is None
    profile.invalidate_catalog_cache()
    _provider_model_capabilities("anonrouter", "x")
    with pytest.raises(ValueError):
        profile.create_client(api_key="ar_synthetic", base_url="http://untrusted.invalid/v1")


def test_metadata_from_one_credential_is_not_reused_after_key_rotation(profile, server):
    profile.fetch_models(api_key="ar_first_synthetic", base_url=server.url)
    assert profile.model_capabilities
    server.status = 500
    assert profile.fetch_models(api_key="ar_second_synthetic", base_url=server.url) is None
    assert profile.model_capabilities == {}


@pytest.mark.timeout(100)
def test_real_cli_cold_configured_endpoint_reasoning_and_output_cap(server, tmp_path):
    """No picker visit, source-path injection, or direct AIAgent construction in child."""
    import providers

    home = tmp_path / "cli-home"
    shutil.copytree(
        ROOT / "src/hermes_provider_anonrouter",
        home / "plugins/anonrouter",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    server.catalog = {"data": [model_row(max_output_tokens=2048)]}
    (home / "config.yaml").write_text(
        "plugins:\n  enabled: [anonrouter]\nmodel:\n  provider: anonrouter\n  default: acme/agent\n"
        f"  base_url: {server.url}\n  context_length: 131072\n  streaming: false\n"
        "agent:\n  reasoning_effort: low\n  max_turns: 1\n"
        "compression:\n  enabled: false\nmemory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
    )
    core = Path(providers.__file__).resolve().parents[1]
    env = dict(os.environ, HERMES_HOME=str(home), ANONROUTER_API_KEY="ar_synthetic", PYTHONPATH=str(core))
    env.pop("ANONROUTER_BASE_URL", None)
    result = subprocess.run(
        [sys.executable, "-m", "hermes_cli.main", "chat", "-q", "Say hello briefly"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, (result.stdout + result.stderr)[-4000:]
    assert len(posts(server)) == 1, (result.stdout + result.stderr)[-4000:]
    body = posts(server)[0]["body"]
    assert body["max_tokens"] == 2048
    assert body["reasoning"] == {"effort": "low"}
    assert body["model"] == "acme/agent"
