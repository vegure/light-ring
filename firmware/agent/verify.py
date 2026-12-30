"""Build and verify the v0.7.0 Agent firmware offline. Never open a serial port."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/repro"))
from firmware.build import digest, require, run, sdk_environment  # noqa: E402


VERSION = "v0.7.0"
FILES = {
    "0x0": "bootloader/bootloader.bin",
    "0x8000": "partition_table/partition-table.bin",
    "0x10000": "light_ring_agent.bin",
}


def host(out, env):
    compiler = "/usr/bin/clang" if sys.platform == "darwin" else "cc"
    for key in ("CC", "CFLAGS", "CPPFLAGS", "CXXFLAGS", "LDFLAGS", "CMAKE_GENERATOR"):
        env.pop(key, None)
    run(["cmake", "-S", HERE / "test", "-B", "host", f"-DCMAKE_C_COMPILER={compiler}"], out, env)
    run(["cmake", "--build", "host", "-j2"], out, env)
    log = run(["ctest", "--test-dir", "host", "--no-tests=error", "--timeout", 180, "-V"],
              out, env, log=out / "host.log")
    suites = ["wire", "pixels", "gestures", "safety", "endurance"]
    require(all("PASS " + s in log for s in suites) and "2880000 ticks, 576000 VLED-on" in log,
            "incomplete controller test run")
    return suites


def copy_sources(src):
    """No user's sdkconfig, .git, old credentials, cache or sound files."""
    records = {}
    for pattern in ("agent/CMakeLists.txt", "agent/sdkconfig.defaults", "agent/main/CMakeLists.txt",
                    "agent/main/*.[ch]", "components/*/CMakeLists.txt",
                    "components/*/include/lr/*.h", "components/*/src/*.c",
                    "main/board.h", "main/drivers.h", "main/speaker.h"):
        for file in sorted(HERE.parent.glob(pattern)):
            name = file.relative_to(HERE.parent)
            if name.parts[0] == "components" and name.parts[1] not in {"agent", "core"}:
                continue
            records[name] = file
    for unit in ("adc", "board", "i2c_bus", "imu", "leds", "mag", "mic", "power_sleep", "storage"):
        name = Path("main", unit + ".c")
        records[name] = HERE.parent / name
    for name, file in records.items():
        require(not file.is_symlink() and file.resolve().is_relative_to(HERE.parent), name)
        target = src / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
    return {str(k): digest(src / k) for k in sorted(records)}


def verify(b, sdk):
    manifest = json.loads((b / "flasher_args.json").read_bytes())
    require(manifest["flash_files"] == FILES and manifest["flash_settings"] == {
        "flash_mode": "dio", "flash_size": "8MB", "flash_freq": "80m"
    }, "flash layout")
    raw = (b / FILES["0x8000"]).read_bytes()
    partitions = {}
    for start in range(0, len(raw), 32):
        row = raw[start:start + 32]
        if row[:2] != b"\xaa\x50":
            break
        name = row[12:28].split(b"\0")[0].decode()
        partitions[name] = [int.from_bytes(row[k:k + 4], "little") for k in (4, 8)]
    require(partitions == {"nvs": [0x9000, 0x6000], "phy_init": [0xf000, 0x1000],
                           "factory": [0x10000, 0x177000]}, "partition offsets")
    config = (b / "sdkconfig").read_text().splitlines()
    for flag in ("BT_NIMBLE_ENABLED=y", "BT_NIMBLE_SECURITY_ENABLE=y", "BT_NIMBLE_SM_SC_ONLY=1",
                 "BT_NIMBLE_MAX_BONDS=1", "BT_NIMBLE_MAX_CONNECTIONS=1", "BT_NIMBLE_NVS_PERSIST=y",
                 "BT_CTRL_MODEM_SLEEP=y", "BT_CTRL_LPCLK_SEL_MAIN_XTAL=y",
                 "ESP_MAIN_TASK_AFFINITY_CPU1=y", "PM_ENABLE=y", "APP_REPRODUCIBLE_BUILD=y"):
        require("CONFIG_" + flag in config, flag)
    for flag in ("LR_SPEAKER", "LR_VOICE", "BT_NIMBLE_SM_LEGACY", "BT_NIMBLE_SM_SC_DEBUG_KEYS",
                 "BT_NIMBLE_HANDLE_REPEAT_PAIRING_DELETION"):
        require("CONFIG_" + flag + "=y" not in config, flag)
    symbols = run(["xtensa-esp32s3-elf-nm", "light_ring_agent.elf"], b, sdk)
    names = {line.split()[-1] for line in symbols.splitlines() if line.split()}
    require({"ble_gap_adv_start", "ble_gatts_notify_custom", "lr_agent_render", "lr_agent_step",
             "lr_supply_update", "esp_pm_configure"} <= names, "missing Agent or guard symbols")
    require(not names.intersection({"esp_wifi_init", "voice_init", "speaker_init"}), "unexpected audio/network")
    for key in ("0x0", "0x10000"):
        info = run(["python", "-m", "esptool", "--chip", "esp32s3", "image-info", FILES[key]], b, sdk)
        require(re.search(r"Checksum: 0x[0-9a-f]+ \(valid\)", info) and
                re.search(r"Validation hash: [0-9a-f]{64} \(valid\)", info) and
                "ESP-IDF: v6.1.1" in info and "Chip ID: 9 (ESP32-S3)" in info, key)
        if key == "0x10000":
            require(f"App version: {VERSION}\n" in info and "Project name: light_ring_agent" in info,
                    "application identity")
    layout = json.loads(run(["python", "-m", "esp_idf_size", "--format", "json2",
                             "light_ring_agent.map"], b, sdk))
    dram = next(item for item in layout["layout"] if item["name"] == "DIRAM")
    app_size = (b / FILES["0x10000"]).stat().st_size
    free = partitions["factory"][1] - app_size
    require(free > 0 and dram["free"] > 0, "program capacity")
    return dict(app_bytes=app_size, app_free=free, diram_static_used=dram["used"],
                diram_static_free=dram["free"])


