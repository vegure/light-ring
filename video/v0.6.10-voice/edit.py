"""Edit a release copy of the film, retaining all original shots, chapters and their audio."""

import argparse
import csv
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import wave

from overlay import HERE, Titles
import numpy as np

BASE = "Light-Ring-v0.6.10"
NAME = BASE + "-voice"
ORIGINAL = HERE.parent / "v0.6.10"
FF = ["ffmpeg", "-nostdin", "-v", "error", "-n"]
COLOUR = ["-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", "-color_range", "tv"]
PLAYABLE = [
    "-c:v",
    "libx264",
    "-profile:v",
    "high",
    "-pix_fmt",
    "yuv420p",
    "-preset",
    "medium",
    "-threads",
    "6",
    "-g",
    "100",
    "-movflags",
    "+faststart",
    *COLOUR,
]


def probe(path):
    return json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", "-show_chapters", "-show_format", "-show_streams", "-of", "json", path]
        )
    )


def render_insert(decor, temp, tall):
    titles = Titles(tall)
    out = temp / "voice.mp4"
    with (decor / "track.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 500 and [rows[i]["state"] for i in (0, 50, 190, 250, 470)] == [
        "ambient",
        "record",
        "wait",
        "play",
        "ambient",
    ]
    # Convert both streams explicitly. Opaque base stays in 4:4:4 until final delivery.
    filters = (
        "[1:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva444p[labels];"
        "[0:v][labels]overlay=format=yuv444:shortest=1,format=yuv444p[v]"
    )
    with sp.Popen(
        [
            *FF,
            "-i",
            decor / "clean.mp4",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{titles.w}x{titles.h}",
            "-r",
            "50",
            "-i",
            "pipe:0",
            "-filter_complex",
            filters,
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-threads",
            "6",
            "-crf",
            "10",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv444p",
            *COLOUR,
            out,
        ],
        stdin=sp.PIPE,
    ) as enc:
        for row in rows:
            enc.stdin.write(titles.frame(row).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError("motion graphics encoder")
    assert probe(out)["streams"][0]["nb_frames"] == "500"
    return out


def pcm(path):
    b = sp.check_output([*FF, "-i", path, "-map", "0:a:0", "-ar", "48000", "-ac", "2", "-f", "f32le", "-"])
    return np.frombuffer(b, "<f4").reshape(-1, 2).copy()


def soundtrack(src, temp, start, length):
    # 48 kHz sample-accurate splice. Reuse a quiet bed from the supplied film.
    hz = 48000
    cut, gap, cross = round(start * hz), 10 * hz, round(0.62 * hz)
    song = pcm(src)[: length * hz]
    assert song.shape == (length * hz, 2)
    mix = np.zeros((len(song) + gap, 2), np.float64)
    mix[: cut + cross] = song[: cut + cross]
    mix[cut + gap - cross :] = song[cut - cross :]
    curve = np.sin(np.linspace(0, np.pi / 2, cross))[:, None] ** 2
    mix[cut : cut + cross] *= curve[::-1]
    mix[cut + gap - cross : cut + gap] *= curve
    bed = song[cut - gap : cut] * 0.146
    bed[:cross] *= curve
    bed[-cross:] *= curve[::-1]
    mix[cut : cut + gap] += bed + pcm(HERE / "dialogue.wav") * 1.10
    assert np.max(abs(mix)) < 0.96
    with wave.open(str(temp / "mix.wav"), "wb") as f:
        f.setparams((2, 2, hz, len(mix), "NONE", ""))
        f.writeframes(np.round(32767 * mix).astype("<i2").tobytes())


def chapter_track(src, folder):
    chapters = probe(src)["chapters"]
    final = chapters.pop()
    start = int(final["start"])
    scale = final["time_base"]
    assert scale == "1/1000" and start in [44000, 25400]
    lines = [";FFMETADATA1", "title=Light Ring · v0.6.10 · Voice"]

    def add(a, b, title):
        lines.extend(("[CHAPTER]", "TIMEBASE=1/1000", f"START={a}", f"END={b}", f"title={title}"))

    for c in chapters:
        add(c["start"], c["end"], c["tags"]["title"])
    add(start, start + 10000, "语音问答 · English")
    add(start + 10000, final["end"] + 10000, final["tags"]["title"])
    (folder / "chapters.txt").write_text("\n".join(lines) + "\n")


def export(src, insert, out, work, tall):
    when, length = (25.4, 28) if tall else (44, 48)
    chapter_track(src, work)
    soundtrack(src, work, when, length)
    split = round(50 * when)
    graph = (
        f"[0:v]split=2[a][b];[a]trim=end_frame={split},setpts=PTS-STARTPTS[first];"
        f"[b]trim=start_frame={split},setpts=PTS-STARTPTS[last];"
        "[1:v]format=yuv420p[mid];[first][mid][last]concat=n=3:v=1:a=0[v]"
    )
    times = f"0,{when},{when + 1},{when + 3.8},{when + 5},{when + 10}"
    sp.run(
        [
            *FF,
            "-i",
            src,
            "-i",
            insert,
            "-i",
            work / "mix.wav",
            "-f",
            "ffmetadata",
            "-i",
            work / "chapters.txt",
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-map",
            "2:a:0",
            "-map_metadata",
            "3",
            "-map_chapters",
            "3",
            "-r",
            "50",
            "-force_key_frames",
            times,
            "-c:a",
            "aac",
            "-b:a",
            "224k",
            *PLAYABLE,
            "-crf",
            "16",
            out,
        ],
        check=True,
    )


def light(src, out):
    sp.run(
        [
            *FF,
            "-i",
            src,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_chapters",
            "0",
            "-map_metadata",
            "0",
            "-vf",
            "fps=25:start_time=0:round=up,scale=1280:720:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709",
            "-force_key_frames",
            "0,44,45,47.8,49,54",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            # Threaded VBV occasionally changes packet sizes on successive renders.
            *PLAYABLE,
            "-threads:v",
            "1",
            "-x264-params",
            "lookahead-threads=1",
            "-g",
            "50",
            "-af",
            "atrim=end_sample=2784000",
            "-crf",
            "19",
            "-maxrate",
            "1140k",
            "-bufsize",
            "1550k",
            out,
        ],
        check=True,
    )
    assert out.stat().st_size < 10_000_000


def excerpt(src, out):
    """Keep the whole interaction accessible without fetching the surrounding film."""
    sp.run(
        [
            *FF,
            "-ss",
            "44",
            "-i",
            src,
            "-t",
            "10",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_chapters",
            "-1",
            "-map_metadata",
            "-1",
            "-vf",
            "fps=25:start_time=0:round=up,scale=960:540:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709",
            "-af",
            "atrim=end_sample=480000",
            "-c:v",
            "libx264",
            "-threads:v",
            "1",
            "-preset",
            "slow",
            "-profile:v",
            "high",
            "-pix_fmt",
            "yuv420p",
            *COLOUR,
            "-g",
            "50",
            "-force_key_frames",
            "0,1,3.8,5,9.4",
            "-crf",
            "22",
            "-maxrate",
            "192k",
            "-bufsize",
            "288k",
            "-x264-params",
            "lookahead-threads=1",
            "-c:a",
            "aac",
            "-ac",
            "1",
            "-ar",
            "48000",
            "-b:a",
            "80k",
            "-movflags",
            "+faststart",
            "-metadata",
            "title=Light Ring · English Q&A · v0.6.10",
            out,
        ],
        check=True,
    )
    assert out.stat().st_size < 800_000


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument(
        "--decor", type=Path, required=True, help="render output, including landscape and portrait"
    )
    a.add_argument("--out", type=Path, required=True, help="a fresh destination folder")
    a.add_argument("--retain", action="store_true", help="keep intermediate shots for colour or sound review")
    args = a.parse_args()
    args.out.mkdir(exist_ok=False, parents=True)
    for d, tail in [("landscape", ""), ("portrait", "-short")]:
        with TemporaryDirectory(dir=args.out) as cache:
            folder = Path(cache)
            if args.retain:
                folder = args.out / d
                folder.mkdir()
            shot = render_insert(args.decor / d, folder, bool(tail))
            export(
                ORIGINAL / (BASE + tail + ".mp4"), shot, args.out / (NAME + tail + ".mp4"), folder, bool(tail)
            )
    light(args.out / (NAME + ".mp4"), args.out / (NAME + "-inline.mp4"))
    excerpt(args.out / (NAME + ".mp4"), args.out / (NAME + "-excerpt.mp4"))


if __name__ == "__main__":
    main()
