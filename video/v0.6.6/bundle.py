"""Build a local review archive from previously verified media, using the standard library."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

HERE = Path(__file__).resolve().parent
BASE = "Light-Ring-v0.6.6"
MECH = HERE.parents[1] / "enclosure/product/v0.6.6"


def sha(path):
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1048576), b""):
            digest.update(block)
        return digest.hexdigest()


def stamp(s):
    h, m, s, d = map(int, re.split("[:,]", s))
    return ((h * 60 + m) * 60 + s) * 1000 + d


def captions(file):
    end = 0
    blocks = file.read_text().strip().split("\n\n")
    for i, block in enumerate(blocks, 1):
        nr, schedule, *lines = block.splitlines()
        a, b = map(stamp, schedule.split(" --> "))
        assert int(nr) == i and end <= a < b <= 84000 and 0 < len(lines) <= 2
        assert all(len(row) < 29 for row in lines)
        end = b
    assert len(blocks) == 32
    return len(blocks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    a = parser.parse_args()
    files = []
    media = {}
    for tag in ("", "-short", "-4K"):
        f = a.work / "out" / f"{BASE}{tag}.mp4"
        rec = json.loads((a.work / f"{f.stem}-review.json").read_text())["summary"]
        assert rec["sha256"] == sha(f)
        assert rec["decoded_frames"] == rec["frames"]
        assert rec["unintended_dark_frames"] == 0
        assert rec["min_cosine"] > 0.80 and rec["median_cosine"] > 0.915
        assert rec["compass_error_deg_max"] < 7.0
        rec["aac_middle_correlation" if tag == "-short" else "aac_packet_digest"] = rec.pop("aac")
        media[f.name] = rec
        files.append(f)
    for k in ("cover", "exploded"):
        f = a.work / "out" / f"{BASE}-{k}-4K.png"
        files.append(f)
        media[f.name] = {"size": [3840, 2160], "sha256": sha(f), "bytes": f.stat().st_size}
    srt = HERE / f"{BASE}.zh-CN.srt"
    files.append(srt)
    media[srt.name] = {"cues": captions(srt), "sha256": sha(srt), "bytes": srt.stat().st_size}
    meta = {
        "project": "Light Ring",
        "mechanical": "0.6.6",
        "board": "0.6.2",
        "motion_manifest_sha256": sha(MECH / "output/motion.json"),
        "optics_sha256": sha(MECH / "optics/data/new.npz"),
        "scope": "Media checks only. Light output, playback quality and magnetic north are simulated.",
        "media": media,
    }
    release = json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
    (HERE / "release.json").write_text(release)
    info = """Light Ring   /   v0.6.6

横屏主片 84 秒。三支视频均为每秒 50 帧，配 48 kHz 双声道音轨。
Light-Ring-v0.6.6.mp4        1080p 分享版
Light-Ring-v0.6.6-4K.mp4     4K 母片
Light-Ring-v0.6.6-short.mp4  30 秒手机竖屏版

主片 00:08.80 展开通风版结构，00:13.68 适合暂停查看标注。
00:28 起依次展示呼吸灯、音乐律动、水平仪、转盘和指南针。
00:51.60 起展示选装语音与三段预设对话。
竖版 00:02.40 开始展开，00:05.44 可查看上下分层。

两张 PNG 为 4K 封面和完整结构分解图。视频已含中文文案。
需要时可为任一横版另行载入 zh-CN.srt 字幕。

画面采用结构 v0.6.6 和主板 v0.6.2。拆分距离为展示距离。
灯面按 v0.6.6 光学数据与固件输出渲染，实际发光和声音有待样机核实。
语音功能需选装扬声器、启用语音固件并连接 Wi-Fi 和自建 HTTPS 网关。
"""
    archive = a.output / f"{BASE}-promo.zip"
    archive.parent.mkdir(parents=True, exist_ok=True)

    def name(leaf):
        return f"{BASE}/{leaf}"

    with ZipFile(archive, "w", compression=ZIP_STORED) as z:
        z.writestr(name("README.txt"), info)
        for f in files:
            z.write(f, name(f.name))
        z.writestr(name("release.json"), release)
    with ZipFile(archive) as z:
        assert len(z.namelist()) == 8 and z.testzip() is None
        for f in files:
            with z.open(name(f.name)) as stream:
                digest = hashlib.sha256()
                for block in iter(lambda: stream.read(1048576), b""):
                    digest.update(block)
                assert digest.hexdigest() == media[f.name]["sha256"]
    print(archive, archive.stat().st_size, sha(archive))


if __name__ == "__main__":
    main()
