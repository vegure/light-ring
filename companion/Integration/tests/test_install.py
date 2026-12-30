"""Only temporary checkouts, fake CLIs and synthetic user data."""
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
FILES = (".claude-plugin/plugin.json", "bridge.py", "hooks/hooks.json", "hooks/register.js")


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
        self.launcher = self.runtime / "claude-light-ring"
        self.mod = self.runtime / "ClaudeMod"
        self.codex = self.root / ".codex/hooks.json"
        self.claude = self.root / ".claude/settings.local.json"
        self.installer = self.root / "companion/Scripts/install-integration.py"
        self.src = self.root / "companion/Integration/ClaudeMod"
        self.home.mkdir(mode=0o700)
        self.installer.parent.mkdir(parents=True)
        shutil.copy(COMPANION / "Scripts" / self.installer.name, self.installer)
        for file in FILES:
            target = self.src / file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(COMPANION / "Integration/ClaudeMod" / file, target)
        self.cli = self.home / "claude"
        self.cli.write_text("#!/bin/sh\nprintf '%s\\n' \"$PWD\" \"$#\" \"$@\"\n")
        self.cli.chmod(0o700)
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
            self.assertEqual(argv, ["/usr/bin/python3", "-I", str(self.mod / "bridge.py"), "hook", "codex"])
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

    def test_preview_install_launcher_and_retained_compiler_files(self):
        before = snapshot(self.base)
        self.invoke()
        self.invoke("--check", code=1)
        self.assertEqual(before, snapshot(self.base))
        self.assertFalse(self.runtime.exists())
        self.invoke("--install", "--claude-cli", self.cli)
        self.assertEqual(set(snapshot(self.mod)), set(FILES))
        for f in FILES:
            self.assertEqual((self.mod / f).read_bytes(), (self.src / f).read_bytes())
        self.assertEqual(stat.S_IMODE(self.mod.stat().st_mode), 0o700)
        for path, provider in [(self.codex, "codex"), (self.claude, "claude")]:
            settings = json.loads(path.read_bytes())
            self.assertEqual(set(settings), {"hooks"})
            self.assertGreaterEqual(len(settings["hooks"]), 5)
            for event in settings["hooks"].values():
                cmd = event[0]["hooks"][0]["command"]
                self.assertEqual(shlex.split(cmd),
                                 ["/usr/bin/python3", "-I", str(self.mod / "bridge.py"), "hook", provider])
        child = subprocess.run([self.launcher], cwd=self.home, env=self.env,
                               capture_output=True, text=True, check=True)
        self.assertEqual(child.stdout.splitlines(), [str(self.root), "2", "--plugin-dir", str(self.mod)])
        blocked = subprocess.run([self.launcher, "not-a-prompt"], env=self.env, capture_output=True)
        self.assertEqual(blocked.returncode, 2)
        self.assertFalse(blocked.stdout)
        generated = self.mod / ".claude-plugin/types/test.d.ts"
        generated.parent.mkdir()
        generated.write_text("unrelated-private-text")
        (self.mod / "tsconfig.json").write_text("{}")
        baseline = snapshot(self.base)
        self.invoke("--check")
        self.assertIn("changed files 0", self.invoke("--install", "--claude-cli", self.cli))
        self.assertEqual(baseline, snapshot(self.base))
        self.invoke("--uninstall")
        self.assertFalse(self.codex.exists() or self.claude.exists() or self.launcher.exists())
        self.assertEqual(generated.read_text(), "unrelated-private-text")
        self.assertTrue((self.mod / "tsconfig.json").is_file())
        self.assertIn("changed files 0", self.invoke("--uninstall"))

    def test_merge_and_revoke_preserve_existing_and_later_edits(self):
        settings = {"statusLine": {"command": "original", "type": "command"},
                    "hooks": {"PreToolUse": [{"hooks": []}], "Stop": [], "SessionStart": [
                        {"hooks": [{"type": "command", "command": "unrelated-private-text"}]}]},
                    "permissions": {"allow": []}}
        for path in (self.claude, self.codex):
            path.parent.mkdir()
            path.write_text(json.dumps(settings))
        self.invoke("--install")
        for path in (self.claude, self.codex):
            now = json.loads(path.read_text())
            self.assertEqual(len(now["hooks"]["SessionStart"]), 2)
            self.assertEqual(now["statusLine"], settings["statusLine"])
            now["permissions"]["deny"] = ["old"]
            path.write_text(json.dumps(now))
        self.invoke("--uninstall")
        settings["permissions"]["deny"] = ["old"]
        for path in (self.claude, self.codex):
            self.assertEqual(json.loads(path.read_text()), settings)

    def test_adopted_matching_entry_is_not_removed(self):
        self.invoke("--install")
        hook = json.loads(self.codex.read_bytes())["hooks"]["Stop"]
        self.invoke("--uninstall")
        existing = {"hooks": {"Stop": hook}}
        self.codex.write_text(json.dumps(existing))
        self.invoke("--install")
        self.invoke("--uninstall")
        self.assertEqual(existing, json.loads(self.codex.read_bytes()))
        self.assertTrue((self.mod / "bridge.py").is_file())

    def test_upgrades_only_matching_private_copies(self):
        self.invoke("--install")
        source = self.src / "hooks/register.js"
        source.write_text(source.read_text() + "\n// update")
        self.invoke("--check", code=1)
        self.invoke("--install")
        dest = self.mod / "hooks/register.js"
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
        self.invoke("--install", "--claude-cli", "relative/claude", code=1)
        self.invoke("--install", "--claude-cli", str(self.cli) + "\n", code=1)
        self.assertFalse(self.runtime.exists())

    def test_partial_commit_rolls_back(self):
        # Exercise transaction failure using a mocked private directory in this fixture.
        spec = importlib.util.spec_from_file_location("integration_test", self.installer)
        mod = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, self.env, clear=True):
            spec.loader.exec_module(mod)
        self.assertEqual(mod.HOME, self.home)
        self.assertEqual(mod.ROOT, self.root)
        self.claude.parent.mkdir()
        self.claude.write_bytes(b"{}")
        original = snapshot(self.base)
        first = (self.claude, mod.read(self.claude), (b'{"test":true}', 0o600))
        conflict = (self.cli, (None, None), (b"wrong", 0o600))
        with self.assertRaises(mod.Refuse):
            mod.commit([first, conflict], install=False)
        self.assertEqual(original, snapshot(self.base))


if __name__ == "__main__":
    unittest.main()
