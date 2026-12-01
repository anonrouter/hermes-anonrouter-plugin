# Security

Report suspected vulnerabilities privately through the contact options at https://anonrouter.ai/support. Include the plugin version, Hermes version and a minimal synthetic reproduction. Do not include API keys, customer prompts, response content, credential files or raw request dumps.

The plugin uses Hermes's credential resolution. It does not read key files, install code dynamically, execute shell commands, or collect telemetry. Authenticated catalog requests and inference requests reject redirects. API roots must use HTTPS, except for loopback tests.

The compatibility-mode broker sees identity and plaintext together. This release does not implement native tickets, attestation verification, or client-side encryption. Hermes's own local storage and logging remain controlled by Hermes. Review the README's network disclosure before installation.
