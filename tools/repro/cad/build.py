#!/usr/bin/env python3
"""Build and check the closed Light Ring v0.6.10 in a new external directory."""

import argparse
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
PRODUCT = ROOT / "enclosure/product"
DESIGN = PRODUCT / "v0.6.10"


def destination(path):
    """Claim only a new leaf, never reuse a release or a previous run."""
    if not path.is_absolute() or os.path.lexists(path):
        raise ValueError("--out must be an absolute path that does not exist")
    target = path.resolve()
    if target == ROOT or target.is_relative_to(ROOT):
        raise ValueError("--out must be outside the source tree")
    target.mkdir(parents=True, exist_ok=False)
    return target


def write_result(path, result):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def construct(out, scratch):
    # design imports the product modelling library as 'build'. Give its
    # directory precedence over this CLI, even when called from another cwd.
    sys.path[:0] = [str(DESIGN), str(PRODUCT)]
    import design as d

    d.OUT = out / "output"
    if Path(d.build.__file__).resolve() != PRODUCT / "build.py":
        raise RuntimeError("Unexpected CAD module")
    from verify import frozen_release, cad, audit_results
    from manufacture import emit, readback
    import checks

    verification = out / "verification"
    verification.mkdir()
    print("Validating released artifacts and board sources", flush=True)
    frozen = frozen_release()
    model = d.make()
    emit(out, model)
    print(
        "Comparing regenerated parts with release and inherited artifacts", flush=True
    )
    equivalent = cad(out, frozen)
    write_result(verification / "equivalence.json", equivalent)
    spacer = readback(out)
    checks.run(out, scratch, model, frozen)
    metrics = audit_results(out, equivalent, spacer)
    if d.locked(model["source"]) != model["hashes"]:
        raise ValueError("board changed during verification")
    return dict(
        status="PASS",
        version=d.VERSION,
        variant="closed",
        metrics=metrics,
        paths={
            "scene": "scene",
            "fixtures": "fixtures",
            "output": "output",
            "cad": "output/checks.json",
            "drawings": "output/drawings",
            "fit": "output/fit.json",
            "motion": "output/motion.json",
            "walls": "output/walls.csv",
            "edge": "output/edge-check.json",
            "equivalence": "verification/equivalence.json",
            "coupons": "verification/coupon_check.json",
            "registration": "verification/registration.json",
            "adjust": "verification/adjust.json",
            "spring": "verification/spring.json",
            "aids": "verification/aids.json",
            "upper": "verification/upper.json",
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so release and DXF assertions remain active")
    try:
        out = destination(args.out)
    except (ValueError, OSError) as error:
        parser.error(str(error))

    with tempfile.TemporaryDirectory(dir=out, prefix=".work-") as temp:
        os.environ.update(
            {
                "HOME": temp,
                "TMPDIR": temp,
                "TEMP": temp,
                "TMP": temp,
                "XDG_CACHE_HOME": temp,
                "MPLCONFIGDIR": temp,
                "PYTHONDONTWRITEBYTECODE": "1",
            }
        )
        tempfile.tempdir = temp
        with contextlib.chdir(temp):
            try:
                result = construct(out, Path(temp))
            except Exception as error:
                message = traceback.format_exc()
                for path, label in (
                    (temp, "<build>"),
                    (str(out), "<out>"),
                    (str(ROOT), "<repo>"),
                ):
                    message = message.replace(path, label)
                (out / "failure.log").write_text(message, encoding="utf-8")
                write_result(
                    out / "result.json",
                    dict(
                        status="FAIL",
                        error=type(error).__name__,
                        diagnostic="failure.log",
                    ),
                )
                print(message, file=sys.stderr)
                return 1
    write_result(out / "result.json", result)
    print("PASS", json.dumps(result["metrics"], ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
