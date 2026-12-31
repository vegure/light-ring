"""Helper-side tests. Only synthetic JSON and a new, private temporary home."""
import json
import os
from pathlib import Path
import io
import runpy
import shlex
import stat
import subprocess
import tempfile
import unittest
import uuid
from unittest import mock

HELPER = Path(__file__).resolve().parents[1] / "Codex" / "bridge.py"
SID = "abcdefab-4444-4444-8888-001122334455"


class HookAdapter(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.path = self.home / "Library/Application Support/LightRing/Bridge-v1"
        self.path.mkdir(mode=0o700, parents=True)
        (self.path / "active").write_text(SID.upper())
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
                       {"session_id":None}, {"hook_event_name":"SubagentStop"}, {"cwd":99},
                       {"hook_event_name":"StopFailure"}, {"prompt":"a" * 1_048_576}]:
            self.assertEqual(self.run_cli("hook", "codex", row=dict(self.record, **fields)), "")
        self.assertEqual(self.records(), [])

    def test_no_connection_no_storage(self):
        pulse = self.path / "active"
        os.utime(pulse, (1, 1))
        self.run_cli("hook", "codex")
        pulse.unlink()
        self.run_cli("hook", "codex")
        self.assertEqual(self.records(), [])

    def test_observation_contains_no_usage_or_folder(self):
        (self.path / "active").write_text("observe:" + SID.upper())
        row = dict(self.record, hook_event_name="SessionStart", source="startup", model="example-only",
                   permission_mode="default", session_title="do not copy",
                   rate_limits={"five_hour": {"used_percentage": 32.1}})
        self.assertEqual(self.run_cli("hook", "codex", row=row), "")
        file, = self.records()
        self.assertEqual(file.name, f"codex-hook-{SID}.json")
        self.assertEqual(set(json.loads(file.read_bytes())), {"id", "at", "kind", "event"})

    def test_invalid_and_changed_generation_does_not_record(self):
        pulse = self.path / "active"
        for active in (SID, "test", SID.upper()+"\n", ""):
            pulse.write_text(active)
            self.run_cli("hook", "codex")
        with mock.patch.dict(os.environ, {"HOME": str(self.home)}, clear=True):
            observe = runpy.run_path(str(HELPER))["observe"]
        source = mock.Mock(buffer=io.BytesIO(json.dumps(self.record).encode()))
        with mock.patch("sys.stdin", source), mock.patch.dict(
                observe.__globals__, heartbeat=mock.Mock(side_effect=[SID.upper(), "observe:" + SID.upper()])):
            observe()
        self.assertEqual(self.records(), [])

    def test_turn_reference_is_local_to_one_observation(self):
        active = self.path / "active"
        active.write_text("observe:" + SID.upper())
        row = dict(self.record, turn_id="private-turn", prompt="not part of status")
        self.run_cli("hook", "codex", row=row)
        file, = self.records()
        first = json.loads(file.read_text())["turn"]
        start = json.loads(file.read_text())["at"]
        self.run_cli("hook", "codex", row=dict(row, hook_event_name="PermissionRequest",
                                              tool_input="do not keep"))
        row.update(hook_event_name="Stop", last_assistant_message="do not keep")
        self.run_cli("hook", "codex", row=row)
        saved = json.loads(file.read_text())
        self.assertEqual(set(saved), {"id", "kind", "event", "at", "turn", "beganAt"})
        self.assertEqual(saved["turn"], first)
        self.assertEqual(saved["beganAt"], start)
        self.assertNotIn("private-turn", file.read_text())
        self.run_cli("hook", "codex", row=dict(row, turn_id="next"))
        self.assertNotEqual(first, json.loads(file.read_text())["turn"])
        self.assertNotIn("beganAt", json.loads(file.read_text()))
        active.write_text("observe:" + str(uuid.uuid4()).upper())
        self.run_cli("hook", "codex", row=row)
        self.assertNotEqual(first, json.loads(file.read_text())["turn"])
        self.assertNotIn("beganAt", json.loads(file.read_text()))

    def test_codex_compact_keeps_current_state_and_session_end_clears_it(self):
        (self.path / "active").write_text("observe:" + SID.upper())
        row = dict(self.record, session_id=SID.upper(), hook_event_name="SessionStart",
                   source="startup", model="example-only", permission_mode="default")
        self.run_cli("hook", "codex", row=row)
        file, = self.records()
        self.assertEqual(json.loads(file.read_text())["id"], SID)
        self.run_cli("hook", "codex", row=dict(self.record, hook_event_name="PostToolUse",
                                              tool_name="example", tool_response="do not copy"))
        saved = file.read_bytes()
        self.assertEqual(set(json.loads(saved)), {"id", "at", "kind", "event"})
        self.assertEqual(json.loads(saved)["event"], "PostToolUse")
        self.run_cli("hook", "codex", row=dict(row, source="compact"))
        self.assertEqual(file.read_bytes(), saved)
        self.run_cli("hook", "codex", row=dict(self.record, hook_event_name="SessionEnd", reason="exit"))
        self.assertEqual(self.records(), [])
        self.run_cli("hook", "codex", row=dict(row, source="compact"))
        self.assertEqual(self.records(), [])

    def test_config_only_writes_stdout(self):
        fragment = json.loads(self.run_cli("config", "codex"))
        self.assertEqual(set(fragment), {"hooks"})
        self.assertEqual(set(fragment["hooks"]), {"SessionStart", "SessionEnd", "UserPromptSubmit",
                                                   "PostToolUse", "PermissionRequest", "Stop", "Interrupt"})
        for groups in fragment["hooks"].values():
            hook = groups[0]["hooks"][0]
            self.assertEqual(shlex.split(hook["command"]), ["/usr/bin/python3", "-I", str(HELPER), "hook", "codex"])
            self.assertEqual(hook["timeout"], 2)
        self.assertFalse((self.home / ".codex").exists())
        self.assertFalse((self.home / ".claude").exists())

    def test_retired_commands_rejected_without_side_effects(self):
        for args in [("hook", "claude"), ("config", "claude"), ("config", "claude-status"),
                     ("lease",), ("receive", SID, SID), ("status",)]:
            result = subprocess.run(["/usr/bin/python3", "-I", str(HELPER), *args], cwd=self.home,
                                    env={"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
                                    input=json.dumps(self.record).encode(), capture_output=True, timeout=4)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")
            self.assertEqual(self.records(), [])


if __name__ == "__main__":
    unittest.main()
