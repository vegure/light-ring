"""Only temporary checkouts, fake CLIs and synthetic user data."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch


COMPANION = Path(__file__).resolve().parents[2]
EVENTS = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest", "PostToolUse", "Stop", "Interrupt")


def snapshot(directory):
    return {p.relative_to(directory).as_posix(): (p.read_bytes(), p.stat().st_mode)
            for p in directory.rglob("*") if p.is_file()}


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name).resolve()
        # The system Python launcher may keep its own xcrun_db in TMPDIR.
        self.base = work / "fixture"
        self.base.mkdir(mode=0o700)
        self.root = self.base / "Tester's project"
        self.home = self.base / "Synthetic user's home"
        self.runtime = self.home / "Library/Application Support/LightRing/Integration-v1"
        self.receipt = self.runtime / "install.json"
        self.bridge = self.runtime / "Codex/bridge.py"
        self.legacy = self.runtime / "ClaudeMod/bridge.py"
        self.codex = self.root / ".codex/hooks.json"
        self.other = self.root / ".claude/settings.local.json"
        self.installer = self.root / "companion/Scripts/install-integration.py"
        self.src = self.root / "companion/Integration/Codex/bridge.py"
        self.home.mkdir(mode=0o700)
        for path in (self.installer, self.src):
            path.parent.mkdir(parents=True)
            shutil.copy(COMPANION / path.relative_to(self.root / "companion"), path)
        self.env = dict(HOME=str(self.home), PATH="/usr/bin:/bin", TMPDIR=str(work) + "/")

    def invoke(self, *args, code=0):
        p = subprocess.run(["/usr/bin/python3", "-I", "-B", self.installer, *args],
                           cwd=self.root, env=self.env, capture_output=True, text=True, timeout=15)
        self.assertNotIn(str(self.base), p.stdout + p.stderr)
        self.assertNotIn("unrelated-private-text", p.stdout + p.stderr)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout

    def test_installed_codex_commands_filter_and_close_a_synthetic_session(self):
        self.invoke("--install")
        commands = json.loads(self.codex.read_bytes())["hooks"]
        state = self.runtime.parent / "Bridge-v1"
        state.mkdir(mode=0o700)
        pulse = state / "active"
        sid = "11111111-2222-3333-4444-555555555555"
        record = state / f"codex-hook-{sid}.json"
        order = ["SessionStart", "UserPromptSubmit", "PostToolUse", "PermissionRequest",
                 "Stop", "Interrupt", "SessionEnd"]
        self.assertEqual(set(commands), set(order))
        for event in order:
            pulse.write_text("observe:66666666-7777-8888-9999-AAAAAAAAAAAA")
            argv = shlex.split(commands[event][0]["hooks"][0]["command"])
            self.assertEqual(argv, ["/usr/bin/python3", "-I", str(self.bridge), "hook", "codex"])
            payload = {"session_id": sid, "hook_event_name": event, "source": "startup",
                       "cwd": str(self.root), "prompt": "synthetic-only", "tool_response": "synthetic-only"}
            result = subprocess.run(argv, cwd=self.root, env=self.env, input=json.dumps(payload), text=True,
                                    capture_output=True, check=True, timeout=8)
            self.assertEqual(result.stdout + result.stderr, "")
            if event == "SessionEnd":
                self.assertEqual(set(state.iterdir()), {pulse})
                continue
            row = json.loads(record.read_bytes())
            self.assertEqual(set(row), {"at", "id", "kind", "event"})
            self.assertEqual((row["id"], row["kind"], row["event"]), (sid, "hook", event))
            self.assertEqual(stat.S_IMODE(record.stat().st_mode), 0o600)

    def test_preview_install_idempotence_and_uninstall(self):
        before = snapshot(self.base)
        self.invoke()
        self.invoke("--check", code=1)
        self.assertEqual(before, snapshot(self.base))
        self.assertFalse(self.runtime.exists())
        self.invoke("--install")
        self.assertEqual(set(snapshot(self.runtime)), {"Codex/bridge.py", "install.json"})
        self.assertEqual(self.src.read_bytes(), self.bridge.read_bytes())
        self.assertEqual(stat.S_IMODE(self.bridge.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.bridge.stat().st_mode), 0o600)
        self.assertFalse(self.other.parent.exists() or self.legacy.parent.exists())
        baseline = snapshot(self.base)
        self.invoke("--check")
        self.assertIn("changed files 0", self.invoke("--install"))
        self.assertEqual(baseline, snapshot(self.base))
        self.invoke("--uninstall")
        self.assertEqual(before, snapshot(self.base))
        self.assertIn("changed files 0", self.invoke("--uninstall"))

    def legacy_install(self, launcher=True):
        # Reproduce only v1 ownership records and inert file contents.
        receipt = {"project": hashlib.sha256(os.fsencode(self.root)).hexdigest(), "targets": {}, "files": {}}
        self.runtime.mkdir(mode=0o700, parents=True)
        self.legacy.parent.mkdir(mode=0o700)
        names = ["ClaudeMod/bridge.py", "ClaudeMod/.claude-plugin/plugin.json",
                 "ClaudeMod/hooks/hooks.json", "ClaudeMod/hooks/register.js"]
        if launcher:
            names.append("claude-light-ring")
        for name in names:
            path = self.runtime / name
            path.parent.mkdir(mode=0o700, exist_ok=True)
            path.write_bytes(b"synthetic legacy content")
            path.chmod(0o700 if name == "claude-light-ring" else 0o600)
            receipt["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        for name, target, last in (("codex", self.codex, "Interrupt"), ("claude", self.other, "StopFailure")):
            events = list(EVENTS[:-1]) + [last]
            command = f"/usr/bin/python3 -I {shlex.quote(str(self.legacy))} hook {name}"
            entry = {"hooks": [{"type": "command", "timeout": 2, "command": command}]}
            target.parent.mkdir()
            target.write_text(json.dumps({"hooks": {e: [entry] for e in events}}, indent=4))
            receipt["targets"][name] = dict(new_file=True, new_hooks=True, created=events, added=events)
        self.receipt.write_text(json.dumps(receipt))
        self.receipt.chmod(0o600)

    def test_upgrade_preserves_trusted_commands_and_unowned_data(self):
        self.legacy_install()
        generated = self.legacy.parent / ".claude-plugin/types/test.d.ts"
        generated.parent.mkdir()
        generated.write_text("unrelated-private-text")
        data = json.loads(self.other.read_bytes())
        private = {"hooks": [{"command": "unrelated-private-text", "type": "command"}]}
        data["hooks"]["Stop"].append(private)
        data["statusLine"] = {"command": "original", "type": "command"}
        data["permissions"] = {"allow": []}
        self.other.write_text(json.dumps(data))
        before = snapshot(self.base)
        original = self.codex.stat()
        self.invoke()
        self.invoke("--check", code=1)
        self.assertEqual(before, snapshot(self.base))
        self.invoke("--install")
        self.assertEqual(self.codex.read_bytes(), before[self.codex.relative_to(self.base).as_posix()][0])
        self.assertEqual(original.st_ino, self.codex.stat().st_ino)
        self.assertEqual(self.src.read_bytes(), self.legacy.read_bytes())
        self.assertEqual(set(snapshot(self.runtime)),
                         {"ClaudeMod/bridge.py", "install.json", "ClaudeMod/.claude-plugin/types/test.d.ts"})
        saved = json.loads(self.receipt.read_text())
        self.assertEqual(saved["schema"], 2)
        self.assertEqual(set(saved["targets"]), {"codex"})
        self.assertEqual(set(saved["files"]), {"ClaudeMod/bridge.py"})
        self.assertEqual(saved["bridge"], "ClaudeMod/bridge.py")
        data["hooks"] = {"Stop": [private]}
        self.assertEqual(json.loads(self.other.read_bytes()), data)
        self.assertEqual(generated.read_text(), "unrelated-private-text")
        self.invoke("--check")
        self.assertIn("changed files 0", self.invoke("--install"))
        self.invoke("--uninstall")
        self.assertFalse(self.codex.exists() or self.legacy.exists() or self.receipt.exists())
        self.assertEqual(json.loads(self.other.read_bytes()), data)
        self.assertEqual(generated.read_text(), "unrelated-private-text")

    def test_legacy_uninstall_needs_neither_launcher_nor_client(self):
        self.legacy_install(launcher=False)
        self.invoke("--uninstall")
        self.assertFalse(self.other.exists() or self.codex.exists())
        self.assertEqual(snapshot(self.runtime), {})

    def test_upgrade_preserves_orphaned_unowned_file_and_ignores_unrelated_config(self):
        self.legacy_install(launcher=False)
        launcher = self.runtime / "claude-light-ring"
        launcher.write_bytes(b"unrelated-private-text")
        self.invoke("--install")
        self.assertFalse(self.other.exists())
        self.assertEqual(launcher.read_bytes(), b"unrelated-private-text")
        self.other.write_bytes(b"invalid unrelated JSON")
        self.invoke("--check")
        self.invoke("--uninstall")
        self.assertEqual(self.other.read_bytes(), b"invalid unrelated JSON")

    def test_ambiguous_or_edited_legacy_files_refuse_before_writing(self):
        self.legacy_install()
        data = json.loads(self.other.read_bytes())
        for kind in ("duplicate", "edited", "custom"):
            candidate = json.loads(json.dumps(data))
            row = candidate["hooks"]["Stop"][0]
            if kind == "duplicate":
                candidate["hooks"]["Stop"].append(row)
            elif kind == "edited":
                row["hooks"][0]["timeout"] = 10
            else:
                candidate["statusLine"] = {"command": str(self.legacy) + " status"}
            self.other.write_text(json.dumps(candidate))
            before = snapshot(self.base)
            self.invoke("--install", code=1)
            self.assertEqual(snapshot(self.base), before)
        self.other.write_text(json.dumps(data))
        (self.legacy.parent / "hooks/register.js").write_text("unrelated-private-text")
        before = snapshot(self.base)
        self.invoke("--install", code=1)
        self.assertEqual(snapshot(self.base), before)

    def test_unowned_or_malformed_receipt_cannot_direct_cleanup(self):
        self.legacy_install()
        saved = json.loads(self.receipt.read_bytes())
        for extra in ({"project": "another"}, {"schema": 3}, {"files": {"../other": "not a hash"}}):
            self.receipt.write_text(json.dumps(dict(saved, **extra)))
            before = snapshot(self.base)
            self.invoke("--install", code=1)
            self.invoke("--uninstall", code=1)
            self.assertEqual(snapshot(self.base), before)

    def test_merge_and_revoke_preserve_existing_and_later_edits(self):
        settings = {"statusLine": {"command": "original", "type": "command"},
                    "hooks": {"PreToolUse": [{"hooks": []}], "Stop": [], "SessionStart": [
                        {"hooks": [{"type": "command", "command": "unrelated-private-text"}]}]},
                    "permissions": {"allow": []}}
        self.codex.parent.mkdir()
        self.codex.write_text(json.dumps(settings))
        self.invoke("--install")
        now = json.loads(self.codex.read_text())
        self.assertEqual(len(now["hooks"]["SessionStart"]), 2)
        self.assertEqual(now["statusLine"], settings["statusLine"])
        now["permissions"]["deny"] = ["old"]
        self.codex.write_text(json.dumps(now))
        self.invoke("--uninstall")
        settings["permissions"]["deny"] = ["old"]
        self.assertEqual(json.loads(self.codex.read_text()), settings)

    def test_adopted_matching_entry_is_not_removed(self):
        self.invoke("--install")
        hook = json.loads(self.codex.read_bytes())["hooks"]["Stop"]
        self.invoke("--uninstall")
        existing = {"hooks": {"Stop": hook}}
        self.codex.write_text(json.dumps(existing))
        self.invoke("--install")
        self.invoke("--uninstall")
        self.assertEqual(existing, json.loads(self.codex.read_bytes()))
        self.assertTrue(self.bridge.is_file())
        prior = self.bridge.stat()
        self.invoke("--install")
        self.invoke("--check")
        self.assertTrue(json.loads(self.receipt.read_bytes())["external"])
        self.invoke("--uninstall")
        self.assertEqual(self.bridge.stat().st_ino, prior.st_ino)
        self.assertEqual(existing, json.loads(self.codex.read_bytes()))

    def test_unowned_helper_is_not_replaced_or_removed(self):
        self.runtime.mkdir(parents=True, mode=0o700)
        self.bridge.parent.mkdir(mode=0o700)
        self.bridge.write_bytes(self.src.read_bytes())
        self.bridge.chmod(0o600)
        self.invoke("--install")
        self.src.write_text(self.src.read_text() + "\n# update")
        before = snapshot(self.base)
        self.invoke("--install", code=1)
        self.assertEqual(snapshot(self.base), before)
        self.invoke("--uninstall")
        self.assertTrue(self.bridge.exists())
        self.assertFalse(self.codex.exists())
        self.invoke("--install", code=1)

    def test_upgrades_only_matching_private_copies(self):
        self.invoke("--install")
        source = self.src
        source.write_text(source.read_text() + "\n# update")
        self.invoke("--check", code=1)
        self.invoke("--install")
        dest = self.bridge
        self.assertEqual(dest.read_bytes(), source.read_bytes())
        dest.write_text("unrelated-private-text")
        edited = snapshot(self.base)
        self.invoke("--install", code=1)
        self.assertEqual(snapshot(self.base), edited)
        self.invoke("--uninstall")
        self.assertEqual(dest.read_text(), "unrelated-private-text")

    def test_linked_and_invalid_inputs_are_left_unmodified(self):
        self.codex.parent.mkdir()
        foreign = self.base / "do-not-replace"
        foreign.write_text("{}")
        self.codex.symlink_to(foreign)
        self.invoke("--install", code=1)
        self.assertTrue(self.codex.is_symlink())
        self.codex.unlink()
        os.link(foreign, self.codex)
        self.invoke("--install", code=1)
        self.assertEqual(foreign.read_text(), "{}")
        self.codex.unlink()
        for invalid in ('{"hooks":{}, "hooks":{}}', '{"hooks":{"Stop":true}}', 'not json'):
            self.codex.write_text(invalid)
            self.invoke("--install", code=1)
            self.assertEqual(self.codex.read_text(), invalid)
            self.assertFalse(self.runtime.exists())
        self.codex.unlink()
        self.invoke("--install", "--claude-cli", "removed", code=2)
        self.assertFalse(self.runtime.exists())

    def test_partial_commit_rolls_back(self):
        # Exercise transaction failure using a mocked private directory in this fixture.
        spec = importlib.util.spec_from_file_location("integration_test", self.installer)
        mod = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, self.env, clear=True):
            spec.loader.exec_module(mod)
        self.assertEqual(mod.HOME, self.home)
        self.assertEqual(mod.ROOT, self.root)
        self.codex.parent.mkdir()
        self.codex.write_bytes(b"{}")
        original = snapshot(self.base)
        first = (self.codex, mod.read(self.codex), (b'{"test":true}', 0o600))
        conflict = (self.src, (None, None), (b"wrong", 0o600))
        with self.assertRaises(mod.Refuse):
            mod.commit([first, conflict], install=False)
        self.assertEqual(original, snapshot(self.base))


if __name__ == "__main__":
    unittest.main()
