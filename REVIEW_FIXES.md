# Independent review corrections

Review baseline: implementation `dd4eeb6`, submission commit `62022f2`. This correction includes the existing local `forwards_max_tokens=True` change and its regression assertion.

**Not ready for an unconditional no-replay claim or catalog submission.** Hermes v0.23.5 still retries inside its opt-in stream lifetime watchdog before invoking the provider classifier. The default-cap reproduction is deliberately retained as a strict expected failure.

## Finding disposition

| Review finding | Status | Change and evidence |
| --- | --- | --- |
| Stale watchdog cannot reach sockets; repeated streaming/non-streaming POSTs | Fixed | Removed the opaque transport replacement. A public HTTPX response hook preserves the original pools and their ownership, response network extensions and inner `_stream` chain. Real AIAgent stale-watchdog tests each assert exactly one POST. Socket discovery and forced abort are exercised directly. Non-4xx errors classify terminal. |
| Successful JSON/HTML response to `stream=true` bypasses settlement | Fixed | Reject successful non-SSE streaming responses before SDK consumption. Real-agent tests for JSON and HTML each assert one POST. Empty SSE, missing finish reason, error events, malformed/truncated gzip and partial tool responses also stop after one POST. |
| `stream_max_lifetime` rewrites terminal error and retries internally | Partially fixed; core limitation deferred | Outer recovery no longer cascades into repeated turns, but the default internal loop still made **3 POSTs** in the reproduction. A strict expected-failure test exposes this. A separate test using the supported `HERMES_STREAM_RETRIES=0` environment setting asserts one POST. README and SECURITY document the limitation. No core patch, upstream issue or PR was created. |
| Cold/expired metadata loses reasoning and output constraints | Fixed | Client construction warms the catalog. Five-minute expiry triggers revalidation without discarding last-good metadata during transient failures. Cold effort metadata returns `None`. A real cold `hermes chat -q` process sends `reasoning: low` and the catalog's 2,048-token maximum; an expired-cache/outage real-agent test preserves controls. `live_context_length` network behavior is documented. |
| Supplied client and proxy/TLS settings discarded | Fixed | Keep the supplied HTTPX client, transports, proxy mounts, TLS context, limits, timeout and existing hooks. New clients retain standard environment proxy handling. Response hooks avoid changing Hermes's shared-pool ownership ids. Object identity/configuration and socket behavior are tested. This is not a Tor anonymity audit. |
| Auxiliary output limit omitted | Fixed; prior local correction preserved | `forwards_max_tokens=True` remains enabled and the real auxiliary wire assertion requires the requested cap. |
| Config-only base URL misses metadata | Fixed | Bind metadata to the resolved endpoint within the profile, including config precedence over an unchanged environment override. Direct and real CLI tests cover config-only endpoints. |
| Invalid override crashes metadata and models.dev surfaces | Fixed | Metadata operations return empty/unknown values without network access to an invalid endpoint; client creation still rejects it clearly under `strict_client`. Tests cover the models.dev seam as well. |
| Picker text oversells privacy | Fixed | Picker description explicitly says compatibility mode. |
| Test setup writes into repository evidence directory | Fixed | Temporary collection home and per-test `tmp_path` homes replace the repo evidence location. |
| Auxiliary timeout may disclose through fallback | Verified against a configured fallback | Test configures a second resolvable provider, then times out the primary. One POST and the terminal provider error are required, with no fallback POST. |

No finding was disputed. Catalog publication remains separately blocked by private visibility and owner approval of a new pin. The untouched submission files describe the old pin and must not be treated as updated evidence.

## Validation

- Real Hermes **v0.23.5**, source `a428f5344f777ccafe389c79d5b09384abef1437`, Python 3.14.9 on macOS ARM64.
- **110 passed, 1 expected failure**, across eight test files. The expected failure is the default internal lifetime retry case above, not a passing no-replay test.
- Ruff lint and format checks passed.
- `hermes plugins validate --install-deps` passed, security scan safe, no core overrides or undocumented imports. In-process client isolation remains an informational note.
- Wheel and source distribution builds passed.
- Root and packaged READMEs match. `submission/` has no changes.
- No paid inference, production credential use, push, publication, visibility change or upstream submission during this correction.

Run the suite through Hermes's isolated runner as documented in DEVELOPMENT.md. The watchdog tests are marked `slow` and use real monitors with short timeouts; server gates release promptly during teardown. The earlier durable reproductions remain under the main AnonRouter checkout's `.evidence/hermes-plugin-review-2026-12-01/` for comparison. They are not copied into the plugin distribution as raw logs.

## Remaining gates

Hermes needs a provider no-replay hook consulted **before every internal retry, lifetime error rewrite and probe**. The plugin's error classifier runs too late to control the lifetime loop. Until that exists, do not claim unconditional protection; leave the lifetime cap disabled or use the tested retries-disabled workaround.

After the owner approves a new pin, update catalog YAML/patch/PR_BODY/VALIDATION and review the submission README's historical public/tmp wording. The public `docs.anonrouter.ai/hermes-agent` vision advice also requires a separately authorized docs correction before submission. None of these submission artifacts or the public docs were changed here.
