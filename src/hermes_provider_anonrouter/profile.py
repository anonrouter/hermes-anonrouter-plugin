"""Provider profile using only Hermes's published plugin API."""

import json
import threading
import time
from collections import OrderedDict
from hashlib import sha256
from inspect import signature
from typing import Any

import httpx
from agent.secret_scope import get_secret
from hermes_constants import get_hermes_home
from openai import OpenAI
from providers.base import ProviderProfile

from .catalog import Model, checked_base_url, parse_catalog
from .transport import AnonRouterClient, classify_api_error, protect_http_client

BASE_URL = "https://api.anonrouter.ai/v1"
MAX_CATALOG_BYTES = 8 * 1024 * 1024


class AnonRouterProfile(ProviderProfile):
    def __init__(self):
        super().__init__(
            name="anonrouter",
            display_name="AnonRouter",
            description="AnonRouter inference through compatibility mode",
            signup_url="https://anonrouter.ai/keys",
            env_vars=("ANONROUTER_API_KEY", "ANONROUTER_BASE_URL"),
            base_url=BASE_URL,
            auth_type="api_key",
            api_mode="chat_completions",
            hostnames=("api.anonrouter.ai",),
            fallback_models=(),
            default_aux_model="",
            default_max_tokens=4096,
            forwards_max_tokens=True,
            supports_vision=False,
            supports_vision_tool_messages=False,
            classify_api_error=classify_api_error,
            strict_client=True,
        )
        self._lock = threading.RLock()
        self._catalogs = OrderedDict()
        self._bindings = {}
        self._active_endpoints = {}

    def _endpoint(self, base_url: str | None = None):
        home = str(get_hermes_home())
        override = get_secret("ANONROUTER_BASE_URL")
        active = self._active_endpoints.get(home)
        # A resolved model.base_url beats an unchanged environment override.
        # A new secret scope/override must not reuse the former endpoint's data.
        bound = active[0] if active and active[1] == override else None
        base = base_url or bound or override or self.base_url
        try:
            return home, checked_base_url(base)
        except (ValueError, TypeError):
            # Metadata is queried while rendering unrelated picker surfaces.
            # Refuse an invalid endpoint without crashing those surfaces.
            return None

    def _models(self, base_url: str | None = None) -> dict[str, Model]:
        endpoint = self._endpoint(base_url)
        with self._lock:
            fingerprint = self._bindings.get(endpoint)
            entry = self._catalogs.get((*endpoint, fingerprint)) if endpoint else None
            # Expiry schedules revalidation at client construction; it does not
            # silently change capabilities or reasoning in an ongoing session.
            return entry[1] if entry else {}

    def _catalog_key(self, base_url, api_key):
        endpoint = self._endpoint(base_url)
        if endpoint is None or not api_key:
            return None
        fingerprint = sha256(api_key.encode()).digest()
        with self._lock:
            self._active_endpoints[endpoint[0]] = (endpoint[1], get_secret("ANONROUTER_BASE_URL"))
            self._bindings[endpoint] = fingerprint
        return (*endpoint, fingerprint)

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
        with httpx.Client(follow_redirects=False) as client:
            return self._fetch_models(client, api_key=api_key, base_url=base_url, timeout=timeout)

    def _fetch_models(self, client, *, api_key, base_url, timeout=8.0):
        key = self._catalog_key(base_url, api_key)
        if key is None:
            return None
        try:
            with client.stream(
                "GET",
                key[1] + "/models",
                timeout=timeout,
                follow_redirects=False,
                headers={
                    "Authorization": "Bearer " + api_key,
                    "Accept": "application/json",
                    "User-Agent": "hermes-anonrouter-plugin/0.1.0",
                },
            ) as response:
                if response.status_code != 200:
                    if response.status_code in (401, 403):
                        with self._lock:
                            self._catalogs.pop(key, None)
                    return None
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > MAX_CATALOG_BYTES:
                        raise ValueError("Model catalog exceeds 8 MiB")
            models = parse_catalog(json.loads(raw))
        except (httpx.HTTPError, OSError, ValueError):
            # Retain last good, credential-specific metadata during outages.
            return None
        with self._lock:
            self._catalogs[key] = (time.monotonic(), models)
            self._catalogs.move_to_end(key)
            while len(self._catalogs) > 64:
                self._catalogs.popitem(last=False)
        return list(models)

    def _warm_catalog(self, client, *, api_key, base_url):
        key = self._catalog_key(base_url, api_key)
        with self._lock:
            entry = self._catalogs.get(key)
            fresh = entry is not None and time.monotonic() - entry[0] < 300
        if not fresh:
            self._fetch_models(client, api_key=api_key, base_url=base_url)

    def invalidate_catalog_cache(self, *, base_url=None):
        endpoint = self._endpoint(base_url)
        if endpoint is not None:
            with self._lock:
                for key in list(self._catalogs):
                    if key[:2] == endpoint:
                        del self._catalogs[key]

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
            return None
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
        base_url = checked_base_url(str(client_kwargs.get("base_url") or self.base_url))
        client_kwargs = {k: v for k, v in client_kwargs.items() if k in signature(OpenAI).parameters}
        client_kwargs["max_retries"] = 0
        client_kwargs["base_url"] = base_url
        supplied = client_kwargs.get("http_client")
        client = (
            supplied
            if supplied is not None
            else httpx.Client(
                timeout=client_kwargs.get("timeout", 120.0),
                follow_redirects=False,
            )
        )
        try:
            # Use the same TLS/proxy policy for metadata and inference. Warming
            # here also covers CLI startup without a prior model-picker visit.
            self._warm_catalog(client, api_key=client_kwargs.get("api_key"), base_url=base_url)
            client_kwargs["http_client"] = protect_http_client(client)
            return AnonRouterClient(**client_kwargs)
        except Exception:
            if supplied is None:
                client.close()
            raise
