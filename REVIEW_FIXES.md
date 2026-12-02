# Independent review corrections

Review baseline: implementation `dd4eeb6`, submission commit `62022f2`. This correction includes the existing local `forwards_max_tokens=True` change and its regression assertion.

**Plugin-side review fixes are complete within the tested scope.** The owner clarified that Hermes-controlled lifetime retries are supported, expected behavior. The documentation discloses separate charges for retries and avoids an unconditional no-replay claim. The owner subsequently authorized release preparation, publication and catalog submission.

## Finding disposition

| Review finding | Status | Change and evidence |
| --- | --- | --- |
| Stale watchdog cannot reach sockets; repeated streaming/non-streaming POSTs | Fixed | Removed the opaque transport replacement. A public HTTPX response hook preserves the original pools and their ownership, response network extensions and inner `_stream` chain. Real AIAgent stale-watchdog tests each assert exactly one POST. Socket discovery and forced abort are exercised directly. Non-4xx errors classify terminal. |
| Successful JSON/HTML response to `stream=true` bypasses settlement | Fixed | Reject successful non-SSE streaming responses before SDK consumption. Real-agent tests for JSON and HTML each assert one POST. Empty SSE, missing finish reason, error events, malformed/truncated gzip and partial tool responses also stop after one POST. |
| `stream_max_lifetime` rewrites terminal error and retries internally | Supported behavior; disclosure corrected | Hermes controls these retries. The normal regression now requires **3 POSTs** for a configured two-retry budget, and the retries-disabled test requires one POST. The owner accepted this behavior; no core change is required for support. Documentation explains billing and avoids an unconditional no-replay promise. |
| Cold/expired metadata loses reasoning and output constraints | Fixed | Client construction warms the catalog. Five-minute expiry triggers revalidation without discarding last-good metadata during transient failures. Cold effort metadata returns `None`. A real cold `hermes chat -q` process sends `reasoning: low` and the catalog's 2,048-token maximum; an expired-cache/outage real-agent test preserves controls. `live_context_length` network behavior is documented. |
| Supplied client and proxy/TLS settings discarded | Fixed | Keep the supplied HTTPX client, transports, proxy mounts, TLS context, limits, timeout and existing hooks. New clients retain standard environment proxy handling. Response hooks avoid changing Hermes's shared-pool ownership ids. Object identity/configuration and socket behavior are tested. This is not a Tor anonymity audit. |
| Auxiliary output limit omitted | Fixed; prior local correction preserved | `forwards_max_tokens=True` remains enabled and the real auxiliary wire assertion requires the requested cap. |
| Config-only base URL misses metadata | Fixed | Bind metadata to the resolved endpoint within the profile, including config precedence over an unchanged environment override. Direct and real CLI tests cover config-only endpoints. |
| Invalid override crashes metadata and models.dev surfaces | Fixed | Metadata operations return empty/unknown values without network access to an invalid endpoint; client creation still rejects it clearly under `strict_client`. Tests cover the models.dev seam as well. |
| Picker text oversells privacy | Fixed | Picker description explicitly says compatibility mode. |
| Test setup writes into repository evidence directory | Fixed | Temporary collection home and per-test `tmp_path` homes replace the repo evidence location. |
| Auxiliary timeout may disclose through fallback | Verified against a configured fallback | Test configures a second resolvable provider, then times out the primary. One POST and the terminal provider error are required, with no fallback POST. |

No technical reproduction was disputed. The lifetime retry behavior was reclassified after the owner clarified the intended product contract. Release preparation must regenerate the submission files against the final tested commit; evidence for the old pin is historical.

## Validation

- Real Hermes **v0.23.5**, source `a428f5344f777ccafe389c79d5b09384abef1437`, Python 3.14.9 on macOS ARM64.
- Current clarified-contract validation: **111 passed, 0 failed**, including supported lifetime retry behavior and retries disabled. No production retry logic changed.
- Prior correction validation: **110 passed, 1 expected failure** across eight test files. The expected failure encoded the superseded unconditional no-replay requirement; it has been changed to verify the supported retry budget instead.
- Ruff lint and format checks passed.
- `hermes plugins validate --install-deps` passed, security scan safe, no core overrides or undocumented imports. In-process client isolation remains an informational note.
- Wheel and source distribution builds passed.
- Root and packaged READMEs match. `submission/` has no changes.
- No paid inference, production credential use, push, publication, visibility change or upstream submission during this correction.

Run the suite through Hermes's isolated runner as documented in DEVELOPMENT.md. The watchdog tests are marked `slow` and use real monitors with short timeouts; server gates release promptly during teardown. The earlier durable reproductions remain under the main AnonRouter checkout's `.evidence/hermes-plugin-review-2026-12-01/` for comparison. They are not copied into the plugin distribution as raw logs.

## Remaining gates

There is no remaining plugin blocker from the documented lifetime retry behavior. An upstream core hook would only be necessary if a future product requirement demanded overriding Hermes's user-configured retries. That is not the current requirement. The documented retry and billing behavior remains part of the integration contract.

Release preparation updates the catalog YAML, patch, PR body and validation report for the final commit, and corrects the public setup guide. The dated validation above records the corrective review; the submission validation report records release checks.
