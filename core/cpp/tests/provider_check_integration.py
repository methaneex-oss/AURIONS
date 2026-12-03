import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


FAKE_PYTHON = r"""#!/usr/bin/env python3
import json
import os
import sys

if "--check" not in sys.argv:
    raise SystemExit(4)
if os.environ.get("AURIONS_TEST_PROVIDER_KEY") == "bad":
    print("AURIONS_PROVIDER_ERROR:authentication")
    raise SystemExit(1)
print(json.dumps({
    "status": "ready",
    "route": sys.argv[sys.argv.index("--route") + 1],
    "base_url": "http://127.0.0.1:11434/v1",
    "model": "local-test",
    "credential_configured": bool(os.environ.get("AURIONS_TEST_PROVIDER_KEY")),
    "max_retries": 0,
    "total_timeout_seconds": 180
}))
"""


def invoke(executable, fake_python, module_root, config, route, credential, allow_cloud=False, env=None):
    command = [
        executable, "cognition", "provider-check", str(fake_python),
        str(module_root), str(config), route, credential,
    ]
    if allow_cloud:
        command.append("--allow-cloud")
    return subprocess.run(command, capture_output=True, text=True, env=env, check=False)


def main():
    executable = sys.argv[1]
    with tempfile.TemporaryDirectory(prefix="aurions-provider-check-") as directory:
        root = Path(directory)
        fake_python = root / "fake-python"
        fake_python.write_text(FAKE_PYTHON, encoding="utf-8")
        fake_python.chmod(0o755)
        module_root = root / "modules"
        module_root.mkdir()
        config = root / "provider.json"
        config.write_text("{}", encoding="utf-8")
        env = os.environ.copy()
        env["AURIONS_TEST_PROVIDER_KEY"] = "configured"

        local = invoke(executable, fake_python, module_root, config, "local", "AURIONS_TEST_PROVIDER_KEY", env=env)
        assert local.returncode == 0, local.stderr
        result = json.loads(local.stdout)
        assert result["status"] == "ready"
        assert result["route"] == "local"
        assert result["credential_configured"] is True

        denied_cloud = invoke(executable, fake_python, module_root, config, "cloud", "-", env=env)
        assert denied_cloud.returncode != 0
        assert "explicit --allow-cloud" in denied_cloud.stderr

        bad = env.copy()
        bad["AURIONS_TEST_PROVIDER_KEY"] = "bad"
        auth = invoke(executable, fake_python, module_root, config, "local", "AURIONS_TEST_PROVIDER_KEY", env=bad)
        assert auth.returncode != 0
        assert "authentication/credential check failed" in auth.stderr
        assert "bad" not in auth.stderr

        missing = env.copy()
        missing.pop("AURIONS_TEST_PROVIDER_KEY", None)
        missing_result = invoke(executable, fake_python, module_root, config, "local", "AURIONS_TEST_PROVIDER_KEY", env=missing)
        assert missing_result.returncode != 0
        assert "configured provider credential environment variable is unset" in missing_result.stderr


if __name__ == "__main__":
    main()
