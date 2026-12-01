"""Provider profile using only Hermes's published plugin API."""

import json
import threading
import time
import urllib.request
from collections import OrderedDict
from inspect import signature
from typing import Any

import httpx
from agent.secret_scope import get_secret
from hermes_constants import get_hermes_home
from openai import OpenAI
from providers.base import ProviderProfile

from .catalog import Model, checked_base_url, parse_catalog
from .transport import AnonRouterClient, AnonRouterTransport, classify_api_error

BASE_URL = "https://api.anonrouter.ai/v1"
MAX_CATALOG_BYTES = 8 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AnonRouterProfile(ProviderProfile):
    def __init__(self):
        super().__init__(
            name="anonrouter",
            display_name="AnonRouter",
            description="Private model routing through OpenAI-compatible access",
            signup_url="https://anonrouter.ai/keys",
            env_vars=("ANONROUTER_API_KEY", "ANONROUTER_BASE_URL"),
            base_url=BASE_URL,
            auth_type="api_key",
            api_mode="chat_completions",
            hostnames=("api.anonrouter.ai",),
            fallback_models=(),
            default_aux_model="",
            default_max_tokens=4096,
            supports_vision=False,
            supports_vision_tool_messages=False,
            classify_api_error=classify_api_error,
            strict_client=True,
        )
        self._lock = threading.RLock()
        self._catalogs = OrderedDict()

    def _key(self, base_url: str | None = None):
        base = base_url or get_secret("ANONROUTER_BASE_URL") or self.base_url
        return str(get_hermes_home()), checked_base_url(base)

    def _models(self, base_url: str | None = None) -> dict[str, Model]:
        with self._lock:
            entry = self._catalogs.get(self._key(base_url))
            return entry[1] if entry and time.monotonic() - entry[0] < 300 else {}

    @property
    def model_capabilities(self):
        return {
            m.id: {
                "context_window": m.context,
                "supports_tools": True,
                "supports_vision": m.vision,
                "supports_reasoning": m.reasoning,
            }
            for m in self._models().values()
        }

    @model_capabilities.setter
    def model_capabilities(self, value):
        # ProviderProfile's dataclass initializer assigns the default field.
        pass

    def fetch_models(self, *, api_key=None, base_url=None, timeout=8.0):
        key = self._key(base_url)
        try:
            if not api_key:
                return None
            request = urllib.request.Request(
                key[1] + "/models",
                headers={
                    "Authorization": "Bearer " + api_key,
                    "Accept": "application/json",
                    "User-Agent": "hermes-anonrouter-plugin/0.1.0",
                },
            )
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=timeout) as response:
                raw = response.read(MAX_CATALOG_BYTES + 1)
            if len(raw) > MAX_CATALOG_BYTES:
                raise ValueError("Model catalog exceeds 8 MiB")
            models = parse_catalog(json.loads(raw))
        except (OSError, ValueError):
            with self._lock:
                self._catalogs.pop(key, None)
            return None
        with self._lock:
            self._catalogs[key] = (time.monotonic(), models)
            self._catalogs.move_to_end(key)
            while len(self._catalogs) > 64:
                self._catalogs.popitem(last=False)
        return list(models)

    def invalidate_catalog_cache(self, *, base_url=None):
        with self._lock:
            self._catalogs.pop(self._key(base_url), None)

    def get_model_context_length(self, model):
        row = self._models().get(model)
        return row.context if row else None

    def live_context_length(self, model, *, api_key="", base_url=""):
        row = self._models(base_url).get(model)
        if row is None and api_key:
            self.fetch_models(api_key=api_key, base_url=base_url)
            row = self._models(base_url).get(model)
        return row.context if row else None

    def get_max_tokens(self, model):
        row = self._models().get(model)
        return min(4096, row.output) if row else 4096

    def supported_reasoning_efforts(self, model):
        row = self._models().get(model)
        if row is None:
            return ()
        return (("none",) if row.can_disable else ()) + row.efforts

    def build_api_kwargs_extras(self, *, reasoning_config=None, **context: Any):
        if not reasoning_config:
            return {}, {}
        row = self._models(context.get("base_url")).get(context.get("model"))
        if row is None or not row.reasoning:
            return {}, {}
        if reasoning_config.get("enabled") is False:
            return ({"reasoning": {"enabled": False}}, {}) if row.can_disable else ({}, {})
        effort = reasoning_config.get("effort")
        if effort == "none":
            return ({"reasoning": {"enabled": False}}, {}) if row.can_disable else ({}, {})
        if effort in row.efforts:
            return {"reasoning": {"effort": effort}}, {}
        # Omit an unsupported control rather than escalating the reasoning budget.
        return {}, {}

    def build_client_kwargs_extras(self, **context):
        return {"max_retries": 0}

    def create_client(self, **client_kwargs):
        checked_base_url(str(client_kwargs.get("base_url") or self.base_url))
        client_kwargs = {k: v for k, v in client_kwargs.items() if k in signature(OpenAI).parameters}
        client_kwargs["max_retries"] = 0
        # Own the HTTP client so redirects, retries and settlement checks apply
        # equally to the agent and its auxiliary requests.
        timeout = client_kwargs.get("timeout", 120.0)
        client_kwargs["http_client"] = httpx.Client(
            transport=AnonRouterTransport(),
            timeout=timeout,
            follow_redirects=False,
        )
        return AnonRouterClient(**client_kwargs)
