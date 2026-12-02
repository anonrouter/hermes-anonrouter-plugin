# Development

The plugin extends the public `ProviderProfile` API. It never patches Hermes core. The provider supplies an OpenAI client subclass and an HTTPX response hook to enforce the inference settlement event while retaining the caller's transports and proxy/TLS policy. Terminal classification prevents outer recovery replays; the core lifetime-watchdog limitation is described in README.md and SECURITY.md.

## Tests against Hermes

Use an isolated Hermes checkout and home. The tested minimum is Hermes **v0.23.5**, commit `a428f5344f777ccafe389c79d5b09384abef1437`.

```sh
git clone --branch v0.23.5 --depth 1 https://github.com/NousResearch/hermes-agent.git /tmp/hermes-test-core
cd /tmp/hermes-test-core
export HERMES_HOME="$(mktemp -d)"
export HERMES_RUNTIME_DIR="$(mktemp -d)"
source ./activate
scripts/run_tests.sh /absolute/path/to/hermes-anonrouter-plugin/tests -q
hermes plugins validate /absolute/path/to/hermes-anonrouter-plugin/src/hermes_provider_anonrouter --install-deps
```

The suite uses real Hermes imports and a loopback HTTP server with synthetic credentials. It covers installed-plugin discovery, credential registration, catalog eligibility, metadata isolation, reasoning, streaming/non-streaming tools, the actual AIAgent tool loop, auxiliary requests, cancellation, redirects, HTTP failures and incomplete streams. It does not make paid inference calls or read production secrets.

Hermes's streaming error handler has a non-streaming 5xx probe before its outer provider classifier. Simply setting `max_retries=0` does not stop this second request. The provider client converts ambiguous SDK failures into a provider-owned terminal error outside the SDK exception handler, without retaining an exception context that Hermes would unwrap to the original retryable status. Tests count actual HTTP requests in the full AIAgent and auxiliary paths.

The first release requires `strict_client`, available in v0.23.5, so a client-construction failure cannot silently fall back to a client without the plugin's transport guarantees. Client resources close with their OpenAI client; cancellation does not turn into a retry.

The public SDK stream is exposed through a small iterator/context-manager wrapper. It converts malformed SSE/SDK parse failures to the same terminal error, including in auxiliary streaming calls. A public HTTPX response hook rejects non-SSE streaming responses and preserves the network-stream extension and inner stream chain. No transport replacement means Hermes's socket cancellation and shared-pool ownership remain intact.

## Packaging

```sh
uv build
uvx ruff==0.15.22 check .
uvx ruff==0.15.22 format --check .
```

The package includes its manifest, README and license. Hermes supplies the runtime OpenAI and HTTPX packages for catalog installs; pip metadata declares compatible bounds for optional package installation. The Python entry point imports the same module as directory discovery.

## Catalog submission

`submission/` contains the generated catalog YAML, PR body and release preparation script. After committing and publishing the reviewed plugin tree, regenerate the entry with:

```sh
python3 scripts/prepare_submission.py --sha <published-full-commit-sha>
```

The generated entry uses `tier: community`. Ask Nous maintainers to consider Verified vendor status; do not assign an elevated tier yourself. Each later version needs a new reviewed catalog SHA bump. See the [catalog admission rules](https://hermes-agent.nousresearch.com/docs/developer-guide/plugins/catalog-submission).

Before promotion, run a separately authorized, capped live smoke test using a dedicated compatibility-enabled inference key. Local protocol tests prove client behavior, not production model availability or provider quality.

## Independent-review regression tests

The review's replay and metadata reproductions are ported into `tests/test_watchdogs.py`, `tests/test_metadata_startup.py` and `tests/test_http_policy.py`. They use real Hermes AIAgent/CLI calls, synthetic keys and loopback servers. Watchdog cases are marked `slow`; run them with `scripts/run_tests.sh /absolute/path/to/plugin/tests/test_watchdogs.py`. Ordinary runs include them.

The lifetime test using default internal retries is a strict expected failure, retained to expose the unresolved Hermes core behavior. It must not be counted as a passing no-replay test. The supported `HERMES_STREAM_RETRIES=0` workaround has a separate one-POST test. Metadata cases include a fresh `hermes chat -q` subprocess, explicit config base URL, expired catalog with transient failure, unknown reasoning metadata, invalid override and credential rotation. HTTP policy tests preserve the caller's actual pool/proxy objects and exercise Hermes's socket abort helper.

Submission files remain the previously approved draft/pin until the owner approves a new pin. The current repository is private; do not publish, push or submit without explicit authorization. The public Hermes setup guide's vision advice and submission README's historical public/tmp wording need separate correction before any catalog submission.
