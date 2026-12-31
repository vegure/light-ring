#!/usr/bin/python3 -I
"""Synthetic Codex/Claude executables. Used only from per-test temporary copies."""
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time

base = Path(__file__).parent
argv = sys.argv[1:]
one = "11111111-2222-3333-4444-555555555555"
two = "66666666-7777-8888-9999-aaaaaaaaaaaa"
private = "DO_NOT_PUBLISH"
wire_in, wire_out = sys.stdin.buffer, sys.stdout.buffer


def mode(path):
    return (base / path).exists()


def count(name):
    with (base / name).open("a") as f:
        f.write("1")


if mode("hang"):
    count("blocked")
    time.sleep(15)
if mode("bad"):
    print("invalid", private)
    sys.exit(0)
if mode("flood"):
    print("x" * 1_100_000)
    sys.exit(0)
if argv[0] == "queue":
    assert argv[:3] == ["queue", "--thread", one] and argv[3] == "--message" and len(argv) == 5
    (base / "delivery").write_text(argv[-1])
    sys.exit(0)
if argv[0] == "agents":
    assert argv == ["agents", "--json", "--all"]
    count("claude")
    if mode("slow-other"):
        # The panel must process the injected event before the test releases
        # this client. Leave a bounded escape path if the assertion fails.
        import select
        gate = os.open(base / "slow-other", os.O_RDWR)
        try:
            if not select.select([gate], [], [], 2.9)[0] or os.read(gate, 1) != b"x":
                sys.exit(1)
        finally:
            os.close(gate)
        count("other-finished")
    print(json.dumps([
        {"cwd": "/" + private + "/desk", "name": private, "sessionId": one,
         "kind": "interactive", "status": "idle", "startedAt": 1000, "pid": 22},
        {"cwd": "/projects/b", "name": private, "sessionId": two,
         "kind": "background", "state": "blocked", "status": "waiting",
         "waitingFor": "permission prompt", "startedAt": 1000, "pid": 21},
        {"id": "inactive", "state": "done", "startedAt": 0}
    ]))
    sys.exit(0)

assert argv[0] == "app-server"
shared = argv[1] == "proxy"
if mode("track-startup"):
    transport = "proxy" if shared else "stdio"
    # Latch before publishing the marker so a test can release the next launch.
    delayed = mode("delay-" + transport)
    count(transport + "-launch")
    if delayed:
        time.sleep(5)
if shared:
    if not mode("shared"):
        sys.exit(1)
    assert wire_in.readline().startswith(b"GET / HTTP/1.1")
    fields = {}
    while True:
        line = wire_in.readline()
        if not line.strip():
            break
        k, v = line.strip().split(b": ", 1)
        fields[k] = v
    challenge = fields[b"Sec-WebSocket-Key"] + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    accept = base64.b64encode(hashlib.sha1(challenge).digest())
    if mode("invalid_upgrade"):
        accept = b"invalid"
    wire_out.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n")
    wire_out.flush()
else:
    assert argv[1] == "--stdio"
    if mode("desktop"):
        assert os.environ["HTTPS_PROXY"] == "http://localhost:44555"
        assert "INTERNAL" not in os.environ
count("starts")


def read():
    if not shared:
        line = wire_in.readline()
        return json.loads(line) if line else None
    pair = wire_in.read(2)
    if not pair:
        return None
    opcode, length = pair
    assert length & 128
    length &= 127
    if length == 126:
        length, = struct.unpack("!H", wire_in.read(2))
    mask = wire_in.read(4)
    data = bytes(c ^ mask[i % 4] for i, c in enumerate(wire_in.read(length)))
    if opcode == 0x8A:
        assert data == b"ping"
        return read()
    assert opcode == 0x81
    return json.loads(data)


def frame(opcode, data):
    n = len(data)
    length = bytes([n]) if n < 126 else b"\x7e" + struct.pack("!H", n)
    wire_out.write(bytes([opcode]) + length + data)


write_lock = threading.RLock()
replaying = mode("turn-replay")
idle = {"type": "idle"}
running = {"type": "active", "activeFlags": []}
transitions = {
    b"A": (one, running), b"D": (one, idle), b"B": (two, running),
    b"P": (two, {"type": "active", "activeFlags": ["waitingOnApproval"]}),
    b"I": (two, idle),
}
replay_status = {}


def reply(message):
    data = json.dumps(message).encode()
    with write_lock:
        if shared:
            frame(0x01, data[:7])
            frame(0x89, b"ping")
            frame(0x80, data[7:])
        else:
            wire_out.write(data + b"\n")
        wire_out.flush()


