#!/usr/bin/env python3
"""Failure tests of files/nas-telemetry.sh: no invented zeros when a source is missing.

    python3 -m unittest tools/test_collector.py

(The success paths are covered end to end by tools/validate_template.py.)

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "files" / "nas-telemetry.sh"


def run(mode: str, env_extra: dict[str, str]) -> subprocess.CompletedProcess:
    env = {**os.environ, "CONFIG_FILE": "/nonexistent", **env_extra}
    return subprocess.run(["sh", str(SCRIPT), mode], capture_output=True, text=True, timeout=30, env=env)


class CollectorFailureTest(unittest.TestCase):
    def test_missing_arcstats_fails(self) -> None:
        r = run("fast", {"ZFS_KSTAT_DIR": "/nonexistent-kstat"})
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

    def test_failing_zpool_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "zpool"
            stub.write_text("#!/bin/sh\necho \"cannot open 'tank': no such pool\" >&2\nexit 1\n")
            stub.chmod(0o755)
            r = run("slow", {"PATH": f"{tmp}:{os.environ['PATH']}"})
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn("no such pool", r.stderr)


if __name__ == "__main__":
    unittest.main()
