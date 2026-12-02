# Security

Report suspected vulnerabilities privately through the contact options at https://anonrouter.ai/support. Include the plugin version, Hermes version and a minimal synthetic reproduction. Do not include API keys, customer prompts, response content, credential files or raw request dumps.

The plugin uses Hermes's credential resolution. It does not read key files, install code dynamically, execute shell commands, or collect telemetry. Authenticated catalog requests and inference requests reject redirects. API roots must use HTTPS, except for loopback tests.

The compatibility-mode broker sees identity and plaintext together. This release does not implement native tickets, attestation verification, or client-side encryption. Hermes's own local storage and logging remain controlled by Hermes. Review the README's network disclosure before installation.

## User-configured lifetime retries

The plugin supports Hermes 0.23.5's optional `agent.stream_max_lifetime` setting and its configured retries. A timed-out generation may already be billable; a retry is a separate inference request and may also be charged. This is expected Hermes behavior, not an unsupported plugin configuration. Users can set `HERMES_STREAM_RETRIES=0` if they prefer no automatic stream retry. The plugin does not claim an unconditional no-retry guarantee.

HTTPX response hooks retain supplied transports, TLS/CA policy, proxy mounts and pool ownership. The response retains its network-stream extensions and `_stream` chain so Hermes can abort the actual attempt's socket. Proxy configuration preservation is tested; this is not an anonymity audit of an external proxy or Tor service.
