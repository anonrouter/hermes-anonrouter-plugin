## What does this PR do?

Adds the AnonRouter-maintained model provider to the plugin catalog as `anonrouter`, pinned to [`a97d78ab4d0224b79204664a73c5060797048ab4`](https://github.com/anonrouter/hermes-anonrouter-plugin/commit/a97d78ab4d0224b79204664a73c5060797048ab4), version 0.1.0.

Users can select AnonRouter in the model picker, discover agent-capable models and run Hermes tool workflows with a compatibility-enabled inference key. The provider reports catalog-backed context windows, tool/vision/reasoning capabilities and supported reasoning controls. It filters out E2EE routes, routers, media, embeddings and models without streaming, tools or at least 64k context.

The integration lives entirely in its public standalone repository. This PR adds only `plugin-catalog/anonrouter.yaml`; it does not add third-party code to Hermes core.

## Public surfaces

- `ProviderProfile` registration and documented catalog, metadata, reasoning, client-construction and error-classification hooks.
- `strict_client`, requiring Hermes >=0.23.5, prevents a failed provider-client build from falling back to an unprotected generic client.
- An OpenAI client subclass and public HTTPX response hook enforce SSE settlement while preserving the caller's proxy/TLS settings, pools and Hermes socket cancellation. They do not replace or rebind Hermes functions. SDK retries are disabled; non-4xx failures classify terminal for outer recovery. Hermes's opt-in lifetime retries remain supported and can incur separate charges, as disclosed in the README.
- No registered tools, hooks, middleware or Desktop UI. The only required secret is `ANONROUTER_API_KEY`, supplied through Hermes's credential interfaces. An optional `ANONROUTER_BASE_URL` overrides the API root.

## Network and privacy disclosure

The plugin sends prompts, tool definitions, tool results, selected file contents, image inputs and the inference key to `https://api.anonrouter.ai/v1`, or the user-configured API root. AnonRouter routes inference onward to the serving provider under its routing/privacy policy. Authenticated `GET /models` requests fetch metadata from the same API root; metadata stays in memory, isolated by Hermes profile and endpoint.

This release uses compatibility mode. Its broker receives identity and plaintext together in memory. It does not implement native private-ticket separation, attestation verification, or client-side E2EE. The README states this and explains that route privacy labels do not change the client connection mode. Hermes's own local history, logs and credential storage remain Hermes-controlled.

The plugin has no telemetry, background workers, shell commands, file reads/writes or self-updater. It never reads `.env`, `auth.json`, another tool's credentials or a keychain. HTTPS is required, except for loopback development servers. Catalog and inference redirects are rejected.

## Validation

- 111 passing tests against Hermes v0.23.5 (`a428f5344f777ccafe389c79d5b09384abef1437`) with Python 3.14.9 on macOS ARM64.
- Real AIAgent tool execution in both streaming and non-streaming modes, real auxiliary-client calls and fresh-process installed-plugin discovery.
- Wire tests for fragmented/compressed SSE, missing settlement, cancellation, redirects, reasoning and catalog eligibility.
- Real-agent tests count actual POSTs for ambiguous 5xx, incomplete/malformed SSE, non-SSE 200 responses and stalled streaming/non-streaming requests. They exercise socket cancellation, cold/expired metadata, config-only endpoints and auxiliary timeout with a configured fallback. Lifetime tests verify three POSTs for a two-retry budget and one POST with retries disabled.
- `hermes plugins validate ... --install-deps`: passed, security scan safe, no core overrides or undocumented imports. The expected isolation note is in-process only because `create_client` returns a live SDK client.
- `scripts/validate_plugin_catalog.py`: passed for this entry. The complete upstream `catalog_validate_pinned_entries.py` gate also passed against current upstream main: exact-pin clone, plugin validation, self-updater and payload checks.
- GitHub installation at the exact pin: installed, enabled, all seven files match; installed-plugin admission validation passed. Fresh-process discovery is covered by the regression suite.
- Ruff lint/format and wheel/source distribution builds: passed.
- [Release Linux GitHub Actions](https://github.com/anonrouter/hermes-anonrouter-plugin/actions/runs/46790593206): pinned-Hermes tests, validation, lint, formatting and builds passed.
- Automated regression tests use loopback servers and synthetic keys. An earlier separately authorized live smoke test exercised installed-plugin Hermes AIAgent streaming/non-streaming tool loops and auxiliary calls against AnonRouter, using one text/tool model route. The final review fixes were tested on loopback; the live smoke does not establish coverage of every model, vision, native tickets or E2EE.

## Ownership and tier

Submitted from the AnonRouter GitHub account, which owns and maintains the public repository under the `anonrouter` organization. The product documentation links this repository, and the repository links back to anonrouter.ai. We can provide any additional vendor-ownership evidence the maintainers require. The entry uses `tier: community`; we would welcome consideration for Verified vendor status. We are not claiming Nous-maintained Official status.

Searched the existing catalog and AnonRouter-related PRs; no duplicate listing was found. Future updates will be submitted as reviewed SHA bumps.

## Related issue and change type

No prerequisite core issue: this is a standalone vendor plugin catalog submission.

- [x] New feature (catalog entry only).
- [x] Read the contributing guide and catalog admission policy.
- [x] Searched existing PRs; no duplicate found.
- [x] Conventional commit; one catalog file, no core changes.
- [x] Relevant validation passed: 111 plugin tests on macOS and Linux, plugin admission validation, structural entry validation, lint and builds.
- [x] Documentation and network/privacy disclosures updated.
- [x] No new Hermes configuration keys, tools, core runtime changes or Desktop UI.

The vendor setup guide is https://docs.anonrouter.ai/hermes-agent. The plugin README at the pinned commit is authoritative for this submission. No screenshots are needed for this model-provider integration.
