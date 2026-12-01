# Prepared Hermes catalog submission

Title: `feat(catalog): add AnonRouter model provider`

Target repository: https://github.com/NousResearch/hermes-agent

The submission adds only `plugin-catalog/anonrouter.yaml`. Its pin is the public plugin's release candidate commit, `dd4eeb6cb08ba07e4e3b80785fafe8ad629853dd`. Later commits containing these submission documents do not change that reviewed plugin tree.

Files:

- `plugin-catalog/anonrouter.yaml`: ready-to-copy catalog entry.
- `anonrouter-catalog.patch`: applies from the upstream repository root with `git apply`.
- `PR_BODY.md`: complete proposed PR description and disclosures.
- `VALIDATION.md`: local, installation, package and Linux CI evidence.

The upstream change is also staged locally in `/tmp/anonrouter-hermes-core` on branch `codex/catalog-anonrouter`, commit `97d6034b`. No upstream PR has been opened. Keep the pin reachable and use the prepared body when submitting. Only Nous maintainers may promote its tier.
