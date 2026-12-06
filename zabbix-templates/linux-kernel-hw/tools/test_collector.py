#!/usr/bin/env python3
"""Tests of files/linux-telemetry.sh: valid JSON on success, non-zero exit (no invented zeros) on failure.

    python3 -m unittest tools/test_collector.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "files" / "linux-telemetry.sh"


def run(mode: str, path_prefix: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if path_prefix:
        env["PATH"] = f"{path_prefix}:{env['PATH']}"
    return subprocess.run(["sh", str(SCRIPT), mode], capture_output=True, text=True, timeout=30, env=env)


class CollectorTest(unittest.TestCase):
    def test_fast_outputs_json(self) -> None:
        r = run("fast")
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertIn("tcp_curr_estab", data)

    def test_failing_systemctl_is_an_error_not_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "systemctl"
            stub.write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n")
            stub.chmod(0o755)
            r = run("slow", tmp)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        self.assertIn("Failed to connect to bus", r.stderr)

    def test_unknown_mode(self) -> None:
        self.assertEqual(run("bogus").returncode, 2)


if __name__ == "__main__":
    unittest.main()
