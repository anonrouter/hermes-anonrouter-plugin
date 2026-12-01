# AnonRouter Hermes plugin

Read README.md and DEVELOPMENT.md before changing the provider. Check AnonRouter's shared ARK knowledge base for prior integration decisions when available.

- Compatibility mode only in this release. Do not claim native ticket separation or client-side E2EE.
- Use Hermes's published provider APIs. Do not patch Hermes core or read credential files.
- Keep imports free of network, filesystem, credential or background-worker activity apart from provider registration.
- Preserve terminal handling of ambiguous paid inference outcomes and require the SSE settlement marker. Verify actual HTTP request counts through AIAgent and the auxiliary path when touching retries.
- Test against the minimum supported Hermes release using its isolated test runner. Keep all tests on loopback with synthetic keys unless live testing is explicitly authorized.
- Keep the root and packaged README identical. Do not include secrets, raw user conversations or production request dumps in evidence or commits.
- A catalog change pins a published full commit SHA. Only Nous maintainers assign Official or Verified status.
