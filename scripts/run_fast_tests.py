#!/usr/bin/env python3
"""Fast unit-test subset for local iteration (~5-10 s instead of ~160 s full suite).

Runs core validation, resolved-deck, silent-failure, hw-accel, console-route,
MCP, studio-pipeline and version-alignment suites. Never replaces the full suite
before push or release.
"""

from __future__ import annotations

import argparse
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
CI_PYTHON = (3, 12)

FAST_MODULES: tuple[str, ...] = (
    "test_version_alignment.py",
    "test_deck_pure_validation.py",
    "test_per_slug_resolved.py",
    "test_skip_tts_binding.py",
    "test_silent_failures.py",
    "test_hw_accel.py",
    "test_art_studio.py",
    "test_wave4b_otio_brand_skills.py",
    "test_round2_dx.py",
    "test_peer_steal_p0_p1.py",
    "test_studio_pipeline.py",
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run fast unit-test subset for dup-presenter.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose unittest output")
    args = parser.parse_args(argv)

    if sys.version_info[:2] != CI_PYTHON:
        print(
            f"[fast-tests] NOTE: local Python is {sys.version_info.major}.{sys.version_info.minor}; "
            f"CI runs {CI_PYTHON[0]}.{CI_PYTHON[1]}",
            file=sys.stderr,
        )

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    loaded = 0
    for pattern in FAST_MODULES:
        if (TESTS_DIR / pattern).is_file():
            suite.addTests(loader.discover(str(TESTS_DIR), pattern=pattern))
            loaded += 1

    t0 = time.perf_counter()
    runner = unittest.TextTestRunner(verbosity=2 if args.verbose else 1)
    result = runner.run(suite)
    dt = time.perf_counter() - t0
    print(f"[fast-tests] {loaded} modules, {result.testsRun} tests in {dt:.2f}s (failures={len(result.failures)}, errors={len(result.errors)})")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
