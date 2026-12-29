"""Rebuild the four v0.6.10 profiles, without a device or a personal sdkconfig."""

import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "firmware"
RECORD = SOURCE / "validation-v0.6.10"
PROFILES = {
    "stock": set(),
    "led-test": {"LED_TEST"},
    "speaker": {"SPEAKER"},
    "voice": {"SPEAKER", "VOICE"},
}
RELEASE = "v0.6.10"
IDF = "v6.1.1"
FILES = {
    "0x0": "bootloader/bootloader.bin",
    "0x8000": "partition_table/partition-table.bin",
    "0x10000": "light_ring.bin",
}
SETTINGS = {"flash_mode": "dio", "flash_size": "8MB", "flash_freq": "80m"}


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.read_bytes()).hexdigest()


def run(argv, cwd, env, timeout=300, log=None):
    result = sp.run(
        [str(v) for v in argv],
        cwd=cwd,
        env=env,
        text=True,
        stdout=sp.PIPE,
        stderr=sp.STDOUT,
        timeout=timeout,
    )
    if log:
        log.write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        print(result.stdout[-3200:], file=sys.stderr)
        result.check_returncode()
    return result.stdout


def prepare(app):
    records = {}
    for name, count in (("assembly-D-inputs", 42), ("profiles", 3)):
        lines = (RECORD / (name + ".sha256")).read_text().splitlines()
        require(len(lines) == count, name)
        for line in lines:
            sha, file = line.split("  ", 1)
            src = SOURCE / file
            require(
                src.resolve().is_relative_to(SOURCE)
                and not src.is_symlink()
                and file not in records
                and digest(src) == sha,
                file,
            )
            dest = app / file
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            require(digest(dest) == sha, file)
            records[file] = sha
    return len(records)


def host(work, env, out):
    compiler = os.getenv("HOST_CC") or ("/usr/bin/clang" if sys.platform == "darwin" else "cc")
    env = dict(env)
    for key in ("CFLAGS", "CC", "LDFLAGS", "CXXFLAGS", "CPPFLAGS", "CMAKE_GENERATOR"):
        env.pop(key, None)
    core = SOURCE / "components/core"
    run(
        [
            "cmake",
            "-S",
            SOURCE / "test",
            "-B",
            "host",
            "-DCMAKE_BUILD_TYPE=Debug",
            f"-DCMAKE_C_COMPILER={compiler}",
        ],
        work,
        env,
    )
    run(["cmake", "--build", "host", "-j2"], work, env)
    body = run(["ctest", "--test-dir", "host", "--timeout", 120, "--no-tests=error", "-V"], work, env)
    require("1/1 Test" in body and "all checks passed" in body, "core test transcript")
    lines = ["core 1/1 passed with ASan and UBSan"]
    for name, expected in (
        ("check-edges", "36 exact and adjacent"),
        ("check-vbat", "3206 power states"),
    ):
        run(
            [
                compiler,
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fsanitize=address,undefined",
                "-fno-sanitize-recover",
                "-I",
                core / "include",
                RECORD / f"{name}.c",
                *sorted((core / "src").glob("*.c")),
                "-lm",
                "-o",
                name,
            ],
            work,
            env,
        )
        output = run([work / name], work, env, 120)
        require(expected in output and "PASS" in output, name)
        lines.append(output.strip())
    (out / "host.txt").write_text("\n".join(lines) + "\n")
    return run([compiler, "--version"], work, env).splitlines()[0]


