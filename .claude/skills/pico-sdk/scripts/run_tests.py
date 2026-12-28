#!/usr/bin/env python3
"""Run every test that ships with the pico-sdk skill, standard library only.

    python scripts/run_tests.py

Runs the checker tests (scripts/tests/), the sync/validation tests (scripts/tests/), and the
capture-stream decoder tests (assets/pio-sniffer/host/). Toolchain-gated end-to-end cases inside
them run only when cmake and the Pico SDK are present. Exits non-zero on any failure.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


def load(path: Path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    test_files = [
        SKILL / "scripts" / "tests" / "test_pico_check.py",
        SKILL / "scripts" / "tests" / "test_skill_sync.py",
        SKILL / "assets" / "pio-sniffer" / "host" / "test_pio_sniff.py",
    ]
    suite = unittest.TestSuite()
    for f in test_files:
        if f.is_file():
            module = load(f)
            suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
