"""Verify public v0.6.10 RAM/flash records or extract them from four clean IDF builds."""

import argparse
import configparser
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from tools.repro.firmware import build as fw  # noqa: E402

SNAPSHOT = HERE / "memory.json"
RECORDS_SHA256 = {
    "builds.txt": "8fd4b49ee665c4bf05f162f51decea856b5385ec7869fbafe15d21dbf17c9497",
    "assembly-D-inputs.sha256": "ac0c68a500357a7ac6266f27e2ee200f8fd07fc9431071d2594e5d3770ecd2bf",
    "profiles.sha256": "bcd7e10cd8e688798d3a29c3e3e3316f33c8fb88013b262e326e2c5a9115a6a9",
}
SNAPSHOT_SHA256 = "0279d3f9c5c974a805cff82ee35c71b3da57d4fdf07b600e562c2c54b3c6f297"
HARDWARE = dict(
    cpu_mhz=160,
    cores=2,
    tick_hz=1000,
    main_core=0,
    wifi_core=0,
    main_stack_config_bytes=8192,
    main_stack_request_bytes=8704,
    psram_enabled=False,
    flash_bytes=8388608,
    flash_mhz=80,
    flash_mode="DIO",
    trace_enabled=False,
    runtime_stats_enabled=False,
)
RX = dict(
    rate_hz=32000,
    channels=1,
    bits=32,
    dma_descriptors=6,
    frames_per_descriptor=240,
    payload_bytes=5760,
    block_frames=512,
    block_bytes=2048,
)
TX = dict(
    rate_hz=48000, channels=2, bits=16, dma_descriptors=4, frames_per_descriptor=240, payload_bytes=3840
)
RMT = dict(symbols=1024, symbol_bytes=4, payload_bytes=4096, queue_depth=1)
TASKS = dict(
    main=dict(priority=1, core=0, stack_bytes=8704),
    mic=dict(priority=5, core=None, stack_bytes=3072),
    speaker=dict(priority=4, core=None, stack_bytes=4096, voice_stack_bytes=10240),
)
DIRAM = 341760
IRAM = 16384
SECTIONS = (
    ".iram0.vectors",
    ".iram0.text",
    ".iram0.data",
    ".iram0.bss",
    ".dram0.data",
    ".dram0.bss",
    ".noinit",
    ".flash.text",
    ".flash.rodata",
    ".flash.appdesc",
    ".flash.tdata",
)
SYMBOLS = {b"grb", b"block$0", b"recording", b"filter", b"zeros$1"}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def references():
    for file, checksum in RECORDS_SHA256.items():
        require(fw.digest(fw.RECORD / file) == checksum, "release record changed")
    records = configparser.ConfigParser()
    records.read_string((fw.RECORD / "builds.txt").read_text().split("\n", 1)[1])
    require(set(records.sections()) == fw.PROFILES.keys(), "profile inventory")
    for manifest in ("assembly-D-inputs", "profiles"):
        for line in (fw.RECORD / (manifest + ".sha256")).read_text().splitlines():
            digest, path = line.split(maxsplit=1)
            require(fw.digest(fw.SOURCE / path) == digest, "firmware source changed")
    return records


def configuration(path, expected):
    # Only parse exact, clean public reference configurations. Never log raw lines.
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, "sdkconfig is not the public clean profile")
    settings = {
        "ESP_DEFAULT_CPU_FREQ_MHZ": "160",
        "FREERTOS_HZ": "1000",
        "FREERTOS_NUMBER_OF_CORES": "2",
        "ESP_MAIN_TASK_AFFINITY": "0x0",
        "ESP_MAIN_TASK_STACK_SIZE": "8192",
        "ESP_WIFI_TASK_PINNED_TO_CORE_0": "y",
        "LIBC_PICOLIBC": "y",
        "ESPTOOLPY_FLASHSIZE": '"8MB"',
    }
    lines = set(data.splitlines())
    for key, value in settings.items():
        require(f"CONFIG_{key}={value}".encode() in lines, key)
    for key in (
        "SPIRAM",
        "FREERTOS_UNICORE",
        "FREERTOS_GENERATE_RUN_TIME_STATS",
        "FREERTOS_USE_TRACE_FACILITY",
    ):
        require(f"# CONFIG_{key} is not set".encode() in lines, key)
    require(b"CONFIG_LIBC_NEWLIB_NANO_FORMAT=y" not in lines, "main stack allowance")


