"""Generate the closed-loop comparison, with identical initial conditions."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from copy import deepcopy
from run import Mesh, parameters, simulate, CASES

POSES = ("flat", "standing")
VARIANTS = ("closed", "vent")
ORDER = "medium usb boost warm blocked idle long warm_usb plug_idle repeat low usb100 off_usb warm_idle corner soak".split()
assert set(ORDER) == set(CASES)


def solve(args):
    out, pose, variant, name = args
    print(pose, variant, name, flush=True)
    spec = deepcopy(CASES[name])
    spec.setdefault("override", {}).update({"case.pose": pose, "case.variant": variant})
    simulate(Mesh(parameters(spec["override"])), spec, folder=out / pose / variant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--cases", nargs="+", default=ORDER, choices=ORDER)
    args = parser.parse_args()
    jobs = [(args.output, p, v, c) for c in args.cases for p in POSES for v in VARIANTS]
    with ProcessPoolExecutor(args.jobs) as pool:
        list(pool.map(solve, jobs))


if __name__ == "__main__":
    main()
