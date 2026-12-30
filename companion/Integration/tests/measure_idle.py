#!/usr/bin/python3
"""Count idle provider calls in two isolated 30 s windows. No account or power readings."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import time

TESTS = Path(__file__).resolve().parent
CURRENT = TESTS.parents[1] / "dist/Light Ring.app"
COUNTERS = ("index-load", "metadata", "other", "starts")


def executable(app):
    binary = app.resolve() / "Contents/MacOS/LightRing"
    if app.suffix != ".app" or not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("Expected a built Light Ring .app")
    return binary


def measure(binary):
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="ring-idle-") as tmp, \
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as local:
        home = Path(tmp).resolve()
        home.chmod(0o700)
        cli = home / ".local/bin"
        cli.mkdir(parents=True)
        shutil.copyfile(TESTS / "fake_cli.py", cli / "codex")
        (cli / "claude").write_text(
            '#!/bin/sh\n[ "$*" = "agents --json --all" ] || exit 1\n'
            'printf 1 >> "${0%/*}/other"\nprintf "[]\\n"\n')
        for name in ("codex", "claude"):
            (cli / name).chmod(0o700)
        for flag in ("empty", "shared"):
            (cli / flag).touch()
        endpoint = home / "idle.sock"
        local.bind(str(endpoint))  # Never listen. The fake proxy communicates over stdio.
        endpoint.chmod(0o600)
        env = dict(HOME=str(home), CFFIXED_USER_HOME=str(home), TMPDIR=str(home) + "/",
                   PATH="/usr/bin:/bin", LANG="en_US.UTF-8")
        pulse = home / "Library/Application Support/LightRing/Bridge-v1/active"

        def sample():
            if not pulse.read_bytes().startswith(b"observe:") or time.time() - pulse.stat().st_mtime >= 12:
                raise RuntimeError("Missing fresh read-only observer pulse")
            if any((cli / name).exists() for name in ("quota", "delivery", "shared-query", "local-query")):
                raise RuntimeError("Unexpected quota or delivery attempt")
            return {name: (cli / name).stat().st_size for name in COUNTERS}

        # combined waits for a Mod session. The fixture never provides one,
        # so the ordinary two-provider connection remains idle throughout.
        with subprocess.Popen([binary, "--verify-live", "combined", endpoint], cwd=home, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True) as observer:
            try:
                deadline = time.monotonic() + 15
                while not all((cli / name).is_file() for name in COUNTERS):
                    if observer.poll() is not None or time.monotonic() >= deadline:
                        raise TimeoutError("Isolated provider counters did not start")
                    time.sleep(0.05)
                time.sleep(3)
                before = sample()
                start = time.monotonic()
                time.sleep(30)
                duration = time.monotonic() - start
                after = sample()
                if observer.poll() is not None or duration > 31 or not all(before.values()):
                    raise RuntimeError("Interrupted or incomplete idle window")
                if before["starts"] != 1:
                    raise RuntimeError("Expected one synthetic proxy at warm-up")
                return {key: after[key] - before[key] for key in COUNTERS}
            finally:
                if observer.poll() is None:
                    os.killpg(observer.pid, signal.SIGTERM)
                    try:
                        observer.wait(4)
                    except subprocess.TimeoutExpired:
                        os.killpg(observer.pid, signal.SIGKILL)
                        observer.wait(4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, help="Optional trusted local Light Ring .app to run alongside")
    args = parser.parse_args()
    variants = {"current": executable(CURRENT)}
    if args.baseline:
        variants["baseline"] = executable(args.baseline)
    totals = {name: Counter() for name in variants}
    with ThreadPoolExecutor(max_workers=len(variants)) as pool:
        for number in (1, 2):
            results = pool.map(measure, variants.values(), timeout=60)
            for name, delta in zip(variants, results):
                totals[name].update(delta)
                print(json.dumps({"round": number, "seconds": 30, name: delta}), flush=True)
    print(json.dumps({"seconds": 60, "totals": totals}), flush=True)
    n = totals["current"]
    if not (1 <= n["index-load"] <= 3 and 2 <= n["metadata"] <= 6
            and 1 <= n["other"] <= 3 and n["starts"] == 0):
        raise SystemExit("Unexpected idle refresh or proxy restart count")


if __name__ == "__main__":
    main()
