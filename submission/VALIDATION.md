# Validation for 0.1.0

Plugin pin: `a97d78ab4d0224b79204664a73c5060797048ab4`

Hermes minimum/test baseline: v0.23.5, commit `a428f5344f777ccafe389c79d5b09384abef1437`.

- Fresh release check on macOS ARM64/Python 3.14.9: **111 passed, zero failed** across eight files through Hermes's isolated per-file test runner.
- `hermes plugins validate --install-deps`: passed; security scan safe; no core override. In-process isolation note is expected for a live provider SDK client.
- Ruff 0.15.22 lint/format and wheel/source builds passed. Root and packaged READMEs match.
- Credential-pattern scan of tracked Git history found no findings; ignored evidence and credential files are excluded from publication.
- Release Linux workflow: https://github.com/anonrouter/hermes-anonrouter-plugin/actions/runs/46790593206 passed: tests, plugin validation, lint/format and builds.

Coverage includes catalog eligibility/profile isolation, cold and expired metadata, reasoning/output limits, proxy/TLS preservation, real AIAgent streaming/non-streaming tools, auxiliary calls, configured fallback suppression on timeout, SSE settlement and non-SSE rejection, socket cancellation, stale watchdogs and lifetime retry budgets. The lifetime feature is supported: a two-retry budget allows three requests; retries disabled produces one.

Automated tests use loopback servers and synthetic credentials. Earlier authorized production smoke testing covered one text/tool route through real installed-plugin Hermes flows. That smoke preceded the final independent-review fixes; final fixes have fresh loopback regression coverage, not another paid production run. Vision, every catalog model, native tickets and E2EE were not production-tested.

The submission uses Community tier and requests Nous consideration for Verified vendor status. Admission and elevated status are Nous maintainer decisions.

Fresh GitHub install at the exact pin succeeded and enabled the provider. All seven installed files match release source; validation on the installed copy passed.

Pristine release export passed the upstream executable-payload scanner. Built-wheel entry point imports and registers AnonRouter successfully.

Linux release workflow also passed all 111 tests with zero failures. Structural catalog validation passed on current upstream main. After provisioning GNU `timeout`, the complete upstream pinned-source gate passed on this Mac against current upstream main (`f52a8270`): exact-pin clone, load/capability validation, self-updater checks and executable-payload scan.

Submitted for review: https://github.com/NousResearch/hermes-agent/pull/162692 . Upstream checks/reviews were not yet reported at the final readback; local gate success is separate from maintainer approval.
