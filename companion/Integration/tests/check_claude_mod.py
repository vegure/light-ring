#!/usr/bin/python3
"""Run the official offline Mod validator and Claude Code's mocked timer tests."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(binary):
    plugin = Path(__file__).resolve().parents[1] / "ClaudeMod"
    with tempfile.TemporaryDirectory(prefix="ring-mod-") as home:
        env = {"HOME": home, "TMPDIR": home + "/", "CLAUDE_CONFIG_DIR": home + "/config",
               "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
               "DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1",
               "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"}
        for mode in ("validate", "test"):
            subprocess.run([binary, "plugin", mode, str(plugin)], env=env, cwd=home, check=True,
                           stdin=subprocess.DEVNULL, timeout=60)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) == 2 else shutil.which("claude")
    if not path or not Path(path).is_absolute():
        raise SystemExit("usage: check_claude_mod.py /absolute/path/to/claude")
    check(path)
