"""Control-flow counts for three audio kernels in the actual Xtensa builds.

Only store loop/control summaries and call names. No ELF bytes, addresses, build
paths or assembler listings are needed to re-evaluate these small fixed loops.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess

from probes import FW, HERE

PLAN = HERE / "inputs/xtensa.json"
KERNELS = {"lr_audio_rms": ("stock", "voice"),
           "lr_voice_sample": ("voice",), "lr_speaker_frames": ("voice",)}
# One microphone block, one output sample, one 5 ms output transfer.
TRIPS = {"lr_audio_rms": [512, 512], "lr_voice_sample": [4, 16], "lr_speaker_frames": [120]}


def capture(tool, binary, fn):
    raw = subprocess.check_output([tool, "-d", "--disassemble=" + fn, str(binary)], text=True)
    records = []
    for line in raw.splitlines():
        m = re.match(r"^([0-9a-f]+):\s+[0-9a-f]+\s+(\S+)\s*(.*)$", line)
        if m:
            records.append((int(m[1], 16), m[2], m[3]))
    if not records or records[0][1] != "entry":
        raise ValueError("missing kernel " + fn)
    address = {v[0]: i for i,v in enumerate(records)}
    edges = {}
    # Keep only control transfers. Within each straight-line segment the
    # instruction count is the difference between two instruction indices.
    for idx, (pc, op, args) in enumerate(records):
        if op.startswith("retw"):
            edges[str(idx)] = ["return"]
            break
        if op.startswith("call"):
            target = records[idx-1][2] if op.startswith("callx") else args
            symbol = re.findall(r"<([a-zA-Z_]\w*)>", target)
            if not symbol or symbol[-1] not in {
                "__floatsidf", "__floatunsidf", "__adddf3", "__subdf3", "__muldf3",
                "__divdf3", "__truncdfsf2", "sqrt", "lr_mulaw"
            }:
                raise ValueError("unexpected call in " + fn)
            edges[str(idx)] = ["call", symbol[-1]]
            continue
        if op != "j" and not op.startswith("b"):
            continue
        match = re.search(r"\b([0-9a-f]+) <", args)
        if not match:
            raise ValueError("missing branch destination")
        dest = int(match[1],16)
        if op == "beqz" and fn == "lr_audio_rms":
            # This path checks n == 0. The real driver always supplies 512 here.
            edges[str(idx)] = ["nonempty"]
        elif op == "j":
            edges[str(idx)] = ["jump", address[dest]]
        elif dest < pc and op in ("bltu", "blti", "bgeu"):
            edges[str(idx)] = ["repeat", address[dest]]
        elif op == "bgeu" and fn == "lr_voice_sample" and address[dest] == idx + 2:
            edges[str(idx)] = ["optional-carry", idx+2]
        else:
            raise ValueError("unsupported branch in " + fn)
    return edges


def path(edges, trips, carry=False):
    flow = {int(k): v for k,v in edges.items()}
    taken = {key: n for key,n in zip(sorted(k for k,v in flow.items() if v[0]=="repeat"),
                                    trips, strict=True)}
    calls = Counter()
    pc = count = 0
    while count < 100000:
        idx = min(i for i in flow if i >= pc)
        count += idx - pc + 1
        op, *args = flow[idx]
        pc = idx + 1
        if op == "return":
            if any(taken.values()):
                raise ValueError("unexpected early return")
            return {"instructions_excluding_callees":count, "calls":dict(sorted(calls.items()))}
        if op == "call":
            calls[args[0]] += 1
        elif op == "repeat":
            if taken[idx] > 0:
                taken[idx] -= 1
                pc = args[0]
        elif op == "jump" or (op == "optional-carry" and not carry):
            pc = args[0]
        elif op not in ("optional-carry","nonempty"):
            raise ValueError("unknown control-flow operator")
    raise ValueError("invalid loop plan")


def metrics(plan):
    result = {}
    for key, flow in plan.items():
        profile, name = key.split(".")
        trips = TRIPS[name]
        if profile not in KERNELS[name]:
            raise ValueError("unexpected profile")
        a = path(flow, trips)
        b = path(flow, trips, carry=True)
        result[key] = {"trips":trips, "min":a["instructions_excluding_callees"],
                        "max":b["instructions_excluding_callees"], "calls":a["calls"]}
    return result


def extract(root, tool, require_original):
    manifest = (FW / "validation-v0.6.10/builds.txt").read_text("utf-8")
    control = {}
    for name, profiles in KERNELS.items():
        for profile in profiles:
            binary = root / profile / "light_ring.elf"
            section = manifest.split("[" + profile + "]")[1]
            original = re.search(r"app_elf_sha256 = ([0-9a-f]{64})", section)[1]
            if require_original and hashlib.sha256(binary.read_bytes()).hexdigest() != original:
                raise ValueError("requires original release ELF for a new reference")
            control[profile + "." + name] = capture(tool, binary, name)
    return control


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--objdump", default="xtensa-esp32s3-elf-objdump")
    ap.add_argument("--write", type=Path, help="new control-flow summary, original ELF files only")
    args = ap.parse_args()
    decoded = extract(args.root, args.objdump, bool(args.write))
    stats = metrics(decoded)
    if args.write:
        with args.write.open("x", encoding="utf-8") as f:
            f.write(json.dumps(decoded, indent=2) + "\n")
    elif decoded != json.loads(PLAN.read_text("utf-8")):
        raise SystemExit("Compiled control-flow summaries differ")
    print(json.dumps(stats))
