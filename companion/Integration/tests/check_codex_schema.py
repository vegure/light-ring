#!/usr/bin/python3
"""Optional local compatibility check. Only runs generate-json-schema with an empty home."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(binary):
    with tempfile.TemporaryDirectory(prefix="ring-schema-") as tmp:
        root = Path(tmp)
        config, output = root / "config", root / "schema"
        config.mkdir()
        result = subprocess.run([str(binary), "app-server", "generate-json-schema", "--out", str(output)],
                                cwd=root, env={"HOME": tmp, "CODEX_HOME": str(config), "TMPDIR":tmp,
                                               "PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=45)
        if result.returncode != 0:
            raise RuntimeError("Unable to generate the local Codex schema")

        def load(name):
            return json.loads((output / (name + ".json")).read_text())

        def fields(name, expected, definition=None):
            data = load(name)
            if definition:
                data = data["definitions"][definition]
            if not set(expected) <= set(data["properties"]):
                raise RuntimeError(f"Missing fields in {name} {definition or ''}")

        requests = {row["properties"]["method"]["enum"][0] for row in load("ClientRequest")["oneOf"]}
        if not {"initialize", "thread/list", "thread/read", "thread/loaded/list", "account/rateLimits/read"} <= requests:
            raise RuntimeError("Missing Codex App Server methods")
        fields("v1/InitializeParams", ["clientInfo"])
        fields("v2/ThreadListParams", ["includedThreadIds", "currentAccountOnly", "useStateDbOnly", "sortKey", "limit"])
        fields("v2/ThreadListResponse", ["id", "cwd", "status"], "Thread")
        fields("v2/ThreadReadParams", ["threadId", "includeTurns"])
        fields("v2/ThreadReadResponse", ["id", "ephemeral", "parentThreadId", "status"], "Thread")
        fields("v2/ThreadLoadedListResponse", ["data"])
        fields("ClientRequest", ["excludeResetCreditDetails"], "GetAccountRateLimitsParams")
        flags = load("v2/ThreadReadResponse")["definitions"]["ThreadActiveFlag"]["enum"]
        if not {"waitingOnApproval", "waitingOnUserInput"} <= set(flags):
            raise RuntimeError("Missing active thread flags")
        fields("v2/GetAccountRateLimitsResponse", ["rateLimits", "rateLimitsByLimitId"])
        fields("v2/GetAccountRateLimitsResponse", ["usedPercent", "resetsAt", "windowDurationMins"], "RateLimitWindow")
        fields("v2/AccountRateLimitsUpdatedNotification", ["rateLimits"])
        update = load("v2/AccountUpdatedNotification")
        if "reason" in update["properties"]:
            reasons = update["definitions"]["AccountUpdateReason"]["enum"]
            if "workspaceRoutingReady" not in reasons:
                raise RuntimeError("Check the current account routing notification contract")
        print("PASS · Codex App Server local JSON schema (no provider connection)")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) == 2 else shutil.which("codex")
    if not path or not Path(path).is_absolute():
        raise SystemExit("usage: check_codex_schema.py /absolute/path/to/codex")
    check(path)
