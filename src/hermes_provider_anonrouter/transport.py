"""Public HTTPX transport extension enforcing the inference settlement marker."""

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
        try:
            yield from self.stream
        except (APIError, httpx.TransportError, ValueError):
            pass
        else:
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


class AnonRouterTransport(httpx.BaseTransport):
    def __init__(self, inner: httpx.BaseTransport | None = None):
        self.inner = inner if inner is not None else httpx.HTTPTransport(retries=0)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        response = self.inner.handle_request(request)
        if (
            request.method == "POST"
            and request.url.path.endswith("/chat/completions")
            and response.is_success
            and response.headers.get("content-type", "").split(";", 1)[0].strip() == "text/event-stream"
        ):
            response.request = request
            headers = [
                (k, v)
                for k, v in response.headers.multi_items()
                if k.lower() not in ("content-encoding", "content-length")
            ]
            return httpx.Response(response.status_code, headers=headers, stream=SettledStream(response))
        return response

    def close(self):
        self.inner.close()


class AnonRouterClient(OpenAI):
    def request(self, *args, **kwargs):
        try:
            result = super().request(*args, **kwargs)
            return ProtectedStream(result) if isinstance(result, Stream) else result
        except APIError as error:
            status = getattr(error, "status_code", None)
            if isinstance(error, APIStatusError) and status not in (408, 409) and status < 500:
                raise
        # Raise outside the handler: Hermes inspects __context__ even when a
        # traceback suppresses it. Retaining the SDK error would trigger its
        # streaming 5xx probe before our provider classifier can stop the replay.
        raise AmbiguousInferenceError(
            "AnonRouter inference outcome is uncertain; inspect usage before trying again"
        )


def classify_api_error(error, *, status_code=None, **context):
    """Do not repeat requests whose paid-generation outcome may be unknown."""
    if (
        isinstance(error, (AmbiguousInferenceError, httpx.TransportError))
        or status_code in (408, 409)
        or (isinstance(status_code, int) and status_code >= 500)
        or type(error).__name__ in ("APIConnectionError", "APITimeoutError", "IncompleteInferenceError")
    ):
        return {
            "reason": "incomplete_response",
            "retryable": False,
            "should_fallback": False,
            "should_rotate_credential": False,
            "error_context": {
                "message": "AnonRouter request outcome may be billable. Inspect usage before retrying."
            },
        }
    return None
