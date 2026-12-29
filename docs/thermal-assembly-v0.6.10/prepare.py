"""核对最新的控制核心及两个 v0.6.10 定位输入，不调用 Git 或网络。"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PORTABLE = (HERE / "SHA256SUMS").is_file()
LOCAL = HERE / "local" if PORTABLE else HERE.parents[1]


def digest(data):
    return sha256(data).hexdigest()


def checked_files():
    if not __debug__:
        raise SystemExit("本算例需启用 Python 断言，请勿使用 -O 或 -OO")
    for line in (
        (HERE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        if PORTABLE
        else ()
    ):
        tag, file = line.split("  ", 1)
        if digest((HERE / file).read_bytes()) != tag:
            raise ValueError(f"归档内容发生变化，请独立解压原始副本核对 {file}")
    files = json.loads((HERE / "inputs/tag.json").read_text(encoding="utf-8"))
    allowed = (
        r"firmware/components/core/(?:src/[a-z0-9_]+\.c|include/lr/[a-z0-9_]+\.h)"
        r"|hardware/lceda/verification/placements\.csv|docs/power-v0\.6\.10/spots\.json"
    )
    if len(files) < 21 or not all(re.fullmatch(allowed, path) for path in files):
        raise ValueError("标签文件清单校验失败")
    return files


def read_one(src, path, expected):
    file = src / path
    if (
        file.is_symlink()
        or not file.resolve().is_relative_to(src)
        or not file.is_file()
    ):
        raise ValueError(f"未找到标签中的普通文件 {path}")
    data = file.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"与 v0.6.10 的记录不一致，请检查标签及换行符 {path}")
    return data


def check_inputs():
    files = checked_files()
    if not LOCAL.is_dir() or LOCAL.is_symlink():
        raise SystemExit("请先运行 python3 prepare.py <本地 v0.6.10 根目录>")
    core = LOCAL / "firmware/components/core"
    actual = {
        f.relative_to(LOCAL).as_posix()
        for glob in ("src/*.c", "include/lr/*.h")
        for f in core.glob(glob)
    }
    if actual != {k for k in files if k.startswith("firmware/")}:
        raise ValueError("控制源文件不一致")
    if not PORTABLE:
        for path, tag in files.items():
            read_one(LOCAL, path, tag)
        return
    names = {
        p.relative_to(LOCAL).as_posix()
        for p in LOCAL.rglob("*")
        if not p.is_dir() or p.is_symlink()
    }
    if names != files.keys():
        raise ValueError("local 目录内容与标签清单不符，请在新目录中重新准备")
    for path, tag in files.items():
        read_one(LOCAL, path, tag)


def prepare(source):
    if not PORTABLE:
        raise SystemExit("已在完整项目内，请改用 --check")
    files = checked_files()
    if LOCAL.exists() or LOCAL.is_symlink():
        raise SystemExit(
            "local 已存在，请用 --check 验证，或解压到新目录。未覆盖文件。"
        )
    with TemporaryDirectory(dir=HERE) as temp:
        tree = Path(temp) / "local"
        for path, tag in files.items():
            data = read_one(source, path, tag)
            dest = tree / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        tree.rename(LOCAL)
    check_inputs()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    option = parser.add_mutually_exclusive_group(required=True)
    option.add_argument("checkout", type=Path, nargs="?", help="本地 v0.6.10 项目根目录")
    option.add_argument("--check", action="store_true", help="复核已准备的文件")
    args = parser.parse_args()
    if args.check:
        check_inputs()
    else:
        prepare(args.checkout.resolve())
    print("已核对归档与本地标签输入，固件源码及头文件、两份坐标表。")