def push_changes(fd):
    # Only the test driver writes to this private FIFO. Unsolicited WS
    # notifications arrive independently of metadata reads from the panel.
    while True:
        code = os.read(fd, 1)
        if not code:
            return
        if code == b"x":
            return os._exit(0)
        if code == b"u":
            reply({"method": "account/updated", "params": {}})
            continue
        if replaying:
            sid, state = transitions[code]
            # A previous Hook can trigger thread/read while this command is
            # in flight. Never let that reply expose the new phase first.
            with write_lock:
                reply({"method": "thread/status/changed", "params": {"threadId": sid, "status": state}})
                replay_status[sid] = state
            continue
        sid = one if code == b"a" else two
        current = mode("active-one" if sid == one else "active-two")
        flags = ["waitingOnApproval"] if mode("approval") else []
        state = {"type": "active", "activeFlags": flags} if current else {"type": "idle"}
        reply({"method": "thread/status/changed", "params": {"threadId": sid, "status": state}})


if shared and mode("events"):
    channel = os.open(base / "events", os.O_RDWR)
    threading.Thread(target=push_changes, args=(channel,), daemon=True).start()


def row(sid):
    flags = ["waitingOnApproval"] if mode("approval") else []
    return {"cwd": "/" + private + "/project", "id": sid, "sessionId": sid, "preview": private,
            "canAcceptDirectInput": not mode("indirect"),
            "status": {"type": "active", "activeFlags": flags} if sid == one else
                      {"type": "active", "activeFlags": ["waitingOnUserInput"]}}


initialized = False
while True:
    packet = read()
    if not packet:
        break
    method = packet["method"]
    if method == "initialize":
        assert packet["params"]["clientInfo"]["version"] == "0.7.0"
        result = {"userAgent": "test"}
    elif method == "initialized":
        initialized = True
        continue
    else:
        assert initialized
        if mode("logout"):
            reply({"method": "account/updated", "params": {}})
        if method == "thread/loaded/list":
            result = {"data": [one, two]}
            if mode("extra-root"):
                result["data"].append("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
            if mode("more-roots"):
                result["nextCursor"] = "more"
            if mode("broadcast"):
                reply({"method": "thread/status/changed", "params": {
                    "threadId": one, "status": {"type": "active", "activeFlags": []}}})
        elif method == "thread/read":
            assert packet["params"]["includeTurns"] is False
            if mode("delay-preflight"):
                count("preflight-started")
                time.sleep(2)
            result = {"thread": row(packet["params"]["threadId"])}
            if replaying:
                sid = packet["params"]["threadId"]
                with write_lock:
                    result["thread"].update(status=replay_status.get(sid, idle), ephemeral=True)
                    count("metadata")
                    reply({"id": packet["id"], "result": result})
                    if sid == two and replay_status.get(two) == idle:
                        (base / "idle-two-read").touch()
                continue
            if mode("empty"):
                count("metadata")
                result["thread"].update(status={"type": "idle"}, ephemeral=True)
                if packet["params"]["threadId"] == two:
                    if mode("terminal"):
                        result["thread"].update(ephemeral=False, preview="", createdAt=int(time.time()))
                    if mode("foreign"):
                        result["thread"]["ephemeral"] = False
                    if mode("child"):
                        result["thread"]["parentThreadId"] = one
                if mode("active-one" if packet["params"]["threadId"] == one else "active-two"):
                    flags = ["waitingOnApproval"] if mode("approval") else []
                    result["thread"].update(status={"type": "active", "activeFlags": flags}, preview=private)
        elif method == "thread/list":
            count("index-load")
            assert packet["params"]["limit"] <= 32
            assert packet["params"]["currentAccountOnly"] and packet["params"]["useStateDbOnly"]
            if packet["params"]["limit"] == 1:
                assert packet["params"]["includedThreadIds"] == [one]
                count("shared-check" if shared else "local-check")
                mismatch = mode("unmatched") or (mode("changed") and mode("quota"))
                result = {"data": [row(two if mismatch else one)]}
            else:
                if shared:
                    assert packet["params"]["includedThreadIds"] == [one, two]
                result = {"data": [] if mode("empty") else [row(one), row(two)]}
        elif method == "account/rateLimits/read":
            count("shared-query" if shared else "local-query")
            count("quota")
            if mode("legacy-params") and "params" in packet:
                reply({"id": packet["id"], "error": {"code": -32602, "message": "invalid params"}})
                continue
            if not mode("legacy-params"):
                assert packet["params"] == {"excludeResetCreditDetails": True}
            if mode("switch-account"):
                reply({"method": "account/updated", "params": {}})
            if mode("route-ready") or mode("unknown-reason"):
                reason = "unknown" if mode("unknown-reason") else "workspaceRoutingReady"
                reply({"method": "account/updated", "params": {"reason": reason}})
            if mode("delayed"):
                time.sleep(9)
            if mode("slow-quota"):
                time.sleep(3.25)
            result = {"rateLimitsByLimitId": {
                "codex": {"limitId": "codex", "primary": {"usedPercent": 25, "windowDurationMins": 300},
                          "secondary": {"usedPercent": 50, "windowDurationMins": 10080}},
                "other": {"primary": {"usedPercent": 3, "windowDurationMins": 30}}
            }}
        else:
            raise AssertionError(method)
    reply({"id": packet["id"], "result": result})
