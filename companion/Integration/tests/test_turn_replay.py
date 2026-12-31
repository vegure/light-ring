#!/usr/bin/python3
"""Offline regression for the packaged Mac observer. No real prompts or CLI profiles."""
from pathlib import Path
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time

TESTS = Path(__file__).resolve().parent
APP = TESTS.parents[1] / "dist/Light Ring.app/Contents"
A = "11111111-2222-3333-4444-555555555555"
B = "66666666-7777-8888-9999-aaaaaaaaaaaa"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def check(home, address, regress=False):
    cli = home / ".local/bin"
    cli.mkdir(parents=True)
    shutil.copyfile(TESTS / "fake_cli.py", cli / "codex")
    (cli / "codex").chmod(0o700)
    (cli / "claude").write_text('#!/bin/sh\ntouch "$(dirname "$0")/unexpected-cli"\nexit 1\n')
    (cli / "claude").chmod(0o700)
    for flag in ("empty", "shared", "turn-replay"):
        (cli / flag).touch()
    os.mkfifo(cli / "events", 0o600)
    # No listening socket. The isolated fake proxy speaks WS over its stdio.
    env = dict(HOME=str(home), CFFIXED_USER_HOME=str(home), TMPDIR=str(home) + "/",
               PATH="/usr/bin:/bin", LANG="en_US.UTF-8")
    pulse = home / "Library/Application Support/LightRing/Bridge-v1/active"
    lines = queue.Queue()
    if not regress:
        # Retired modes must fail before the GUI or any provider starts.
        for args in [("claude",), ("project",), ("combined", address)]:
            r = subprocess.run([APP / "MacOS/LightRing", "--verify-live", *args], cwd=home, env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=6)
            require(r.returncode == 64 and not pulse.exists() and not (cli / "starts").exists(),
                    "Retired observer mode started an integration")

    def wait_for(expected):
        if expected.startswith(("turns A ", "turns B ")):
            wait_for(expected.replace("turns ", "turns frame ", 1))
        try:
            line = lines.get(timeout=15)
        except queue.Empty:
            raise TimeoutError(f"No frame for {expected}") from None
        require(line == f"LightRing · {expected}", f"Unexpected observer output while awaiting {expected}")

    def verify_counts():
        line = lines.get(timeout=10)
        match = re.fullmatch(r"LightRing · turns events service=(\d+) files=(\d+) reads=(\d+) "
                             r"maintenance=(\d+) presence=(\d+)", line or "")
        require(match and int(match[1]) >= 5 and int(match[2]) >= 2, "Missing event wakeups")

    def emit(sid, event):
        row = dict(session_id=sid, turn_id="fixture-" + sid, hook_event_name=event)
        helper = APP / "Resources/Codex/bridge.py"
        r = subprocess.run(["/usr/bin/python3", "-I", "-B", helper, "hook", "codex"],
                           cwd=home, env=env, input=json.dumps(row).encode(), capture_output=True,
                           timeout=6, check=True)
        require(not r.stdout and not r.stderr, "Hook must be silent")

    def push(command):
        fd = os.open(cli / "events", os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(fd, command)
        finally:
            os.close(fd)

    def settle(action, *, need_idle=False):
        # The action itself must wake the panel, before the fallback alarm.
        counter = cli / "metadata"
        goal = counter.stat().st_size + 2
        action()
        until = time.monotonic() + 2
        while counter.stat().st_size < goal or (need_idle and not (cli / "idle-two-read").exists()):
            require(time.monotonic() < until, "Event did not wake observer")
            time.sleep(0.04)

    command = [APP / "MacOS/LightRing", "--verify-live", "turns", address]
    with subprocess.Popen(command, cwd=home, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True) as observer:
        def follow():
            for line in observer.stdout:
                lines.put(line.strip())
            lines.put(None)

        threading.Thread(target=follow, daemon=True).start()
        try:
            observer.stdin.write(f"{A} {B}\n")
            observer.stdin.close()
            wait_for("observer ready")
            require(pulse.read_text().startswith("observe:"), "Missing isolated observer")
            wait_for("turns ready")
            require((cli / "starts").read_text() == "1", "Expected a single synthetic proxy")
            before = (cli / "metadata").stat().st_size
            time.sleep(2.3)
            require((cli / "metadata").stat().st_size == before, "Idle metadata polling detected")
            push(b"A")
            wait_for("turns A running")
            for event in ("SessionStart", "UserPromptSubmit", "PostToolUse"):
                emit(A, event)
            settle(lambda: emit(A, "Stop"))
            push(b"D")
            wait_for("turns A success")
            push(b"B")
            wait_for("turns B running")
            for event in ("SessionStart", "UserPromptSubmit", "PermissionRequest"):
                emit(B, event)
            push(b"P")
            wait_for("turns B approval")
            if regress:
                push(b"B")
                wait_for("turns phase regressed")
                verify_counts()
                wait_for("INCOMPLETE · read-only virtual ring")
                require(observer.wait(6) == 2, "Unexpected acceptance of a reversed sequence")
            else:
                # Require an actual B idle reply before the late, directory-only Interrupt.
                settle(lambda: push(b"I"), need_idle=True)
                emit(B, "Interrupt")
                wait_for("turns B stopped")
                wait_for("turns switches=6 missing=none")
                verify_counts()
                wait_for("PASS · read-only virtual ring")
                require(observer.wait(6) == 0, "Observer rejected the expected sequence")
            require(not pulse.exists(), "Observer pulse retained")
            for name in ("unexpected-cli", "delivery", "index-load", "quota"):
                require(not (cli / name).exists(), "Unexpected side effect " + name)
        finally:
            if observer.poll() is None:
                observer.terminate()
                try:
                    observer.wait(4)
                except subprocess.TimeoutExpired:
                    observer.kill()
                    observer.wait()


if __name__ == "__main__":
    for backwards in (False, True):
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="ring-turn-") as tmp:
            root = Path(tmp).resolve()
            endpoint = root / "fixture.sock"
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as local:
                local.bind(str(endpoint))
                endpoint.chmod(0o600)
                check(root, endpoint, regress=backwards)
    print("PASS · offline Mac bundle replay, 5 phases, 6 switches, rejected regression")
