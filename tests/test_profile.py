import concurrent.futures

import pytest
from agent.secret_scope import reset_secret_scope, set_secret_scope
from conftest import model_row


def load(profile, server, monkeypatch):
    monkeypatch.setenv("ANONROUTER_BASE_URL", server.url)
    assert profile.fetch_models(api_key="ar_synthetic", base_url=server.url) == ["acme/agent"]


def test_live_catalog_metadata_and_output_cap(profile, server, monkeypatch):
    load(profile, server, monkeypatch)
    assert profile.get_model_context_length("acme/agent") == 131072
    assert profile.live_context_length("acme/agent", base_url=server.url) == 131072
    assert profile.get_max_tokens("acme/agent") == 4096
    assert profile.model_capabilities["acme/agent"]["supports_tools"] is True
    assert profile.model_capabilities["acme/agent"]["supports_vision"] is True
    assert server.requests[0]["authorization"] == "Bearer ar_synthetic"
    assert server.requests[0]["path"] == "/v1/models"


def test_small_output_cap_and_refresh(profile, server, monkeypatch):
    server.catalog = {"data": [model_row(max_output_tokens=1024)]}
    load(profile, server, monkeypatch)
    assert profile.get_max_tokens("acme/agent") == 1024
    profile.invalidate_catalog_cache(base_url=server.url)
    assert profile.model_capabilities == {}


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failure_clears_credential_specific_metadata(profile, server, monkeypatch, status):
    load(profile, server, monkeypatch)
    server.status = status
    assert profile.fetch_models(api_key="ar_synthetic", base_url=server.url) is None
    assert profile.model_capabilities == {}
    assert profile.fallback_models == ()


@pytest.mark.parametrize("status", [429, 500])
def test_transient_catalog_failure_preserves_last_good_metadata(profile, server, monkeypatch, status):
    load(profile, server, monkeypatch)
    server.status = status
    assert profile.fetch_models(api_key="ar_synthetic", base_url=server.url) is None
    assert profile.model_capabilities["acme/agent"]["context_window"] == 131072


def test_missing_key_never_sends_catalog_request(profile, server):
    assert profile.fetch_models(base_url=server.url) is None
    assert not server.requests


def test_catalog_redirect_does_not_forward_key(profile, server):
    server.redirect = server.url + "/stolen"
    assert profile.fetch_models(api_key="ar_synthetic", base_url=server.url) is None
    assert len(server.requests) == 1


def test_profile_scopes_do_not_share_catalog_metadata(profile, server, monkeypatch):
    load(profile, server, monkeypatch)
    token = set_secret_scope({"ANONROUTER_BASE_URL": "https://different.invalid/v1"})
    try:
        assert profile.model_capabilities == {}
    finally:
        reset_secret_scope(token)
    assert "acme/agent" in profile.model_capabilities


def test_hot_path_metadata_never_fetches(profile, server, monkeypatch):
    load(profile, server, monkeypatch)
    count = len(server.requests)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        assert (
            list(pool.map(lambda _: profile.get_model_context_length("acme/agent"), range(32)))
            == [131072] * 32
        )
    assert len(server.requests) == count


@pytest.mark.parametrize(
    "config,expected",
    [
        (None, {}),
        ({"enabled": False}, {"reasoning": {"enabled": False}}),
        ({"effort": "none"}, {"reasoning": {"enabled": False}}),
        ({"effort": "high"}, {"reasoning": {"effort": "high"}}),
        ({"effort": "xhigh"}, {}),
        ({"enabled": True}, {}),
    ],
)
def test_reasoning_only_sends_catalog_supported_controls(profile, server, monkeypatch, config, expected):
    load(profile, server, monkeypatch)
    assert profile.build_api_kwargs_extras(
        reasoning_config=config, model="acme/agent", base_url=server.url
    ) == (expected, {})
    assert profile.supported_reasoning_efforts("acme/agent") == ("none", "low", "medium", "high")


def test_fixed_reasoning_and_unknown_models_omit_controls(profile, server, monkeypatch):
    server.catalog["data"][0]["capabilities"]["reasoning"] = {"supported": True, "always_on": True}
    load(profile, server, monkeypatch)
    assert profile.supported_reasoning_efforts("acme/agent") == ()
    for name in ("acme/agent", "unknown"):
        assert profile.build_api_kwargs_extras(
            reasoning_config={"enabled": False}, model=name, base_url=server.url
        ) == ({}, {})
