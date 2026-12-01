import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import ROOT


def test_fresh_hermes_process_discovers_installed_plugin_and_credentials(tmp_path):
    home = tmp_path / "home"
    plugin = home / "plugins" / "anonrouter"
    shutil.copytree(
        ROOT / "src" / "hermes_provider_anonrouter", plugin, ignore=shutil.ignore_patterns("__pycache__")
    )
    (home / "config.yaml").write_text("plugins:\n  enabled: [anonrouter]\n")
    env = dict(os.environ, HERMES_HOME=str(home), ANONROUTER_API_KEY="ar_synthetic")
    # Imported against the real Hermes source selected by the test runner.
    import providers

    core = Path(providers.__file__).resolve().parents[1]
    env["PYTHONPATH"] = str(core)
    script = """
import json
from providers import get_provider_profile
from hermes_cli.auth import PROVIDER_REGISTRY
p = get_provider_profile("anonrouter")
assert p is not None, "installed plugin was not discovered"
assert p.strict_client
assert "anonrouter" in PROVIDER_REGISTRY
print(json.dumps({"name": p.name, "api": p.base_url, "mode": p.api_mode}))
"""
    result = subprocess.run(
        [sys.executable, "-c", script], env=env, cwd=tmp_path, capture_output=True, text=True, timeout=45
    )
    assert result.returncode == 0, result.stderr
    value = json.loads(result.stdout.strip().splitlines()[-1])
    assert value == {"name": "anonrouter", "api": "https://api.anonrouter.ai/v1", "mode": "chat_completions"}
