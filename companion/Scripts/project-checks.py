#!/usr/bin/env python3
"""Run Light Ring's real contract tests. Report only counters to an opt-in local display."""
import argparse
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def reporter(job):
    if not job:
        return lambda *_: None
    key = str(uuid.UUID(job))
    directory = Path.home() / "Library/Application Support/LightRing/Progress" / key
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or not 0 <= time.time() - info.st_mtime < 300):
        raise ValueError("Expired or invalid progress link")
    output = directory / "frame.json"
    if output.exists():
        raise ValueError("This progress link was already used")
    try:
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
    except OSError:
        raise ValueError("Cannot claim this progress link") from None

    def write(done, passed, final, success=False):
        try:
            with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as temp:
                json.dump(dict(job=key, total=12, completed=done, passed=passed, final=final,
                               successful=success, observed=time.time()), temp)
            os.replace(temp.name, output)
        except OSError:
            # Closing the display never interrupts tests or alters their result.
            pass
    return write


def run(job):
    if sys.version_info < (3, 11) or not __debug__:
        raise SystemExit("Use the project's science environment (Python 3.11+ without -O)")
    sys.path.insert(0, str(ROOT / "tools/repro"))
    from test_repro import Contracts
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(Contracts)
    if tests.countTestCases() != 12:
        raise SystemExit("Test inventory changed. Update the progress contract.")
    write = reporter(job)
    write(0, 0, False)

    class Counters(unittest.TextTestResult):
        passed = 0

        def addSuccess(self, test):
            super().addSuccess(test)
            self.passed += 1

        def stopTest(self, test):
            super().stopTest(test)
            if self.testsRun < 12:
                write(self.testsRun, self.passed, False)

    result = unittest.TextTestRunner(resultclass=Counters, verbosity=2).run(tests)
    ok = result.wasSuccessful() and result.passed == 12 and result.testsRun == 12 and not result.skipped
    write(result.testsRun, result.passed, True, ok)
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", help="Single-use local link copied from Light Ring")
    args = parser.parse_args()
    raise SystemExit(run(args.job))
