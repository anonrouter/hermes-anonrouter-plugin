## What does this PR do?

Adds the AnonRouter-maintained model provider to the plugin catalog as `anonrouter`, pinned to [`dd4eeb6cb08ba07e4e3b80785fafe8ad629853dd`](https://github.com/anonrouter/hermes-anonrouter-plugin/commit/dd4eeb6cb08ba07e4e3b80785fafe8ad629853dd), version 0.1.0.

Users can select AnonRouter in the model picker, discover agent-capable models and run Hermes tool workflows with a compatibility-enabled inference key. The provider reports catalog-backed context windows, tool/vision/reasoning capabilities and supported reasoning controls. It filters out E2EE routes, routers, media, embeddings and models without streaming, tools or at least 64k context.

The integration lives entirely in its public standalone repository. This PR adds only `plugin-catalog/anonrouter.yaml`; it does not add third-party code to Hermes core.

## Public surfaces

- `ProviderProfile` registration and documented catalog, metadata, reasoning, client-construction and error-classification hooks.
- `strict_client`, requiring Hermes >=0.23.5, prevents a failed provider-client build from falling back to an unprotected generic client.
- An OpenAI client subclass and HTTPX transport implement the provider's settlement and no-replay contract. They do not replace or rebind Hermes functions.
- No registered tools, hooks, middleware or Desktop UI. The only required secret is `ANONROUTER_API_KEY`, supplied through Hermes's credential interfaces. An optional `ANONROUTER_BASE_URL` overrides the API root.

## Network and privacy disclosure

The plugin sends prompts, tool definitions, tool results, selected file contents, image inputs and the inference key to `https://api.anonrouter.ai/v1`, or the user-configured API root. AnonRouter routes inference onward to the serving provider under its routing/privacy policy. Authenticated `GET /models` requests fetch metadata from the same API root; metadata stays in memory, isolated by Hermes profile and endpoint.

This release uses compatibility mode. Its broker receives identity and plaintext together in memory. It does not implement native private-ticket separation, attestation verification, or client-side E2EE. The README states this and explains that route privacy labels do not change the client connection mode. Hermes's own local history, logs and credential storage remain Hermes-controlled.

The plugin has no telemetry, background workers, shell commands, file reads/writes or self-updater. It never reads `.env`, `auth.json`, another tool's credentials or a keychain. HTTPS is required, except for loopback development servers. Catalog and inference redirects are rejected.

## Validation

- 78 passing tests against Hermes v0.23.5 (`a428f5344f777ccafe389c79d5b09384abef1437`) with Python 3.14.9 on macOS ARM64.
- Real AIAgent tool execution in both streaming and non-streaming modes, real auxiliary-client calls and fresh-process installed-plugin discovery.
- Wire tests for fragmented/compressed SSE, missing settlement, cancellation, redirects, reasoning and catalog eligibility.
- Full agent tests count actual POSTs: 5xx failures, a dropped connection an unsettled stream and malformed SSE do not issue a second paid request. This covers the streaming non-streaming 5xx probe as well as the outer retry loop. Auxiliary 503 handling is also verified as one POST.
- `hermes plugins validate ... --install-deps`: passed, security scan safe, no core overrides or undocumented imports. The expected isolation note is in-process only because `create_client` returns a live SDK client.
- `scripts/validate_plugin_catalog.py`: passed for this entry.
- GitHub installation at the exact pin and wheel/entry-point loading: passed.
- Ruff lint/format and wheel/source distribution builds: passed.
- [Linux GitHub Actions](https://github.com/anonrouter/hermes-anonrouter-plugin/actions/runs/46743485404): tests, pinned-Hermes validation, lint, formatting and builds passed.
- Test traffic uses loopback servers and synthetic keys. No paid production inference or real account credential was used; these results establish client behavior, not production provider quality.

## Ownership and tier

Submitted by AnonRouter, which owns and maintains the public repository. The entry uses `tier: community`; we would welcome consideration for Verified vendor status. We are not claiming Nous-maintained Official status.

Searched the existing catalog and AnonRouter-related PRs; no duplicate listing was found. Future updates will be submitted as reviewed SHA bumps.