def sdk_environment(work, env):
    """Use an activated SDK or the standard ESP-IDF installer layout."""
    sdk = Path(os.getenv("IDF_PATH", Path.home() / "esp" / ("esp-idf-" + IDF))).resolve()
    base = Path(os.getenv("IDF_TOOLS_PATH", Path.home() / ".espressif")).resolve()
    tools = base / "tools"
    py = Path(os.getenv("IDF_PYTHON_ENV_PATH", base / "python_env/idf6.1_py3.13_env"))
    rom = Path(os.getenv("ESP_ROM_ELF_DIR", tools / "esp-rom-elfs/20260528"))
    require(
        (sdk / "tools/cmake/project.cmake").is_file() and (py / "bin/python").is_file() and rom.is_dir(),
        "Activate the ESP-IDF v6.1.1 toolchain first",
    )
    bins = [
        py / "bin",
        tools / "xtensa-esp-elf/esp-15.2.0_20251204/xtensa-esp-elf/bin",
        tools / "cmake/4.0.3/CMake.app/Contents/bin",
        tools / "cmake/4.0.3/bin",
        tools / "ninja/1.12.1",
        tools / "esp32ulp-elf/2.38_20240113/esp32ulp-elf/bin",
        sdk / "tools",
    ]
    flags = dict(
        IDF_COMPONENT_MANAGER="0",
        CCACHE_DISABLE="1",
        IDF_TARGET="esp32s3",
        IDF_VERSION=IDF[1:],
        ESP_IDF_VERSION=IDF[1:],
        IDF_PYTHON_CHECK_CONSTRAINTS="no",
        PIP_NO_INDEX="1",
        IDF_PATH=str(sdk),
        IDF_TOOLS_PATH=str(base),
        IDF_PYTHON_ENV_PATH=str(py),
        ESP_ROM_ELF_DIR=str(rom),
        PATH=os.pathsep.join(list(map(str, bins)) + [env["PATH"]]),
    )
    for dst, key in (("home", "HOME"), ("cache", "XDG_CACHE_HOME"), ("tmp", "TMPDIR")):
        (work / dst).mkdir()
        flags[key] = str(work / dst)
    sdk_env = {k: env[k] for k in ("LANG", "LC_ALL", "PYTHONDONTWRITEBYTECODE") if k in env}
    sdk_env.update(flags)
    versions = {}
    for tool, expected in (
        ("cmake", "4.0.3"),
        ("ninja", "1.12.1"),
        ("xtensa-esp32s3-elf-gcc", "15.2.0"),
        ("python", "3.13."),
    ):
        line = run([tool, "--version"], work, sdk_env).splitlines()[0]
        require(expected in line, f"unexpected {tool} version {line}")
        versions[tool] = line
    pins = json.loads((ROOT / "tools/repro/env/esp-idf.json").read_bytes())
    if (sdk / ".git").exists():
        require(
            run(["git", "-C", sdk, "rev-parse", "HEAD"], work, sdk_env).strip() == pins["revision"],
            "ESP-IDF checkout",
        )
    important = ["esptool", "esp-idf-kconfig", "pyelftools", "idf-component-manager"]
    command = (
        "import importlib.metadata as m,json; "
        f"print(json.dumps({{n:m.version(n) for n in {important!r}}}))"
    )
    packages = json.loads(run([py / "bin/python", "-IB", "-c", command], work, sdk_env))
    require(
        all(packages[name] == pins["python_packages"][name] for name in important),
        "ESP-IDF Python tools differ from env/esp-idf.json",
    )
    versions["packages"] = packages
    return sdk_env, versions


def number(data, pos, n=4):
    return int.from_bytes(data[pos : pos + n], "little")


def string(data, pos, width=32):
    return data[pos : pos + width].split(b"\0")[0].decode()