def elf_info(data):
    """Read ELF32 Xtensa sections and only the five public buffer symbols."""
    require(
        data[:6] == b"\x7fELF\x01\x01" and struct.unpack_from("<H", data, 18)[0] == 94,
        "expected little-endian Xtensa ELF32",
    )
    table = struct.unpack_from("<I", data, 32)[0]
    size, count, names = struct.unpack_from("<HHH", data, 46)
    require(size == 40 and 0 < names < count, "section table")
    rows = [struct.unpack_from("<10I", data, table + size * i) for i in range(count)]

    def text(index, offset):
        start = rows[index][4] + offset
        return data[start : data.index(b"\0", start)]

    headers = {text(names, row[0]).decode("ascii"): row for row in rows}
    sections = {name: headers[name][5] for name in SECTIONS}
    symtab = headers[".symtab"]
    require(symtab[9] == 16, "ELF symbol width")
    buffers = {}
    for pos in range(symtab[4], symtab[4] + symtab[5], symtab[9]):
        offset, _, length, _, _, idx = struct.unpack_from("<IIIBBH", data, pos)
        name = text(symtab[6], offset)
        if name in SYMBOLS:
            target = b".flash.rodata" if name == b"zeros$1" else b".dram0.bss"
            require(text(names, rows[idx][0]) == target, "buffer placement")
            buffers[name.decode("ascii")] = length
    return sections, buffers


def map_check(path, sections):
    text = path.read_text(encoding="utf-8")
    for section, size in sections.items():
        row = re.search(r"^" + re.escape(section) + r"\s+0x[0-9a-f]+\s+(0x[0-9a-f]+)", text, re.M)
        require(row and int(row[1], 16) == size, f"map/ELF disagreement in {section}")
    for region, expected in (("dram0_0_seg", DIRAM), ("iram0_0_seg", DIRAM + IRAM)):
        row = re.search(r"^" + region + r"\s+0x[0-9a-f]+\s+(0x[0-9a-f]+)", text, re.M)
        require(row and int(row[1], 16) == expected, region)


def summary(name, ref, sections, buffers):
    speaker = name in ("speaker", "voice")
    voice = name == "voice"
    expected = {"grb": 228, "block$0": RX["block_bytes"]}
    if speaker:
        expected["zeros$1"] = 960
    if voice:
        expected.update(recording=64000, filter=72)
    require(buffers == expected, f"{name} audio or LED buffers")
    require(set(sections) == set(SECTIONS) and not sections[".noinit"], "section inventory")
    require(all(type(n) is int and n >= 0 for n in sections.values()), "section size")
    data, bss = sections[".dram0.data"], sections[".dram0.bss"]
    code = sum(size for key, size in sections.items() if key.startswith(".iram0."))
    # DIRAM is shared. The first IRAM-only 16 KiB are accounted for separately.
    used = data + bss + code - IRAM
    require(code >= IRAM and 0 < used <= DIRAM, "internal memory size")
    app = int(ref["app_bytes"])
    partition = int(ref["app_partition_bytes"])
    require(partition - app == int(ref["app_free_bytes"]) >= 0, "application partition")
    stacks = TASKS["main"]["stack_bytes"] + TASKS["mic"]["stack_bytes"]
    if speaker:
        stacks += TASKS["speaker"]["voice_stack_bytes" if voice else "stack_bytes"]
    audio = RX["payload_bytes"] + (TX["payload_bytes"] if speaker else 0)
    return dict(
        app_bytes=app,
        app_partition_bytes=partition,
        app_free_bytes=partition - app,
        dram_data_bytes=data,
        dram_bss_bytes=bss,
        dram_static_bytes=data + bss,
        diram_total_bytes=DIRAM,
        diram_used_bytes=used,
        diram_free_bytes=DIRAM - used,
        iram_dedicated_bytes=IRAM,
        iram_shared_bytes=code - IRAM,
        recording_bytes=buffers.get("recording", 0),
        task_stack_request_bytes=stacks,
        i2s_dma_payload_bytes=audio,
        rmt_dma_payload_bytes=RMT["payload_bytes"],
        dma_payload_bytes=audio + RMT["payload_bytes"],
        sections=sections,
        symbols=buffers,
    )


