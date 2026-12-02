"""HTTPX policy wrapper preserving the caller's pools, TLS and proxy transports."""

import json

import httpx
from openai import APIError, APIStatusError, OpenAI, Stream


class AmbiguousInferenceError(RuntimeError):
    """A generation may have been billed; Hermes must not repeat it automatically."""


class IncompleteInferenceError(AmbiguousInferenceError):
    """Inference ended without AnonRouter's settled SSE [DONE] event."""


class ProtectedStream:
    """The public stream protocol, with terminal handling of SDK parse failures."""

    def __init__(self, stream):
        self.stream = stream
        self.response = stream.response
        self._iterator = self._chunks()

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._iterator)

    def _chunks(self):
        finished = False
        try:
            for chunk in self.stream:
                finished = finished or any(choice.finish_reason for choice in (chunk.choices or []))
                yield chunk
        except (APIError, httpx.TransportError, ValueError):
            pass
        else:
            if finished:
                return
        raise IncompleteInferenceError(
            "AnonRouter could not validate the inference result; inspect usage before trying again"
        )

    def close(self):
        self.stream.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()


class SettledStream(httpx.SyncByteStream):
    def __init__(self, response: httpx.Response):
        self.response = response
        # Hermes's watchdog walks this chain to shut down the attempt's socket.
        self._stream = response.stream

    def __iter__(self):
        try:
            yield from self._chunks()
        except httpx.TransportError:
            pass
        else:
            return
        raise IncompleteInferenceError(
            "AnonRouter did not receive its billing settlement marker ([DONE]); inspect usage before trying again"
        )

    def _chunks(self):
        # Inspect decoded lines while preserving bytes for the SDK's SSE parser.
        pending = b""
        settled = False
        for chunk in self.response.iter_bytes():
            pending += chunk
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                if line.rstrip(b"\r") in (b"data: [DONE]", b"data:[DONE]"):
                    settled = True
            if len(pending) > 8 * 1024 * 1024:
                raise IncompleteInferenceError("AnonRouter SSE line exceeds 8 MiB")
            yield chunk
        if not settled:
            raise IncompleteInferenceError(
                "AnonRouter did not receive its billing settlement marker ([DONE]); inspect usage before trying again"
            )

    def close(self):
        self.response.close()


def protect_response(response: httpx.Response) -> None:
    """HTTPX response hook: leave the caller's transport/pool/proxy policy intact."""
    request = response.request
    if request.method != "POST" or not request.url.path.endswith("/chat/completions"):
        return
    if not response.is_success or json.loads(request.content).get("stream") is not True:
        return
    content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "text/event-stream":
        response.close()
        raise IncompleteInferenceError("AnonRouter returned a non-SSE response to streaming inference")
    # Decode using the original response headers/stream. The outer response must
    # not decode gzip again. Preserve network_stream extensions and the original
    # _stream chain so Hermes can interrupt this exact request's socket.
    inner = httpx.Response(
        response.status_code,
        headers=response.headers,
        stream=response.stream,
        extensions=response.extensions,
        request=request,
    )
    response.stream = SettledStream(inner)
    for header in ("content-encoding", "content-length"):
        response.headers.pop(header, None)


def protect_http_client(client: httpx.Client) -> httpx.Client:
    """Install only a public response hook; do not replace transports or mounts.

    Besides retaining TLS/proxies/keepalive, this preserves Hermes's shared-pool
    ownership ids, which would be lost behind a new transport wrapper.
    """
    hooks = client.event_hooks["response"]
    if protect_response not in hooks:
        hooks.append(protect_response)
    client.follow_redirects = False
    return client


class AnonRouterClient(OpenAI):
    def request(self, *args, **kwargs):
        terminal_error = AmbiguousInferenceError
        try:
            result = super().request(*args, **kwargs)
            return ProtectedStream(result) if isinstance(result, Stream) else result
        except APIError as error:
            status = getattr(error, "status_code", None)
            if isinstance(error.__cause__, IncompleteInferenceError):
                terminal_error = IncompleteInferenceError
            if isinstance(error, APIStatusError) and status not in (408, 409) and status < 500:
                raise
        except IncompleteInferenceError:
            # The SDK can wrap a transport exception as APIConnectionError; the
            # outer terminal error must carry no retryable exception context.
            terminal_error = IncompleteInferenceError
        # Raise outside the handler: Hermes inspects __context__ even when a
        # traceback suppresses it. Retaining the SDK error would trigger its
        # streaming 5xx probe before our provider classifier can stop the replay.
        raise terminal_error("AnonRouter inference outcome is uncertain; inspect usage before trying again")


def classify_api_error(error, *, status_code=None, **context):
    """Do not repeat requests whose paid-generation outcome may be unknown."""
    if isinstance(status_code, int) and 400 <= status_code < 500 and status_code not in (408, 409):
        return None
    # This includes Hermes-owned TimeoutError, StreamLifetimeExceeded and
    # EmptyStreamError: none proves that a paid generation did not start.
    return {
        "reason": "incomplete_response",
        "retryable": False,
        "should_fallback": False,
        "should_rotate_credential": False,
        "error_context": {
            "message": "AnonRouter request outcome may be billable. Inspect usage before retrying."
        },
    }
