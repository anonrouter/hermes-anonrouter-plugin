# Security

Report suspected vulnerabilities privately through the contact options at https://anonrouter.ai/support. Include the plugin version, Hermes version and a minimal synthetic reproduction. Do not include API keys, customer prompts, response content, credential files or raw request dumps.

The plugin uses Hermes's credential resolution. It does not read key files, install code dynamically, execute shell commands, or collect telemetry. Authenticated catalog requests and inference requests reject redirects. API roots must use HTTPS, except for loopback tests.

The compatibility-mode broker sees identity and plaintext together. This release does not implement native tickets, attestation verification, or client-side encryption. Hermes's own local storage and logging remain controlled by Hermes. Review the README's network disclosure before installation.

## Watchdog replay limitation

Hermes 0.23.5's opt-in `agent.stream_max_lifetime` can still replay a paid request inside its internal stream retry loop before the provider's terminal classification. This plugin does not guarantee no replay in that configuration. Leave that cap disabled, or set `HERMES_STREAM_RETRIES=0` when enabling it. The tests retain a strict expected failure for default internal retries and a passing one-POST test for the workaround.

An upstream Hermes provider-policy hook is needed before every internal replay/lifetime rewrite for an unconditional guarantee. No such core change is included or submitted. Do not infer no-replay coverage from ordinary HTTP-error tests alone.

HTTPX response hooks retain supplied transports, TLS/CA policy, proxy mounts and pool ownership. The response retains its network-stream extensions and `_stream` chain so Hermes can abort the actual attempt's socket. Proxy configuration preservation is tested; this is not an anonymity audit of an external proxy or Tor service.
