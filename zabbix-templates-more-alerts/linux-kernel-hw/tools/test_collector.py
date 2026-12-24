#!/usr/bin/env python3
"""Tests of files/linux-telemetry.sh on fake sensors and a fake systemctl.

    python3 -B tools/test_collector.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "files" / "linux-telemetry.sh"
STANDARD = ROOT.parent.parent / "zabbix-templates" / ROOT.name / "files" / "linux-telemetry.sh"
SYSTEMCTL = """#!/bin/sh
case "$*" in
  *state=failed*) echo 'a.service loaded failed failed A' ;;
  *state=active*) printf 'b.service loaded active running B\\nc.service loaded active running C\\n' ;;
  *NRestarts*) {show} ;;
esac
"""


class CollectorTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.hwmon = self.dir / "hwmon"
        self.hwmon.mkdir()
        self.systemctl("printf 'NRestarts=2\\n\\nNRestarts=10536\\n'")

    def systemctl(self, show: str) -> None:
        stub = self.dir / "systemctl"
        stub.write_text(SYSTEMCTL.replace("{show}", show))
        stub.chmod(0o755)

    def chip(self, n: int, name: str, **files: str) -> None:
        d = self.hwmon / f"hwmon{n}"
        d.mkdir()
        (d / "name").write_text(name + "\n")
        for f, v in files.items():
            (d / f).write_text(v + "\n")

    def run_script(self, mode: str, script: Path = SCRIPT) -> subprocess.CompletedProcess:
        env = dict(os.environ, PATH=f"{self.dir}:{os.environ['PATH']}", HWMON_ROOT=str(self.hwmon))
        return subprocess.run(["sh", str(script), mode], capture_output=True, text=True, timeout=30, env=env)

    def slow(self) -> dict:
        r = self.run_script("slow")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_fast_has_the_same_fields_as_the_standard_collector(self) -> None:
        ours, theirs = (json.loads(self.run_script("fast", s).stdout) for s in (SCRIPT, STANDARD))
        self.assertEqual(list(ours), list(theirs))

    def test_slow_without_any_sensor(self) -> None:
        self.assertEqual(self.slow(), {"systemd_failed": 1, "systemd_active": 2, "systemd_restarts_total": 10538})
        self.assertEqual(json.loads(self.run_script("temp.discovery").stdout), [])

    def test_restarts_are_left_out_when_unknown(self) -> None:
        for show in ("exit 1", "true"):
            self.systemctl(show)
            self.assertNotIn("systemd_restarts_total", self.slow())

    def test_sensors(self) -> None:
        self.chip(0, "coretemp", temp1_input="41000", temp1_label="Package id 0", temp2_input="43500")
        self.chip(1, "nvme", temp1_input="52900", temp1_label='Comp"osite')
        self.chip(2, "coretemp", temp1_input="-5000", temp1_label="Core 0")
        self.chip(3, "iwlwifi_1", temp1_input="", temp2_input="N/A")
        data = self.slow()
        self.assertEqual(data["temps"], {"coretemp_0_Package_id_0": 41.0, "coretemp_0_temp2": 43.5,
                                         "nvme_0_Composite": 52.9, "coretemp_1_Core_0": -5.0})
        self.assertEqual((data["hwmon_cpu_max_c"], data["hwmon_nvme_max_c"]), (43.5, 52.9))
        found = json.loads(self.run_script("temp.discovery").stdout)
        self.assertEqual([e["{#TEMP.ID}"] for e in found], list(data["temps"]))
        self.assertEqual([e["{#TEMP.CHIP}"] for e in found], ["CPU 1", "CPU 1", "nvme #0", "CPU 2"])

    def test_failing_systemctl_is_an_error_not_zero(self) -> None:
        (self.dir / "systemctl").write_text("#!/bin/sh\necho 'Failed to connect to bus' >&2\nexit 1\n")
        r = self.run_script("slow")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")

    def test_unknown_mode(self) -> None:
        self.assertEqual(self.run_script("bogus").returncode, 2)


if __name__ == "__main__":
    unittest.main()
