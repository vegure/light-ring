"""Install pinned dependencies in a new directory outside the checkout."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOCKS = HERE / "env"
PYTHON = "3.12.10"
GROUPS = ("science", "cad", "media")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def clean_env():
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "PYTHONHOME",
            "PYTHONPATH",
            "VIRTUAL_ENV",
            "UV_PROJECT_ENVIRONMENT",
            "UV_INDEX",
            "UV_INDEX_URL",
            "UV_EXTRA_INDEX_URL",
            "UV_DEFAULT_INDEX",
            "UV_FIND_LINKS",
            "PIP_INDEX_URL",
            "PIP_EXTRA_INDEX_URL",
            "NODE_PATH",
            "NODE_OPTIONS",
        }
    }
    env.update(
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONNOUSERSITE="1",
        PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD="1",
        UV_NO_CONFIG="1",
    )
    return env


def check(env_dir):
    env = clean_env()
    snapshot = {}
    for group in GROUPS:
        python = env_dir / group / "bin/python"
        expected = dict(
            re.findall(r"^([\w.-]+)==([\w.+-]+)", (LOCKS / (group + ".lock")).read_text(), re.M)
        )
        check_versions = (
            "import importlib.metadata as m, json, platform; "
            "print(json.dumps([platform.python_version(), "
            "{d.name.lower().replace('_','-'):d.version for d in m.distributions()}]))"
        )
        version, found = json.loads(
            subprocess.check_output([python, "-I", "-B", "-c", check_versions], env=env)
        )
        require(version == PYTHON and expected == found, f"Wrong environment {group} {version} {found}")
        snapshot[group] = found
    require(shutil.which("node") is not None, "Node.js required")
    node = subprocess.check_output(["node", "--version"], text=True, env=env).strip()
    require(node.startswith("v24."), "Use Node.js 24")
    snapshot["node"] = node
    snapshot["python"] = PYTHON
    packages = json.loads((LOCKS / "package-lock.json").read_text())["packages"]
    for name in ("playwright", "playwright-core"):
        key = "node_modules/" + name
        actual = json.loads((env_dir / "browser" / key / "package.json").read_bytes())["version"]
        require(actual == packages[key]["version"], name)
        snapshot[name] = actual
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--offline", action="store_true", help="Use a populated uv and npm cache")
    parser.add_argument("--check", action="store_true", help="Check an existing installation")
    args = parser.parse_args()
    dst = args.env.resolve()
    require(not dst.is_relative_to(ROOT), "Use a separate directory outside the source tree")
    if not args.check:
        dst.mkdir(parents=True)
        env = clean_env()
        offline = ["--offline"] if args.offline else []
        for group in GROUPS:
            venv = dst / group
            subprocess.run(
                ["uv", "venv", *offline, "--native-tls", "--python", PYTHON, venv],
                cwd=dst,
                env=env,
                check=True,
            )
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "sync",
                    *offline,
                    "--native-tls",
                    "--no-progress",
                    "--python",
                    venv / "bin/python",
                    "--require-hashes",
                    "--index-url",
                    "https://pypi.org/simple",
                    "--only-binary",
                    ":all:",
                    LOCKS / (group + ".lock"),
                ],
                cwd=dst,
                env=env,
                check=True,
            )
            subprocess.run(
                ["uv", "pip", "check", "--python", venv / "bin/python"], cwd=dst, env=env, check=True
            )
        browser = dst / "browser"
        browser.mkdir()
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(LOCKS / name, browser / name)
        subprocess.run(
            [
                "npm",
                "ci",
                *offline,
                "--ignore-scripts",
                "--no-audit",
                "--no-fund",
                "--registry=https://registry.npmjs.org",
            ],
            cwd=browser,
            env=env,
            check=True,
        )
    print(json.dumps(check(dst), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
