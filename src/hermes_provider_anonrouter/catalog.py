"""Parse the authenticated OpenAI-shaped catalog without guessing capabilities."""

import ipaddress
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit


def checked_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    url = urlsplit(value)
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("AnonRouter base URL must be an API root without credentials, query or fragment")
    try:
        loopback = ipaddress.ip_address(url.hostname).is_loopback
    except ValueError:
        loopback = url.hostname == "localhost"
    if url.scheme != "https" and not (url.scheme == "http" and loopback):
        raise ValueError("AnonRouter requires HTTPS, except on loopback test servers")
    # Accessing port also rejects malformed/out-of-range ports before sending a key.
    _ = url.port
    return value


def positive_int(value: Any) -> int | None:
    return value if type(value) is int and value > 0 else None


@dataclass(frozen=True)
class Model:
    id: str
    context: int
    output: int
    vision: bool
    reasoning: bool
    can_disable: bool
    efforts: tuple[str, ...]


def parse_catalog(payload: Any) -> dict[str, Model]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Expected an OpenAI-shaped AnonRouter model catalog")
    result = {}
    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        model_id = row.get("id")
        caps = row.get("capabilities")
        context = positive_int(row.get("context_window"))
        output = positive_int(row.get("max_output_tokens"))
        if (
            not isinstance(model_id, str)
            or not model_id.strip()
            or model_id.startswith("/")
            or model_id in result
            or row.get("model_type") not in ("chat", "text")
            or row.get("privacy_class") not in ("anonymous", "private", "tee")
            or row.get("callable") is False
            or not isinstance(caps, dict)
            or caps.get("tools") is not True
            or caps.get("streaming") is not True
            or caps.get("embeddings") is True
            or context is None
            or context < 64000
            or output is None
        ):
            continue
        reasoning = caps.get("reasoning")
        reasoning = reasoning if isinstance(reasoning, dict) else {}
        supported = reasoning.get("supported") is True
        efforts = reasoning.get("supported_efforts", [])
        efforts = efforts if isinstance(efforts, list) else []
        allowed = ("minimal", "low", "medium", "high", "xhigh", "max")
        result[model_id] = Model(
            model_id,
            context,
            output,
            caps.get("vision") is True,
            supported,
            supported and reasoning.get("can_disable") is True,
            tuple(e for e in allowed if e in efforts)
            if supported and reasoning.get("effort_configurable") is True
            else (),
        )
    return result
