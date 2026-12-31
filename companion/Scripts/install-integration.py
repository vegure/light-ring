#!/usr/bin/python3
"""Install opt-in Codex hooks in this checkout only. No agent or account is opened."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile


ROOT = Path(__file__).absolute().parents[2]
HOME = Path.home()
BASE = HOME / "Library/Application Support/LightRing/Integration-v1"
BRIDGE = "Codex/bridge.py"
SOURCE = ROOT / "companion/Integration" / BRIDGE
RECEIPT = BASE / "install.json"
CODEX = ROOT / ".codex/hooks.json"
EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest",
          "PostToolUse", "Stop", "Interrupt")

# The original installer registered an absolute command. Changing that string
# would invalidate seven individually reviewed Codex hooks on upgrades.
OLD_BRIDGE = "ClaudeMod/bridge.py"
RETIRED = ("ClaudeMod/.claude-plugin/plugin.json", "ClaudeMod/hooks/hooks.json",
           "ClaudeMod/hooks/register.js", "claude-light-ring")


class Refuse(Exception):
    pass


def require(condition, message="Unexpected configuration. No automatic overwrite."):
    if not condition:
        raise Refuse(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def decode(raw):
    def unique(items):
        result = dict(items)
        require(len(result) == len(items), "Duplicate JSON keys. Check the local settings.")
        return result
    obj = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(obj, dict))
    return obj


def safe_path(path):
    require(path.is_absolute() and ".." not in path.parts and str(path).isprintable()
            and path.resolve() == path, "Use a regular absolute path, without links or control characters.")


def read(path):
    safe_path(path)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None, None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_nlink == 1
                and not info.st_mode & 0o022 and info.st_size <= 2_097_152,
                "Refusing a linked, shared-writable, non-regular, oversized or foreign file.")
        return f.read(), stat.S_IMODE(info.st_mode)


def hook(command):
    return {"hooks": [{"type": "command", "timeout": 2, "command": command}]}


def codex_hook(path):
    return hook(f"/usr/bin/python3 -I {shlex.quote(str(path))} hook codex")


def source_bytes():
    content = read(SOURCE)[0]
    require(content, "Missing Codex observer.")
    output = subprocess.run([sys.executable, "-I", "-B", str(SOURCE), "config", "codex"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={"PATH": "/usr/bin:/bin", "HOME": str(HOME)}, check=True, timeout=5)
    require(decode(output.stdout) == {"hooks": {event: [codex_hook(SOURCE)] for event in EVENTS}}
            and read(SOURCE)[0] == content, "Unexpected Codex hook definitions.")
    return content


def check_dir(folder, create=False):
    safe_path(folder)
    if not folder.exists() and create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.exists():
        info = folder.lstat()
        mask = 0o077 if BASE == folder or BASE in folder.parents else 0o022
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & mask,
                "The integration needs user-owned directories with private write access.")


def settings(target, record, entry, events, removing, retiring=False):
    """Match whole groups. Unowned hooks and all unrelated settings stay intact."""
    check_dir(target.parent)
    old = read(target)
    data = decode(old[0]) if old[0] is not None else {}
    if record is None:
        record = {"new_file": old[0] is None, "new_hooks": "hooks" not in data,
                  "created": [], "added": []}
    require(type(record["new_file"]) is bool and type(record["new_hooks"]) is bool)
    for key in ("created", "added"):
        items = record[key]
        require(isinstance(items, list) and len(set(items)) == len(items) and set(items) <= set(events))
    before = encode(data)
    hooks = data.get("hooks", {})
    require(isinstance(hooks, dict))
    for event in events:
        rows = hooks.get(event, [])
        require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows))
        matches = rows.count(entry)
        require(matches <= 1, "Duplicated integration hook. Review the project settings.")
        if removing:
            if event in record["added"] and matches:
                rows.remove(entry)
                if not rows and event in record["created"]:
                    del hooks[event]
            continue
        if matches:
            continue
        require(not any(name in str(rows) for name in (OLD_BRIDGE, BRIDGE)),
                "A custom integration hook exists. Review it before adding another.")
        if event not in hooks and event not in record["created"]:
            record["created"].append(event)
        if event not in record["added"]:
            record["added"].append(event)
        hooks.setdefault(event, []).append(entry)
    if not removing:
        data["hooks"] = hooks
    elif not hooks and record["new_hooks"]:
        data.pop("hooks", None)
    if retiring:
        require("Integration-v1/ClaudeMod" not in str(data) and "claude-light-ring" not in str(data),
                "A custom setting still uses the previous integration. No files changed.")
    new = old
    if before != encode(data):
        new = (None, None) if removing and not data and record["new_file"] else (encode(data), old[1] or 0o600)
    return record, data, (target, old, new)


def retire(receipt):
    # Only called with a v1 receipt from the same checkout. Never discover
    # plugins, edit global configuration or follow arbitrary receipt paths.
    old_events = EVENTS[:-1] + ("StopFailure",)
    old_command = f"/usr/bin/python3 -I {shlex.quote(str(BASE / OLD_BRIDGE))} hook claude"
    target = ROOT / ".claude/settings.local.json"
    _, _, setting = settings(target, receipt["targets"]["claude"], hook(old_command),
                             old_events, removing=True, retiring=True)
    changes = [setting]
    for name in RETIRED:
        if name not in receipt["files"]:
            continue
        path = BASE / name
        check_dir(path.parent)
        old = read(path)
        if old[0] is not None:
            require(digest(old[0]) == receipt["files"][name],
                    "A retired file was edited. Review the private copy before cleanup.")
            changes.append((path, old, (None, None)))
    return changes


def plan(args):
    removing = args.uninstall
    project = digest(os.fsencode(ROOT))
    check_dir(BASE)
    original = read(RECEIPT)
    if original[0] is None and removing:
        return []
    receipt = decode(original[0]) if original[0] is not None else None
    name, record, previous = BRIDGE, None, None
    external = False
    changes = []
    if receipt is not None:
        require(receipt["project"] == project, "Another checkout owns the private integration directory.")
        targets, files = receipt["targets"], receipt["files"]
        require(isinstance(targets, dict) and isinstance(files, dict))
        if "schema" not in receipt:
            require(set(targets) == {"codex", "claude"} and set(files) <= {OLD_BRIDGE, *RETIRED})
            require(OLD_BRIDGE in files, "Previous bridge is not managed. Check the original installation.")
            name = OLD_BRIDGE
            check_dir((BASE / name).parent)
            changes.extend(retire(receipt))
        else:
            name = receipt["bridge"]
            external = receipt.get("external", False)
            require(type(external) is bool)
            require(receipt["schema"] == 2 and name in (BRIDGE, OLD_BRIDGE)
                    and set(targets) == {"codex"} and set(files) == {name})
        record = targets["codex"]
        previous = files[name]
        require(isinstance(record, dict) and isinstance(previous, str) and len(previous) == 64)
    bridge = BASE / name
    check_dir(bridge.parent)
    old = read(bridge)
    record, data, setting = settings(CODEX, record, codex_hook(bridge), EVENTS, removing)
    if removing:
        changes.append(setting)
        if not external and old[0] is not None and previous == digest(old[0]) and name not in str(data):
            changes.append((bridge, old, (None, None)))
        new = (None, None)
    else:
        content = source_bytes()
        if external or (old[0] is not None and previous is None):
            # An unowned, identical helper can be shared, but never overwritten or removed.
            require(old == (content, 0o600), "Unmanaged observer differs. Check the private copy.")
            external = True
        elif old[0] is not None:
            require(previous == digest(old[0]), "Managed observer was edited. Check the private copy.")
        changes.extend([(bridge, old, (content, 0o600)), setting])
        result = {"schema": 2, "project": project, "bridge": name,
                  "targets": {"codex": record}, "files": {name: digest(content)}}
        if external:
            result["external"] = True
        new = (encode(result), 0o600)
    changes.append((RECEIPT, original, new))
    return [change for change in changes if change[1] != change[2]]


def replace(path, old, new):
    require(read(path) == old, "File changed during inspection. Retry after closing other editors.")
    data, mode = new
    if data is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            require(read(path) == old, "File changed before commit.")
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def commit(updates, install):
    if not updates:
        return
    if install:
        check_dir(BASE, create=True)
        for path, _, new in updates:
            if new[0] is not None:
                check_dir(path.parent, create=True)
    done = []
    try:
        for path, old, new in updates:
            replace(path, old, new)
            done.append((path, old, new))
    except BaseException:
        failed = False
        for path, old, new in reversed(done):
            try:
                replace(path, new, old)
            except (OSError, Refuse):
                failed = True
        if failed:
            raise Refuse("Concurrent change prevented full rollback. Review the project settings.")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    for action in ("install", "check", "uninstall"):
        actions.add_argument("--" + action, action="store_true")
    args = parser.parse_args()
    require(ROOT.is_dir() and HOME.is_dir() and HOME != ROOT)
    safe_path(ROOT)
    safe_path(HOME)
    os.umask(0o077)
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        updates = plan(args)
        if args.install or args.uninstall:
            commit(updates, args.install)
            print("Installed" if args.install else "Uninstalled", "· changed files", len(updates))
        elif args.check:
            print("Current" if not updates else "Drift", "· pending changes", len(updates))
            return int(bool(updates))
        else:
            print("Preview · pending changes", len(updates))
        return 0
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Refuse as error:
        sys.exit(str(error))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, OverflowError,
            subprocess.SubprocessError) as error:
        sys.exit(f"Cannot complete integration ({type(error).__name__}). Review local files and permissions.")
