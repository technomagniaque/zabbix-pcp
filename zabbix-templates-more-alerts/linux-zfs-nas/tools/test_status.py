#!/usr/bin/env python3
"""Tests of nas.zpool.status: the script (fake zpool and zfs commands) and its preprocessing (needs node).

    python3 -B tools/test_status.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402
import zpool_samples as z  # noqa: E402

SCRIPT = g.ROOT / "files" / "nas-zpool-status.sh"
G = 1 << 30


class ScriptTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.script = self.dir / "nas-zpool-status.sh"  # a copy: the lock is taken on the script itself
        shutil.copy(SCRIPT, self.script)
        (self.dir / "config").write_text('POOL="tank"\n')
        self.stub("zpool", f'[ "$*" = "status -j --json-int tank" ] || exit 9\ncat <<"X"\n{json.dumps(z.HEALTHY)}\nX')
        self.zfs(["900 500 0 0", "100 300 0 0"])

    def stub(self, name: str, body: str) -> None:
        path = self.dir / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def zfs(self, rows: list[str]) -> None:
        self.stub("zfs", "printf '%s\\n' " + " ".join("'" + r.replace(" ", "\t") + "'" for r in rows))

    def run_script(self, shell: str = "sh") -> subprocess.CompletedProcess:
        env = {**os.environ, "PATH": f"{self.dir}:{os.environ['PATH']}", "CONFIG_FILE": str(self.dir / "config")}
        return subprocess.run([shell, str(self.script)], capture_output=True, text=True, timeout=30, env=env)

    def space(self) -> dict:
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["space"]

    def test_answer_is_json_and_keeps_the_status(self) -> None:
        r = self.run_script()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(json.loads(r.stdout), {"space": {"used_b": 900, "usable_b": 300}, "status": z.HEALTHY})

    def test_reservation_of_the_root_is_not_usable(self) -> None:
        self.zfs([f"{20 * G} {600 * G} 0 0", f"{5 * G} {400 * G} 0 0", f"{5 * G} {400 * G} 0 0"])
        self.assertEqual(self.space(), {"used_b": 20 * G, "usable_b": 400 * G})

    def test_dataset_limited_by_its_quota_is_ignored(self) -> None:
        self.zfs(["900 500 0 0", "10 1 11 0", "10 2 0 12", "10 450 none none"])
        self.assertEqual(self.space()["usable_b"], 450)

    def test_pool_without_child_and_full_pool(self) -> None:
        self.zfs(["900 0 0 0"])
        self.assertEqual(self.space(), {"used_b": 900, "usable_b": 0})

    def test_large_numbers_are_not_rounded(self) -> None:
        self.zfs(["22732451443136 614498306368 0 0"])
        self.assertEqual(self.space(), {"used_b": 22732451443136, "usable_b": 614498306368})

    def test_failures_give_no_output(self) -> None:
        cases = {"no such pool": ("zpool", "echo \"cannot open 'tank': no such pool\" >&2; exit 1"),
                 "invalid option": ("zpool", "echo \"invalid option 'j'\" >&2; exit 2"),
                 "returned nothing": ("zpool", "exit 0"),
                 "dataset does not exist": ("zfs", "echo 'dataset does not exist' >&2; exit 1")}
        for message, (command, body) in cases.items():
            with self.subTest(message):
                self.setUp()
                self.stub(command, body)
                r = self.run_script()
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, "")
                self.assertIn(message, r.stderr)

    def test_hung_command_does_not_pile_up(self) -> None:
        self.stub("zpool", f"touch {self.dir}/started\nexec sleep 20")
        env = {**os.environ, "PATH": f"{self.dir}:{os.environ['PATH']}", "CONFIG_FILE": str(self.dir / "config")}
        first = subprocess.Popen(["sh", str(self.script)], stdout=subprocess.DEVNULL, env=env, start_new_session=True)
        self.addCleanup(first.wait)
        self.addCleanup(os.killpg, first.pid, 15)
        end = time.time() + 10
        while not (self.dir / "started").exists() and time.time() < end:
            time.sleep(0.05)
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("has not finished", r.stderr)


def js(code: str, value: str) -> str | None:
    """Result as text, or None when the script throws."""
    program = f"process.stdout.write(String((function (value) {{\n{code}\n}})(JSON.parse(process.argv[1]))));"
    r = subprocess.run(["node", "-e", program, json.dumps(value)], capture_output=True, text=True, timeout=20)
    return r.stdout if r.returncode == 0 else None


def reduce(**kw) -> dict:
    return json.loads(js(g.JS_STATUS, z.answer(**kw)))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PreprocessingTest(unittest.TestCase):
    def test_healthy(self) -> None:
        self.assertEqual(reduce(), {
            "bad": 0, "io_errors": 0, "cksum_errors": 0, "slow_ios": 0, "data_errors": 0, "devices": "no problem", "running_since": 0,
            "scan": 4, "scan_end": z.SCRUB_END, "scan_errors": 0, "usable": 10 * z.TB, "usable_pct": 50})

    def test_missing_and_faulted_disks_are_named(self) -> None:
        d = reduce(disks=z.MISSING_DISK | z.FAULTED_DISK, state="DEGRADED")
        self.assertEqual((d["bad"], d["io_errors"], d["cksum_errors"]), (2, 115, 0))
        self.assertEqual(d["devices"], "sdb (was /dev/sdb1): UNAVAIL; sdc: FAULTED, 115 read/write errors")

    def test_errors_on_online_disks(self) -> None:
        d = reduce(disks={"sda": {"checksum_errors": 7, "slow_ios": 4}, "sdd": {"read_errors": 1}})
        self.assertEqual((d["bad"], d["io_errors"], d["cksum_errors"], d["slow_ios"]), (0, 1, 7, 4))
        self.assertEqual(d["devices"], "sda: 7 checksum errors; sdd: 1 read/write errors")

    def test_spares(self) -> None:
        self.assertEqual(reduce(extra=z.SPARES)["bad"], 0)
        lost = {"spares": {"sde": z.SPARES["spares"]["sde"] | {"state": "UNAVAIL"}}}
        self.assertEqual((reduce(extra=lost)["bad"], reduce(extra=lost)["devices"]), (1, "sde: UNAVAIL"))

    def test_mirrored_log_and_cache(self) -> None:
        log = {"logs": {"mirror-1": {"state": "DEGRADED", "vdevs": {"nvme0": {"state": "ONLINE"}, "nvme1": {"state": "REMOVED"}}}},
               "l2cache": {"nvme2": {"state": "FAULTED", "read_errors": 2, "write_errors": 0, "checksum_errors": 0}}}
        d = reduce(extra=log)
        self.assertEqual((d["bad"], d["devices"]), (2, "nvme1: REMOVED; nvme2: FAULTED, 2 read/write errors"))

    def test_scan_states(self) -> None:
        for scan, code, since, keeps_end in (
                (z.scrub("SCANNING", 50), 1, 50, False), (z.scrub("SCANNING", 50, paused=60), 2, 0, False),
                (z.scrub("CANCELED"), 3, 0, False), (z.scrub("FINISHED"), 4, 0, True),
                (z.scrub("SCANNING", 50, function="RESILVER"), 5, 50, False), (z.scrub("FINISHED", function="RESILVER"), 6, 0, True),
                (z.scrub("CANCELED", function="RESILVER"), 7, 0, False), (z.scrub("ERRORSCRUBBING"), 8, 0, False),
                (z.scrub("NONE", function="NONE"), 0, 0, True), ({}, 0, 0, True)):
            with self.subTest(code=code):
                d = reduce(scan=scan)
                self.assertEqual((d["scan"], d["running_since"], "scan_end" in d), (code, since, keeps_end))
        self.assertEqual(reduce(scan={})["scan_end"], 0)

    def test_unrepaired_errors(self) -> None:
        d = reduce(scan=z.scrub("FINISHED", errors=3), data_errors=2)
        self.assertEqual((d["scan_errors"], d["data_errors"]), (3, 2))

    def test_usable_percent(self) -> None:
        self.assertEqual(reduce(used=22732451443136, usable=399750132032)["usable_pct"], 1.73)
        self.assertEqual(reduce(used=0, usable=0)["usable_pct"], 0)

    def test_unexpected_answers_are_refused(self) -> None:
        for value in ("", "ZBX_NOTSUPPORTED", '{"space":{},"status":{"pools":{}}}'):
            self.assertIsNone(js(g.JS_STATUS, value))

    def test_native_items(self) -> None:
        self.assertEqual([js(g.JS_PORTS, v) for v in ("", "tcp 2049\ntcp 2049", "rdma 20049\n", "rdma 20049\nrdma 20049\ntcp 2049\ntcp 2049")],
                         ["0", "1", "2", "3"])
        self.assertEqual([js(g.JS_STATE, v) for v in ("ONLINE\n", "DEGRADED", "SUSPENDED", "TRANSITIONING")], ["0", "1", "3", "7"])
        found = [{"basename": "state", "dirname": "/proc/spl/kstat/zfs/tank", "pathname": "/proc/spl/kstat/zfs/tank/state"}]
        self.assertEqual(json.loads(js(g.JS_POOLS, json.dumps(found))), [{"{#POOL}": "tank"}])


if __name__ == "__main__":
    unittest.main()