def image(p, transcript, app):
    data = p.read_bytes()
    require(
        len(data) > 224
        and data[0] == 0xE9
        and 1 <= data[1] <= 16
        and number(data, 12, 2) == 9
        and data[23] == 1,
        p.name,
    )
    start, xor = 24, 0xEF
    for _ in range(data[1]):
        length = number(data, start + 4)
        start += 8
        require(start + length <= len(data), "invalid image segment")
        for value in data[start : start + length]:
            xor ^= value
        start += length
    check = (start // 16) * 16 + 15
    require(
        check + 33 == len(data) and data[check] == xor and digest(data[:-32]) == data[-32:].hex(),
        "image checksum or footer",
    )
    require(
        f"Checksum: 0x{xor:02x} (valid)" in transcript
        and f"Validation hash: {digest(data[:-32])} (valid)" in transcript,
        "esptool disagreement",
    )
    meta = {"bytes": len(data), "sha256": digest(data), "segments": data[1]}
    if app:
        elf = digest(p.with_suffix(".elf"))
        require(
            number(data, 32) == 0xABCD5432
            and string(data, 48) == RELEASE
            and string(data, 80) == "light_ring"
            and string(data, 144) == IDF
            and data[176:208].hex() == elf,
            "application descriptor",
        )
        meta["elf_sha256"] = elf
    return meta


def match_original(path, profile, reference, application):
    """Stream a comparison digest using only the old descriptor metadata and footer.

    The generated image has already passed independent validation. Nothing
    is patched on disk. Every other byte (including padding) is compared.
    """
    kind = "image" if application else "bootloader"
    transcript = (RECORD / f"{profile}-{kind}-info.txt").read_text()
    stamp = re.search(r"^Compile time: (.{11}) (\d\d:\d\d:\d\d)$", transcript, re.M)
    footer = re.search(r"^Validation hash: ([0-9a-f]{64}) \(valid\)$", transcript, re.M)
    checksum = re.search(r"^Checksum: 0x([0-9a-f]{2}) \(valid\)$", transcript, re.M)
    require(stamp and footer and checksum, f"{profile} reference metadata")
    date, time = stamp[1].encode(), stamp[2].encode()
    data = path.read_bytes()
    spans = [(len(data) - 33, bytes.fromhex(checksum[1] + footer[1]))]
    if application:
        spans.extend([(112, time), (128, date), (176, bytes.fromhex(reference["app_elf_sha256"]))])
    else:
        spans.append((72, date + b" " + time))
    stream = hashlib.sha256()
    offset = 0
    for pos, content in sorted(spans):
        require(offset <= pos, "overlapping metadata")
        stream.update(data[offset:pos])
        stream.update(content)
        offset = pos + len(content)
    require(offset == len(data), "image footer")
    original = reference["app_sha256" if application else "bootloader_sha256"]
    require(stream.hexdigest() == original, f"{profile} {kind} differs outside build metadata")
    return {"matches_outside_build_metadata": True, "original_sha256": original}


def verify_profile(part, name, reference, env):
    data = json.loads((part / "project_description.json").read_bytes())
    require(
        (data["project_version"], data["git_revision"], data["target"]) == (RELEASE, IDF, "esp32s3"),
        "project version, SDK or target",
    )
    flash = json.loads((part / "flasher_args.json").read_bytes())
    require(flash["flash_files"] == FILES and flash["flash_settings"] == SETTINGS, "flash settings")
    cfg = (part / "sdkconfig").read_text()
    active = set(re.findall(r"^CONFIG_LR_(.+?)=y$", cfg, re.M))
    require(
        active == PROFILES[name] and digest(part / "sdkconfig") == reference["sdkconfig_sha256"],
        f"{name} sdkconfig",
    )
    require(
        not re.search(
            r'^CONFIG_LR_(?:WIFI_SSID|WIFI_PASSWORD|VOICE_URL|DEVICE_TOKEN)=".+?"$', cfg, re.M
        ),
        "not a clean configuration",
    )
    info = {}
    for key, addr in (("app", "0x10000"), ("bootloader", "0x0")):
        text = run(["esptool", "--chip", "esp32s3", "image-info", FILES[addr]], part, env)
        (part / (key + "-info.txt")).write_text(text)
        info[key] = image(part / FILES[addr], text, key == "app")
        info[key].update(match_original(part / FILES[addr], name, reference, key == "app"))
    require(info["bootloader"]["bytes"] <= 0x8000, "bootloader size")
    raw = (part / FILES["0x8000"]).read_bytes()
    require(digest(raw) == reference["partition_table_sha256"], "partition digest")
    end = 0x9000
    sizes = []
    for offset in range(0, len(raw), 32):
        row = raw[offset : offset + 32]
        if row[:2] != b"\xaaP":
            break
        pos, size = number(row, 4), number(row, 8)
        require(end <= pos and size > 0 and pos + size <= 8 * 1024**2, "partition boundaries")
        if row[2] == 0 and string(row, 12, 16) == "factory":
            require(pos == 0x10000, "factory offset")
            sizes.append(size)
        end = pos + size
    require(
        sizes == [int(reference["app_partition_bytes"])]
        and info["app"]["bytes"] == int(reference["app_bytes"]) <= sizes[0],
        f"{name} app size",
    )
    info.update(
        app_free=sizes[0] - info["app"]["bytes"],
        partition_sha256=digest(raw),
        features=sorted(active),
        config_sha256=digest(part / "sdkconfig"),
        same_app_sha256=info["app"]["sha256"] == reference["app_sha256"],
    )
    return info


def pack(path, out, inputs):
    members = {
        k: (path / k).read_bytes()
        for k in [
            *FILES.values(),
            "flash_args",
            "flasher_args.json",
            "bootloader-info.txt",
            "app-info.txt",
        ]
    }
    for file in ("assembly-D-inputs.sha256", "profiles.sha256"):
        members[file] = (RECORD / file).read_bytes()
    members["host.txt"] = (out / "host.txt").read_bytes()
    members["result.json"] = json.dumps(inputs, indent=2, sort_keys=True).encode()
    members["README.md"] = """# Light Ring v0.6.10 · 基础版

适用于装配 D、ESP32-S3-MINI-1U-N8、8 MB Flash。默认关闭扬声器与语音。
仅做过离线编译、镜像解析和主机回归，未烧录，未验证实物充电与温控。
使用前先在对应标签阅读 firmware/VALIDATION-v0.6.10.md 与 hardware/lceda/assembly/charge.md。
flash_args 和 flasher_args.json 记录地址与参数。应用编译时间和 ELF 摘要随构建变化。
""".encode()
    members["SHA256SUMS"] = "".join(f"{digest(v)}  {k}\n" for k, v in sorted(members.items())).encode()
    target = out / f"LightRing-{RELEASE}-firmware-stock.zip"
    with zipfile.ZipFile(target, "x") as z:
        for file, body in sorted(members.items()):
            require(
                not any(
                    pattern in body
                    for pattern in (
                        b"/Users/",
                        b"/home/",
                        b"/private/",
                        b"@localhost",
                        str(path).encode(),
                    )
                ),
                f"private path in {file}",
            )
            z.writestr(zipfile.ZipInfo(file), body, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as z:
        require(not z.testzip() and all(z.read(k) == v for k, v in members.items()), "stock archive")
    return digest(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 33), default=4)
    parser.add_argument("--host-only", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    require(__debug__ and not out.is_relative_to(ROOT), "keep asserts, build outside checkout")
    out.mkdir(parents=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    references = configparser.ConfigParser()
    references.read_string((RECORD / "builds.txt").read_text().split("\n", 1)[1])
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        work = Path(scratch)
        app = work / "app"
        result = {"inputs": prepare(app), "compiler": host(work, env, out), "profiles": {}}
        print("Host checks passed", flush=True)
        if not args.host_only:
            sdk, result["toolchain"] = sdk_environment(work, env)
            for profile in PROFILES:
                print(f"Building {profile}", flush=True)
                defaults = "sdkconfig.defaults"
                if profile != "stock":
                    defaults += ";sdkconfig." + profile
                b = work / profile
                b.mkdir()
                run(
                    [
                        "cmake",
                        "-S",
                        app,
                        "-B",
                        b,
                        "-G",
                        "Ninja",
                        "-DIDF_TARGET=esp32s3",
                        "-DPYTHON=" + sdk["IDF_PYTHON_ENV_PATH"] + "/bin/python",
                        "-DPYTHON_DEPS_CHECKED=1",
                        "-DCCACHE_ENABLE=0",
                        "-DCMAKE_DISABLE_FIND_PACKAGE_Git=ON",
                        f"-DSDKCONFIG={b}/sdkconfig",
                        "-DSDKCONFIG_DEFAULTS=" + defaults,
                        "-DESP_PLATFORM=1",
                    ],
                    app,
                    sdk,
                    600,
                    out / f"{profile}-configure.log",
                )
                run(["ninja", "-C", b, f"-j{args.jobs}"], app, sdk, 3600, out / f"{profile}-build.log")
                info = verify_profile(b, profile, references[profile], sdk)
                result["profiles"][profile] = info
                if profile == "stock":
                    result["stock_sha256"] = pack(b, out, info)
                shutil.rmtree(b)  # Our own private throwaway build, never the working tree.
                print(f"{profile} passed, {info['app_free']} bytes free", flush=True)
        result.update(status="HOST_ONLY" if args.host_only else "PASS", version=RELEASE)
        (out / "result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