def extract(part, name, ref):
    configuration(part / "sdkconfig", ref["sdkconfig_sha256"])
    table = (part / fw.FILES["0x8000"]).read_bytes()
    require(fw.digest(table) == ref["partition_table_sha256"], "partition table")
    factory = [
        struct.unpack_from("<II", table, i + 4)
        for i in range(0, len(table), 32)
        if table[i : i + 3] == b"\xaa\x50\x00"
    ]
    require(factory == [(0x10000, int(ref["app_partition_bytes"]))], "factory partition")
    path = part / fw.FILES["0x10000"]
    elf = path.with_suffix(".elf").read_bytes()
    app = path.read_bytes()
    require(
        len(app) == int(ref["app_bytes"])
        and app[176:208].hex() == fw.digest(elf)
        and hashlib.sha256(app[:-32]).digest() == app[-32:],
        "app/ELF binding",
    )
    if fw.digest(app) == ref["app_sha256"]:
        require(fw.digest(elf) == ref["app_elf_sha256"], "released ELF")
    else:
        # Fresh builds may have different timestamps and ELF digests.
        fw.match_original(path, name, ref, True)
    sections, buffers = elf_info(elf)
    map_check(path.with_suffix(".map"), sections)
    return summary(name, ref, sections, buffers)


def assemble(records):
    return dict(
        schema=1,
        version=fw.RELEASE,
        idf=fw.IDF,
        target="esp32s3",
        hardware=HARDWARE,
        tasks=TASKS,
        i2s_rx=RX,
        i2s_tx=TX,
        rmt_tx=RMT,
        profiles=records,
        runtime_measured=False,
    )


def verify(snapshot, root=None, profile=None):
    refs = references()
    require(profile is None or (root is not None and profile in fw.PROFILES), "unknown profile")
    recorded = json.dumps(snapshot, sort_keys=True, allow_nan=False).encode()
    require(fw.digest(recorded) == SNAPSHOT_SHA256, "memory snapshot changed")
    reports = {}
    for name in fw.PROFILES:
        row = snapshot["profiles"][name]
        reports[name] = (
            extract(root / name, name, refs[name])
            if root is not None and profile in (None, name)
            else summary(name, refs[name], row["sections"], row["symbols"])
        )
    require(snapshot == assemble(reports), "published memory snapshot mismatch")
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-root", type=Path, help="parent of stock, led-test, speaker and voice builds"
    )
    parser.add_argument("--profile", choices=fw.PROFILES, help="check a single build before cleanup")
    parser.add_argument("--emit", action="store_true", help="print the clean snapshot to stdout")
    args = parser.parse_args()
    if args.emit and not args.build_root:
        parser.error("--emit requires --build-root")
    if args.profile and (args.emit or not args.build_root):
        parser.error("--profile requires --build-root and cannot be combined with --emit")
    try:
        if args.emit:
            refs = references()
            result = assemble({n: extract(args.build_root / n, n, refs[n]) for n in fw.PROFILES})
            print(json.dumps(result, indent=2, allow_nan=False))
        else:
            verify(json.loads(SNAPSHOT.read_text()), args.build_root, args.profile)
            print(
                "PASS",
                "ELF, map, binary and configuration"
                if args.build_root
                else "snapshot arithmetic and sources",
                args.profile or "all profiles",
            )
    except (OSError, ValueError, KeyError, IndexError, struct.error) as exc:
        # Avoid echoing arbitrary configuration data or machine-specific paths.
        parser.error(
            str(exc)
            if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError)
            else "missing or malformed build inputs"
        )


if __name__ == "__main__":
    main()
