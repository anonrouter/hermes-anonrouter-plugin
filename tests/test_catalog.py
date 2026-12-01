import copy

import pytest
from conftest import model_row

from hermes_provider_anonrouter.catalog import checked_base_url, parse_catalog


def test_catalog_uses_attested_capabilities():
    models = parse_catalog({"data": [model_row()]})
    model = models["acme/agent"]
    assert (model.context, model.output, model.vision, model.reasoning) == (131072, 8192, True, True)
    assert model.efforts == ("low", "medium", "high")


@pytest.mark.parametrize(
    "changes",
    [
        {"model_type": "embedding"},
        {"privacy_class": "e2ee"},
        {"callable": False},
        {"context_window": 32000},
        {"context_window": True},
        {"max_output_tokens": 0},
        {"max_output_tokens": None},
        {"id": "/auto"},
        {"id": ""},
        {"capabilities": None},
        {"capabilities": {"tools": True, "streaming": False}},
        {"capabilities": {"tools": False, "streaming": True}},
        {"capabilities": {"tools": "true", "streaming": True}},
    ],
)
def test_ineligible_models_are_excluded(changes):
    assert parse_catalog({"data": [model_row(**changes)]}) == {}


def test_duplicates_and_malformed_rows_do_not_invent_models():
    row = model_row()
    assert list(parse_catalog({"data": [None, [], "bad", row, copy.deepcopy(row)]})) == ["acme/agent"]
    with pytest.raises(ValueError):
        parse_catalog({"models": [row]})


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/v1",
        "http://127.evil.example/v1",
        "ftp://localhost/v1",
        "https://user:pass@example.com/v1",
        "https://example.com/v1?key=test",
        "https://example.com/v1#test",
        "https://example.com:99999/v1",
        "file:///v1",
    ],
)
def test_unsafe_base_urls_are_rejected(url):
    with pytest.raises(ValueError):
        checked_base_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://api.anonrouter.ai/v1",
        "http://127.0.0.1:9000/v1",
        "http://[::1]:9000/v1",
        "http://localhost:9000/v1",
    ],
)
def test_secure_or_loopback_base_urls_are_accepted(url):
    assert checked_base_url(url + "/") == url
