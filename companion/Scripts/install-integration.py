#!/usr/bin/python3
"""Install opt-in hooks in this checkout only. No agent or account is opened."""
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
SOURCE = ROOT / "companion/Integration/ClaudeMod"
MOD = BASE / "ClaudeMod"
RUNTIME = (".claude-plugin/plugin.json", "hooks/hooks.json", "hooks/register.js", "bridge.py")
LAUNCHER = BASE / "claude-light-ring"
RECEIPT = BASE / "install.json"
TARGETS = {"codex": ROOT / ".codex/hooks.json", "claude": ROOT / ".claude/settings.local.json"}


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


def groups(provider):
    # Ask the repository helper for its declarative fragment. Do not import any
    # local settings, run a hook, or copy a repository-dependent command.
    src = SOURCE / "bridge.py"
    require(read(src)[0] is not None)
    output = subprocess.run([sys.executable, "-I", "-B", str(src), "config", provider],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={"PATH": "/usr/bin:/bin", "HOME": str(HOME)}, check=True, timeout=5)
    entries = decode(output.stdout)["hooks"]
    require(isinstance(entries, dict) and entries)
    for event, rows in entries.items():
        require(event.isascii() and event.isalpha() and len(rows) == 1)
        definition = rows[0]["hooks"][0]
        require(rows == [{"hooks": [{"type": "command", "timeout": 2, "command": definition["command"]}]}]
                and shlex.split(definition["command"]) == ["/usr/bin/python3", "-I", str(src), "hook", provider])
        definition["command"] = f"/usr/bin/python3 -I {shlex.quote(str(MOD / 'bridge.py'))} hook {provider}"
    return entries


def launcher(cli):
    safe_path(cli)
    require(cli.name == "claude" and cli.is_file() and os.access(cli, os.X_OK),
            "Select the absolute path of a compatible Claude Code executable.")
    return ("#!/bin/sh\nset -eu\n"
            "if [ \"$#\" -ne 0 ]; then echo 'This launcher takes no arguments.' >&2; exit 2; fi\n"
            f"cd {shlex.quote(str(ROOT))}\n"
            f"exec {shlex.quote(str(cli))} --plugin-dir {shlex.quote(str(MOD))}\n").encode()


def merge(provider, data, record, removing):
    if removing and "hooks" not in data:
        return False
    wanted = groups(provider)
    before = encode(data)
    hooks = data.setdefault("hooks", {})
    require(isinstance(hooks, dict))
    for event, (entry,) in wanted.items():
        rows = hooks.get(event, [])
        require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows))
        if removing:
            if event in record["added"] and rows.count(entry) == 1:
                rows.remove(entry)
                if not rows and event in record["created"]:
                    del hooks[event]
            continue
        if entry in rows:
            require(rows.count(entry) == 1, "Duplicated integration hook. Review the project settings.")
            continue
        require("Integration-v1/ClaudeMod/bridge.py" not in str(rows),
                "A custom integration hook exists. Review it before adding another.")
        if event not in hooks and event not in record["created"]:
            record["created"].append(event)
        if event not in record["added"]:
            record["added"].append(event)
        hooks.setdefault(event, []).append(entry)
    if removing and not hooks and record["new_hooks"]:
        del data["hooks"]
    return before != encode(data)


def plan(args):
    removing = args.uninstall
    project = digest(os.fsencode(ROOT))
    raw, _ = read(RECEIPT)
    receipt = decode(raw) if raw is not None else {"project": project, "targets": {}, "files": {}}
    require(receipt["project"] == project, "Another checkout owns the private integration directory.")
    if removing and raw is None:
        return []
    updates = []

    def add(path, old, new, mode):
        if old != (new, mode):
            updates.append((path, old, (new, mode)))

    retain_runtime = False
    config_updates = []
    for provider, target in TARGETS.items():
        old = read(target)
        body = decode(old[0]) if old[0] is not None else {}
        record = receipt["targets"].setdefault(provider, {
            "new_file": old[0] is None, "new_hooks": "hooks" not in body,
            "created": [], "added": []
        })
        if removing and old[0] is None:
            continue
        changed = merge(provider, body, record, removing)
        if removing and "Integration-v1/ClaudeMod/bridge.py" in str(body):
            retain_runtime = True
        if changed:
            new = (None, None) if removing and not body and record["new_file"] else (encode(body), old[1] or 0o600)
            config_updates.append((target, old, new))

    if removing:
        updates.extend(config_updates)
    for path in [MOD / name for name in RUNTIME] + [LAUNCHER]:
        name = str(path.relative_to(BASE))
        old = read(path)
        previous = receipt["files"].get(name)
        if removing:
            if old[0] is not None and previous == digest(old[0]) and (path == LAUNCHER or not retain_runtime):
                add(path, old, None, None)
            continue
        if path == LAUNCHER:
            if not args.claude_cli:
                if previous:
                    require(old[0] is not None and digest(old[0]) == previous and old[1] == 0o700,
                            "Launcher changed or missing. Review it before reinstalling.")
                continue
            content, mode = launcher(args.claude_cli), 0o700
        else:
            content, mode = read(SOURCE / path.relative_to(MOD))[0], 0o600
            require(content, "Missing plugin runtime input.")
        if old[0] is not None:
            if previous is None:
                require(old == (content, mode), "An unmanaged file exists. No automatic overwrite.")
                continue
            require(previous == digest(old[0]), "A managed file changed. Review the private copy.")
        add(path, old, content, mode)
        receipt["files"][name] = digest(content)
    if not removing:
        updates.extend(config_updates)
    old = read(RECEIPT)
    require(old[0] == raw, "Receipt changed during inspection.")
    add(RECEIPT, old, None if removing else encode(receipt), None if removing else 0o600)
    return updates


def check_dirs(create=False):
    directories = [BASE, MOD, MOD / ".claude-plugin", MOD / "hooks",
                   *(target.parent for target in TARGETS.values())]
    for folder in directories:
        safe_path(folder)
        if not folder.exists() and create:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if folder.exists():
            info = folder.lstat()
            mask = 0o077 if BASE == folder or BASE in folder.parents else 0o022
            require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & mask,
                    "The integration needs user-owned directories with private write access.")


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
        check_dirs(create=True)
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
    parser.add_argument("--claude-cli", type=Path, help="optional absolute path for the zero-argument launcher")
    args = parser.parse_args()
    require(not args.uninstall or args.claude_cli is None, "Uninstall needs no CLI.")
    require(ROOT.is_dir() and HOME.is_dir() and HOME != ROOT)
    safe_path(ROOT)
    safe_path(HOME)
    os.umask(0o077)
    fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_dirs()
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