def build_once(src, sdk, out, jobs):
    inputs = copy_sources(src)
    b = src / "image"
    run(["cmake", "-S", src / "agent", "-B", b, "-G", "Ninja",
         "-DPYTHON=" + sdk["IDF_PYTHON_ENV_PATH"] + "/bin/python",
         "-DPYTHON_DEPS_CHECKED=1", "-DCCACHE_ENABLE=0", "-DCMAKE_DISABLE_FIND_PACKAGE_Git=ON",
         f"-DSDKCONFIG={b}/sdkconfig", "-DSDKCONFIG_DEFAULTS=sdkconfig.defaults", "-DESP_PLATFORM=1"],
        src, sdk, 600, out / (src.name + "-configure.log"))
    run(["ninja", "-C", b, f"-j{jobs}"], src, sdk, 3600, out / (src.name + "-build.log"))
    sizes = verify(b, sdk)
    files = {name: (b / name).read_bytes() for name in [*FILES.values(), "flash_args", "flasher_args.json"]}
    for name, data in files.items():
        for private in [b"/Users/", b"/home/", b"/private/tmp/", str(ROOT).encode(), str(src).encode()]:
            require(private not in data, f"absolute developer path found in {name}")
    return files, sizes, inputs


def package(out, files, result):
    files["verification.json"] = json.dumps(result, indent=2, sort_keys=True).encode() + b"\n"
    files["README.txt"] = (
        "Light Ring v0.7.0 | ESP32-S3-MINI-1U-N8 | Assembly D | 8 MB\n"
        "Development firmware. No physical, battery, BLE, thermal or RF qualification.\n"
        "Read firmware/agent/README.md and hardware/lceda/assembly/charge.md before bench use.\n"
        "Mac Companion handles PTT. No on-device audio streaming or speaker.\n"
    ).encode()
    files["SHA256SUMS"] = "".join(f"{digest(data)}  {name}\n" for name, data in sorted(files.items())).encode()
    target = out / f"LightRing-{VERSION}-firmware-agent.zip"
    with ZipFile(target, "x") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        require(not archive.testzip() and all(archive.read(k) == v for k, v in files.items()), "archive verification")
    return digest(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="New, non-existing output directory")
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=3)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--host-only", action="store_true")
    group.add_argument("--repeat", action="store_true", help="Compare two independent cold builds")
    args = parser.parse_args()
    if args.out:
        out = args.out.resolve()
        out.mkdir(parents=True)
    else:
        out = Path(tempfile.mkdtemp(prefix="build-v070-", dir=HERE))
    print(f"Verification output: {out}", flush=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    suites = host(out, env)
    print("ASan/UBSan controller suites passed:", ", ".join(suites), flush=True)
    result = dict(version=VERSION, host=suites, hardware_tested=False, status="HOST_ONLY")
    if not args.host_only:
        with tempfile.TemporaryDirectory(dir=out) as scratch:
            work = Path(scratch)
            sdk, versions = sdk_environment(work, env)
            data, sizes, inputs = build_once(work / "first", sdk, out, args.jobs)
            if args.repeat:
                print("Comparing a second build at a different checkout path", flush=True)
                again = build_once(work / "independent", sdk, out, args.jobs)
                require((data, sizes, inputs) == again, "cold builds differ")
            result.update(status="PASS", cold_builds=1 + int(args.repeat), **sizes,
                          toolchain=versions, inputs=inputs,
                          sha256={name: hashlib.sha256(body).hexdigest() for name, body in data.items()})
            print(sizes, flush=True)
            result["zip_sha256"] = package(out, data, result)
            print("Firmware ZIP SHA-256:", result["zip_sha256"])
    (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
