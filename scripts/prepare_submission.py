"""Generate the catalog pin from an explicitly selected published commit."""

import argparse
import re
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--sha", required=True)
args = parser.parse_args()
if not re.fullmatch(r"[0-9a-f]{40}", args.sha):
    parser.error("--sha must be a full lowercase 40-character Git commit")
root = Path(__file__).resolve().parents[1]
destination = root / "submission" / "plugin-catalog" / "anonrouter.yaml"
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(f"""name: anonrouter
title: AnonRouter
repo: https://github.com/anonrouter/hermes-anonrouter-plugin
sha: {args.sha}
subdir: src/hermes_provider_anonrouter
description: >-
  AnonRouter compatibility-mode inference with catalog-backed model capabilities.
  Disclosure: sends prompts, tool definitions, tool results, image inputs and
  ANONROUTER_API_KEY to api.anonrouter.ai (or ANONROUTER_BASE_URL); AnonRouter
  forwards inference to the serving provider under its routing policy. The
  compatibility broker receives identity and plaintext together; this plugin
  does not implement native private tickets or client-side E2EE. Downloads the
  authenticated model catalog and caches metadata in memory only. No telemetry,
  background workers, shell commands or file reads/writes.
maintainer: anonrouter
tier: community
category: models
requires_hermes: ">=0.23.5"
version: "0.1.0"
docs_url: https://github.com/anonrouter/hermes-anonrouter-plugin#readme
capabilities:
  provides_tools: []
  provides_hooks: []
  provides_middleware: []
  requires_env:
    - ANONROUTER_API_KEY
""")
print(destination)
