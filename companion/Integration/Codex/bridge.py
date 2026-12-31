#!/usr/bin/python3
"""Light Ring's Codex observer. Never writes settings or answers a Hook."""
import json
import os
from pathlib import Path
import shlex
import stat
import sys
import tempfile
import time
import uuid


ROOT = Path.home() / "Library/Application Support/LightRing/Bridge-v1"
EVENTS = (
    "SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest",
    "PostToolUse", "Stop", "Interrupt",
)


def uid(value):
    normalized = str(uuid.UUID(value))
    if normalized != value.lower():
        raise ValueError("session")
    return normalized


def heartbeat():
    """Return the live Companion generation. Observe-only mode omits even the folder name."""
    try:
        directory = ROOT.lstat()
        if not (stat.S_ISDIR(directory.st_mode) and directory.st_uid == os.getuid()
                and not directory.st_mode & 0o077):
            return None
        fd = os.open(ROOT / "active", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            pulse = os.fstat(fd)
            if not (stat.S_ISREG(pulse.st_mode) and pulse.st_uid == os.getuid()
                    and -2 < time.time() - pulse.st_mtime < 12 and pulse.st_size in (36, 44)):
                return None
            value = os.read(fd, 45).decode("ascii")
        finally:
            os.close(fd)
        raw = value[8:] if value.startswith("observe:") else value
        return value if uid(raw).upper() == raw else None
    except (OSError, ValueError):
        return None


def write(row):
    target = ROOT / f"codex-hook-{row['id']}.json"
    if row.get("event") == "SessionEnd":
        target.unlink(missing_ok=True)
        return
    # Atomic replacement, mode 0600. Never copy the incoming JSON wholesale.
    with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as handle:
        try:
            json.dump(row, handle, ensure_ascii=False, allow_nan=False)
            handle.flush()
            os.replace(handle.name, target)
        finally:
            Path(handle.name).unlink(missing_ok=True)


def codex_turn(row, generation, turn):
    """Link a terminal Hook to an observed start, even between two polls."""
    if not isinstance(turn, str) or not 0 < len(turn) <= 128:
        return
    # The marker cannot link turns across sessions or Companion lifetimes.
    row["turn"] = str(uuid.uuid5(uuid.UUID(generation[-36:]), row["id"] + "/" + turn))
    if row["event"] in ("UserPromptSubmit", "PostToolUse", "PermissionRequest"):
        row["beganAt"] = row["at"]
    if row["event"] in ("UserPromptSubmit", "SessionStart", "SessionEnd"):
        return
    path = ROOT / f"codex-hook-{row['id']}.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or not 0 < meta.st_size <= 4096:
                return
            prior = json.loads(os.read(fd, 4096))
        finally:
            os.close(fd)
    except (ValueError, OSError):
        return
    if not isinstance(prior, dict) or prior.get("kind") != "hook" or prior.get("id") != row["id"]:
        return
    began = prior.get("beganAt")
    if prior.get("turn") == row["turn"] and type(began) in (float, int) and 0 < began <= row["at"]:
        row["beganAt"] = began


def observe():
    size = 1024 * 1024
    raw = sys.stdin.buffer.read(size + 1)
    if len(raw) > size:
        return
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("agent_id") or data.get("parent_thread_id"):
        return
    event = data.get("hook_event_name")
    # Automatic compaction can occur mid-turn and does not mean idle.
    if event not in EVENTS or (event == "SessionStart" and data.get("source") == "compact"):
        return
    generation = heartbeat()
    if not generation:
        return
    row = {"id": uid(data["session_id"]), "at": time.time(), "kind": "hook", "event": event}
    codex_turn(row, generation, data.get("turn_id"))
    if not generation.startswith("observe:"):
        row["folder"] = Path(data.get("cwd") or "").name[:28]
    if heartbeat() == generation:
        write(row)


def config():
    # Only print a fragment. Do not read any client settings.
    command = f"/usr/bin/python3 -I {shlex.quote(str(Path(__file__).resolve()))} hook codex"
    item = {"type": "command", "timeout": 2, "command": command}
    print(json.dumps({"hooks": {event: [{"hooks": [item]}] for event in EVENTS}},
                     indent=2, ensure_ascii=False))


def main(args):
    if args == ["config", "codex"]:
        config()
    elif args == ["hook", "codex"]:
        observe()
    else:
        raise SystemExit("usage: bridge.py {config|hook} codex")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (AttributeError, ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        # Closed Companion, incomplete input, etc. No output to the agent and no policy decisions.
        pass
