# Validation for 0.1.0

Plugin pin: `dd4eeb6cb08ba07e4e3b80785fafe8ad629853dd`

Hermes minimum and test baseline: v0.23.5, commit `a428f5344f777ccafe389c79d5b09384abef1437`.

- macOS ARM64, Python 3.14.9: 78 tests passed against the real Hermes release source.
- Linux GitHub Actions: tests, pinned-Hermes plugin validation, lint, formatting, wheel and source builds passed. [Workflow run](https://github.com/anonrouter/hermes-anonrouter-plugin/actions/runs/46743485404).
- GitHub installation at the exact plugin pin: installed, enabled and discovered in a fresh isolated Hermes home. All seven installed plugin files matched the tested source.
- `hermes plugins validate --install-deps` on the GitHub-installed plugin: passed. Security scan safe; no core overrides or undocumented imports. The expected isolation note is in-process only because the provider returns a live SDK client.
- Upstream structural catalog validator and runtime catalog parser: accepted the generated entry.
- Upstream payload scanner on a pristine export of the exact pin: passed.
- Prepared patch: applied cleanly to upstream, and its reverse check passed after the one-file catalog commit.
- Optional wheel/entry-point installation: loaded the provider against real Hermes imports. The final wheel contains the exact tested plugin files; the source archive includes the test fixtures.

Coverage includes catalog eligibility and profile separation; supported reasoning; fragmented/compressed streaming; settlement-marker enforcement; explicit cancellation; redirects and HTTP errors; real streaming and non-streaming AIAgent tool execution; auxiliary calls and streaming; and one-POST behavior for ambiguous 5xx, dropped connections, incomplete streams and malformed SSE.

Tests used loopback servers and synthetic credentials. Paid production inference and real-account authentication were not exercised. No production configuration changed.

The catalog entry uses Community tier. No upstream PR has been opened, and listing/Verified status still requires Nous maintainer review.
