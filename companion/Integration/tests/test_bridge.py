"""Helper-side tests. Only synthetic JSON and a new, private temporary home."""
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import tempfile
import time
import unittest

HELPER = Path(__file__).resolve().parents[1] / "ClaudeMod" / "bridge.py"
SID = "abcdefab-4444-4444-8888-001122334455"


class HookAdapter(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.path = self.home / "Library/Application Support/LightRing/Bridge-v1"
        self.path.mkdir(mode=0o700, parents=True)
        (self.path / "active").write_text("test")
        self.record = {"session_id":SID, "hook_event_name":"UserPromptSubmit", "cwd":"/private/Example",
                       "prompt":"do not copy", "transcript_path":"/never/read", "payload":{"other":"private"}}

    def run_cli(self, *args, row=None):
        result = subprocess.run(["/usr/bin/python3", "-I", str(HELPER), *args], cwd=self.home,
                                env={"HOME":str(self.home), "TMPDIR":str(self.home) + "/", "PATH":"/usr/bin:/bin"},
                                input=json.dumps(row or self.record).encode(), capture_output=True, timeout=4)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        return result.stdout.decode()

    def records(self):
        return list(self.path.glob("*.json"))

    def test_hook_data_minimized_and_session_end(self):
        self.assertEqual(self.run_cli("hook", "codex"), "")
        output, = self.records()
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        snapshot = json.loads(output.read_text())
        self.assertEqual(set(snapshot), {"id", "kind", "folder", "at", "event"})
        self.assertEqual(snapshot["folder"], "Example")
        self.assertEqual(self.run_cli("hook", "codex", row=dict(self.record, hook_event_name="PermissionRequest")), "")
        self.assertEqual(json.loads(output.read_text())["event"], "PermissionRequest")
        self.run_cli("hook", "codex", row=dict(self.record, hook_event_name="SessionEnd"))
        self.assertEqual(self.records(), [])

    def test_ignores_agents_unrecognized_events_and_paths(self):
        for fields in [{"agent_id":"sub"}, {"parent_thread_id":"x"}, {"session_id":"../bad"},
                       {"session_id":None}, {"hook_event_name":"SubagentStop"}, {"cwd":99}]:
            self.assertEqual(self.run_cli("hook", "claude", row=dict(self.record, **fields)), "")
        self.assertEqual(self.records(), [])

    def test_usage_and_reset(self):
        limits = {"five_hour":{"used_percentage":32.5, "resets_at":time.time()+1800},
                  "seven_day":{"used_percentage":45, "resets_at":time.time()-10},
                  "spend_limit":{"used_percentage":90}}
        out = self.run_cli("status", row=dict(self.record, rate_limits=limits))
        self.assertIn("67.5%", out)
        file, = self.records()
        payload = json.loads(file.read_text())
        self.assertEqual(set(payload["rate_limits"]), {"five_hour"})
        self.assertNotIn("prompt", payload)
        self.assertIn("unavailable", self.run_cli("status"))
        self.assertEqual(json.loads(file.read_text())["rate_limits"], {})

    def test_no_connection_no_storage(self):
        pulse = self.path / "active"
        os.utime(pulse, (1, 1))
        self.run_cli("hook", "codex")
        pulse.unlink()
        self.run_cli("hook", "claude")
        self.assertEqual(self.run_cli("lease"), "")
        self.assertEqual(self.records(), [])

    def test_status_redraw_does_not_age_or_revive_reading(self):
        limits = {"five_hour": {"used_percentage": 15}, "seven_day": {"used_percentage": 10}}
        self.run_cli("status", row=dict(self.record, rate_limits=limits))
        path, = self.records()
        original = json.loads(path.read_text())
        self.run_cli("status", row=dict(self.record, rate_limits=limits))
        refreshed = json.loads(path.read_text())
        self.assertGreater(refreshed["at"], original["at"])
        self.assertEqual(refreshed["quotaAt"], original["quotaAt"])
        refreshed["quotaAt"] = time.time() - 601
        path.write_text(json.dumps(refreshed))
        self.assertIn("unavailable", self.run_cli("status", row=dict(self.record, rate_limits=limits)))
        self.assertEqual(json.loads(path.read_text())["quotaAt"], refreshed["quotaAt"])
        del limits["five_hour"]
        self.assertIn("unavailable", self.run_cli("status", row=dict(self.record, rate_limits=limits)))
        limits["seven_day"]["used_percentage"] = 21
        self.assertIn("79%", self.run_cli("status", row=dict(self.record, rate_limits=limits)))
        self.assertGreater(json.loads(path.read_text())["quotaAt"], original["quotaAt"])

    def test_authentication_failure_and_session_changes_invalidate(self):
        path = self.path / f"claude-reset-{SID}.json"
        for name in ("SessionStart", "StopFailure", "SessionEnd"):
            before = time.time()
            self.run_cli("hook", "claude", row=dict(self.record, hook_event_name=name,
                                                   error="authentication_failed", error_details="do not copy"))
            snapshot = json.loads(path.read_text())
            self.assertGreaterEqual(snapshot["invalidatedAt"], before)
            self.assertEqual(set(snapshot), {"at", "id", "kind", "invalidatedAt"})

    def test_config_only_writes_stdout(self):
        for name in ("claude", "claude-status", "codex"):
            fragment = json.loads(self.run_cli("config", name))
            self.assertEqual("statusLine" in fragment, name == "claude-status")
            hook = fragment["hooks"]["PermissionRequest"][0]["hooks"][0]
            self.assertEqual(shlex.split(hook["command"])[:4], ["/usr/bin/python3", "-I", str(HELPER), "hook"])
            self.assertEqual(hook["timeout"], 2)
        self.assertFalse((self.home / ".codex").exists())
        self.assertFalse((self.home / ".claude").exists())

    def test_regular_file_cannot_replay_command(self):
        lease = self.run_cli("lease").strip()
        file = self.path / f"send-{SID}-{lease}"
        file.write_text(json.dumps({"text":"test", "id":SID, "lease":lease, "expires":time.time()+2}))
        file.chmod(0o600)
        self.assertEqual(self.run_cli("receive", SID, lease), "")


if __name__ == "__main__":
    unittest.main()
