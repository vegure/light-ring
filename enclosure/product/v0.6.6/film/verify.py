#!/usr/bin/env python3
"""Validate tags, time bases, cue text, navigation and the exported H.264 frames."""

import argparse
import json
import subprocess as sp
import struct
import tempfile
from pathlib import Path

from script import SHOTS, STARTS, DURATION, FPS, cues, export
from player import chapter_buttons, PAGE

HERE = Path(__file__).resolve().parent
FRAMES = DURATION * FPS


def require(x, msg):
    if not x:
        raise ValueError(msg)


def probe(vid, *args):
    return json.loads(sp.check_output(["ffprobe", "-v", "error", *args, "-of", "json", str(vid)]))


def check(folder):
    vid = folder / "assembly.mp4"
    with tempfile.TemporaryDirectory() as td:
        export(td)
        for name in ("chapters.json", "chapters.txt", "assembly.zh-CN.srt"):
            require((Path(td) / name).read_bytes() == (folder / name).read_bytes(), name)
    lines = list(cues())
    require(all(0 <= a < b <= DURATION and x and a * FPS == round(a * FPS) for a, b, x in lines), "bad cue")
    require(all(x[1] == y[0] for x, y in zip(lines, lines[1:])), "caption gap")
    require(lines[0][0] == 0 and lines[-1][1] == DURATION and len(lines) == 78, "caption coverage")
    chap = json.loads((folder / "chapters.json").read_text())
    count, rows = chapter_buttons(chap)
    require(
        PAGE.replace("@@COUNT@@", count).replace("@@BUTTONS@@", rows)
        == (folder / "index.html").read_text(),
        "stale player",
    )
    with (folder / "cover.png").open("rb") as f:
        prefix = f.read(24)
        require(
            prefix.startswith(b"\x89PNG") and struct.unpack(">2I", prefix[16:]) == (1920, 1080), "bad cover"
        )
    with vid.open("rb") as f:
        prefix = f.read(1024)
        require(prefix[4:8] == b"ftyp" and b"moov" in prefix, "MP4 must be fast-start")
    data = probe(vid, "-show_format", "-show_streams", "-show_chapters")
    v = [x for x in data["streams"] if x["codec_type"] == "video"]
    require(
        len(v) == 1 and not any(x["codec_type"] == "audio" for x in data["streams"]), "unexpected stream"
    )
    v = v[0]
    require(
        (v["codec_name"], v["width"], v["height"], v["pix_fmt"], v["color_space"])
        == ("h264", 1920, 1080, "yuv420p", "bt709"),
        "encoding",
    )
    require(
        v["avg_frame_rate"] == f"{FPS}/1"
        and int(v["nb_frames"]) == FRAMES
        and abs(float(v["duration"]) - DURATION) < 0.0001,
        "rate/count",
    )
    require(len(data["chapters"]) == len(chap) == 8, "chapter count")
    for i, (entry, ch) in enumerate(zip(data["chapters"], chap)):
        end = chap[i + 1]["start"] if i + 1 < len(chap) else DURATION
        require(
            (entry["tags"]["title"], float(entry["start_time"]), float(entry["end_time"]))
            == (ch["title"], ch["start"], end),
            ch,
        )
    packets = probe(
        vid, "-select_streams", "v:0", "-show_packets", "-show_entries", "packet=pts_time,flags"
    )["packets"]
    timeline = sorted((float(p["pts_time"]), p["flags"]) for p in packets)
    require(
        len(timeline) == FRAMES and all(abs(t - i / FPS) < 1e-5 for i, (t, _) in enumerate(timeline)),
        "dropped frames",
    )
    require(all("K" in timeline[round(t * FPS)][1] for t in STARTS[:-1]), "shot without keyframe")
    print(
        f"PASS MP4, chapter offsets, {len(SHOTS)} random-access starts and {len(lines)} SRT cues",
        flush=True,
    )
    return vid


def decode(vid, visual):
    args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(vid), "-map", "0:v:0", "-an"]
    if not visual:
        sp.run(args + ["-f", "null", "-"], check=True)
        return
    import numpy as np
    from PIL import Image
    from overlay import subtitles, panel

    def ref(image):
        return np.asarray(
            image.convert("L").resize((image.width // 4, image.height // 4), Image.Resampling.BOX),
            dtype=np.float32,
        )

    # Each title area plus the entire subtitle line is independently checked
    # against the correct shot and cue, including the frames either side of cuts.
    def error(a, b):
        return np.abs(a - b).mean() / max(1.0, float(b.std()))

    scale = "scale=480:270:flags=area:in_color_matrix=bt709:in_range=tv:out_range=full,format=gray"
    errcap = errtitle = 0.0
    number = 0
    with sp.Popen(
        args + ["-vf", scale, "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        stdout=sp.PIPE,
    ) as task:
        for idx, shot in enumerate(SHOTS):
            title = ref(panel(idx).crop((24, 144, 480, 358 + 2)))
            caps = [ref(subtitles(idx, i).crop((0, 14, 1920, 134))) for i in range(2)]
            for f in range(shot.sec * FPS):
                data = task.stdout.read(480 * 270)
                require(len(data) == 480 * 270, f"truncated frame {number}")
                frame = np.frombuffer(data, dtype=np.uint8).reshape((270, 480))
                cap = caps[int(f / FPS >= shot.cues[1][0])]
                errcap = max(errcap, error(frame[238:268], cap))
                errtitle = max(errtitle, error(frame[36:90, 6:120], title))
                require(
                    errcap < 0.19 and errtitle < 0.20,
                    ("caption or title mismatch", idx + 1, f, errcap, errtitle),
                )
                require(frame[5:230, 138:].std() > 12, ("empty model viewport", idx + 1, f))
                number += 1
        require(task.stdout.read(1) == b"" and task.wait() == 0, "excess frames or decode error")
    print(
        f"PASS {number} decoded frames, max normalized mean absolute errors: title {errtitle:.4f}, captions {errcap:.4f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", default=HERE, type=Path)
    parser.add_argument(
        "--visual",
        action="store_true",
        help="Check every rendered title/cue (original Mac fonts, Pillow, NumPy)",
    )
    options = parser.parse_args()
    decode(check(options.folder), options.visual)
