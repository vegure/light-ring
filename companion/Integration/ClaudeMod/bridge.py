#!/usr/bin/python3
"""Light Ring's opt-in local bridge. Never writes client settings or answers a Hook."""
import json
import math
import os
from pathlib import Path
import select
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
    """Only a fresh, unprefixed Companion generation may accept ordinary text."""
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


def writable(generation):
    return generation is not None and len(generation) == 36


def write(row, provider):
    target = ROOT / f"{provider}-{row['kind']}-{row['id']}.json"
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


def limit_fields(value):
    result = {}
    for name in ("five_hour", "seven_day"):
        entry = value.get(name) or {}
        used, reset = entry.get("used_percentage"), entry.get("resets_at")
        if type(used) not in (int, float) or not math.isfinite(used) or not 0 <= used <= 100:
            continue
        if reset is not None and (type(reset) not in (int, float) or not time.time() < reset < 32503680000):
            continue
        result[name] = {"used_percentage": used, "resets_at": reset}
    return result


def status_observation(row, limits):
    """UI redraws are not API responses. Retain the original observation time."""
    prior = {}
    path = ROOT / f"claude-status-{row['id']}.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            entry = os.fstat(fd)
            if stat.S_ISREG(entry.st_mode) and entry.st_uid == os.getuid() and 0 < entry.st_size <= 4096:
                prior = json.loads(os.read(fd, 4096))
        finally:
            os.close(fd)
    except (OSError, ValueError):
        pass
    if not isinstance(prior, dict) or prior.get("id") != row["id"] or prior.get("kind") != "status":
        prior = {}
    previous = prior.get("rate_limits") or {}
    seen = prior.get("quotaAt")
    if limits:
        # Losing one reset window does not refresh the other window.
        changed = any(previous.get(name) != limit for name, limit in limits.items())
        if changed or not isinstance(seen, (int, float)) or not 0 < seen <= row["at"]:
            seen = row["at"]
        row["quotaAt"] = seen
    row.update(kind="status", rate_limits=limits)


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


def observe(status, provider):
    size = 1024 * 1024
    raw = sys.stdin.buffer.read(size + 1)
    if len(raw) > size:
        return
    data = json.loads(raw)
    if provider not in ("codex", "claude") or data.get("agent_id") or data.get("parent_thread_id"):
        return
    row = {"id": uid(data["session_id"]), "at": time.time()}
    generation = heartbeat()
    if status:
        if generation and not writable(generation):
            print("Light Ring · observation only")
            return
        limits = limit_fields(data.get("rate_limits") or {})
        if writable(generation):
            status_observation(row, limits)
            if heartbeat() == generation:
                write(row, provider)
            if row["at"] - row.get("quotaAt", 0) > 600:
                limits = {}
        print("  ".join(f"{label} {100 - limits[key]['used_percentage']:g}% left"
                        for label, key in (("5h", "five_hour"), ("7d", "seven_day")) if key in limits)
              or "Light Ring · usage unavailable")
        return
    else:
        event = data["hook_event_name"]
        if event not in EVENTS and event != "StopFailure":
            return
        # Automatic compaction can occur mid-turn. The next model request
        # continues existing work and must not be displayed as an idle session.
        if provider == "codex" and event == "SessionStart" and data.get("source") == "compact":
            return
        row.update(kind="hook", event=event)
        if provider == "codex" and generation:
            codex_turn(row, generation, data.get("turn_id"))
        if writable(generation):
            row["folder"] = Path(data.get("cwd") or "").name[:28]
    if generation and heartbeat() == generation:
        auth_error = event == "StopFailure" and data.get("error") in (
            "authentication_failed", "oauth_org_not_allowed", "account_on_hold", "billing_error"
        )
        if provider == "claude" and (event in ("SessionStart", "SessionEnd") or auth_error):
            write({"id": row["id"], "kind": "reset", "at": row["at"],
                   "invalidatedAt": row["at"]}, provider)
        write(row, provider)


def receive(identifier, lease, expected=None):
    identifier, lease = uid(identifier), uid(lease)
    generation = heartbeat()
    if not writable(generation) or (expected is not None and expected != generation):
        return
    fd = os.open(ROOT / f"send-{identifier}-{lease}", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        entry = os.fstat(fd)
        if not stat.S_ISFIFO(entry.st_mode) or entry.st_uid != os.getuid() or entry.st_mode & 0o077:
            return
        until = time.monotonic() + 1
        chunks = bytearray()
        while time.monotonic() < until:
            if not select.select([fd], [], [], .08)[0]:
                continue
            chunk = os.read(fd, 4096)
            if not chunk:
                if chunks:
                    break
                time.sleep(.02)
                continue
            chunks.extend(chunk)
            if len(chunks) > 4096:
                return
    finally:
        os.close(fd)
    request = json.loads(chunks)
    text = request["text"]
    if (request["id"] == identifier and request["lease"] == lease and heartbeat() == generation
            and 0 < request["expires"] - time.time() <= 3 and isinstance(text, str)
            and 0 < len(text.encode("utf-8")) <= 1024 and text == text.strip()
            and not text.startswith(("/", "!")) and all(ord(c) >= 32 for c in text)):
        print(json.dumps({k: request[k] for k in ("id", "lease", "expires", "text")}))


def config(name):
    # Print a fragment for review only. No user files are opened or modified.
    base = "/usr/bin/python3 -I " + shlex.quote(str(Path(__file__).resolve()))
    provider = "codex" if name == "codex" else "claude"
    events = list(EVENTS)
    if provider == "claude":
        events.remove("Interrupt")  # works with older Claude Code too
        events.append("StopFailure")
    obj = {"hooks": {event: [{"hooks": [{"type": "command", "timeout": 2,
                                         "command": f"{base} hook {provider}"}]}]
                     for event in events}}
    if name == "claude-status":
        obj["statusLine"] = {"type": "command", "command": base + " status"}
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(args):
    if len(args) == 2 and args[0] == "config" and args[1] in ("claude", "claude-status", "codex"):
        config(args[1])
    elif args == ["lease"]:
        if heartbeat():
            print(uuid.uuid4())
    elif len(args) in (3, 4) and args[0] == "receive":
        receive(*args[1:])
    elif args == ["status"]:
        observe(True, "claude")
    elif len(args) == 2 and args[0] == "hook":
        observe(False, args[1])
    else:
        raise SystemExit("usage: bridge.py config {codex|claude|claude-status}")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (AttributeError, ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError):
        # Closed Companion, incomplete input, etc. No output to the agent and no policy decisions.
        pass
