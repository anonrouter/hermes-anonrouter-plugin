# Changelog

## 0.1.0

- Register the AnonRouter compatibility-mode model provider for Hermes 0.23.5 and newer.
- Discover tool-capable streaming models and expose catalog-backed capabilities and reasoning controls.
- Disable redirects and automatic replay after ambiguous inference outcomes, including Hermes streaming probes and auxiliary retries.
- Require the SSE settlement marker and prevent parser-error replays, with cancellation support.
- Include wire tests, actual Hermes agent and auxiliary integration tests, and catalog submission materials.

### Local independent-review corrections

- Preserve HTTPX transports, proxy mounts, TLS policy and watchdog socket access with a response hook.
- Reject successful non-SSE streaming responses and classify non-4xx watchdog failures terminal.
- Warm and retain credential-specific catalog metadata, including config-only endpoints and cold CLI startup.
- Forward auxiliary output limits and handle invalid endpoint metadata without crashing picker surfaces.
- Document supported Hermes lifetime retries, their separate billing, and the optional retries-disabled configuration.
