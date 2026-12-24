#!/usr/bin/env python3
"""Run the JavaScript steps of the added items on real /proc and /sys samples (needs node).

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402


def discarded(code: str, value: str) -> bool:
    """The published step returns the marker that the next step discards."""
    step, check = g.extend.script(code)
    out = run(step["parameters"][0], value)
    return out is not None and re.search(check["parameters"][0], out) is not None


def run(code: str, value: str) -> str | None:
    """Result as text, or None when the script throws."""
    program = f"process.stdout.write(String((function (value) {{\n{code}\n}})(JSON.parse(process.argv[1]))));"
    r = subprocess.run(["node", "-e", program, json.dumps(value)], capture_output=True, text=True, timeout=20)
    return r.stdout if r.returncode == 0 else None


def entry(path: str) -> dict:
    return {"basename": path.rsplit("/", 1)[1], "dirname": path.rsplit("/", 1)[0], "pathname": path}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PreprocessingTest(unittest.TestCase):
    def test_interrupt_line(self) -> None:
        self.assertEqual(run(g.JS_SUM, " MCE:          0          3         12   Machine check exceptions"), "15")
        self.assertTrue(discarded(g.JS_SUM, ""))
        self.assertFalse(discarded(g.JS_SUM, " MCE:          0          3 "))

    def test_swap(self) -> None:
        self.assertEqual(run(g.JS_SWAP, "MemTotal: 9 kB\nSwapCached: 5 kB\nSwapTotal:       1000 kB\nSwapFree:         250 kB\n"), "75.00")
        self.assertTrue(discarded(g.JS_SWAP, "SwapTotal:       0 kB\nSwapFree:        0 kB\n"))

    def test_numa_node(self) -> None:
        text = ("Node 0 MemTotal:       32951476 kB\nNode 0 MemFree:          131080 kB\nNode 0 Active(file):      79792 kB\n"
                "Node 0 Inactive(file):   911812 kB\nNode 0 SReclaimable:      38076 kB\n")
        self.assertEqual(run(g.JS_NODE, text), "3.52")
        self.assertIsNone(run(g.JS_NODE, "unexpected"))

    def test_nodes_are_discovered_only_when_there_are_several(self) -> None:
        n0, n1 = (entry(f"/sys/devices/system/node/node{i}") for i in (0, 1))
        self.assertEqual(json.loads(run(g.JS_NODES, json.dumps([n0, n1]))), [{"{#NODE}": "0"}, {"{#NODE}": "1"}])
        self.assertEqual(run(g.JS_NODES, json.dumps([n0])), "[]")
        self.assertEqual(run(g.JS_NODES, "[]"), "[]")

    def test_other_directories_are_ignored(self) -> None:
        self.assertEqual(run(g.JS_EDAC, json.dumps([entry("/sys/devices/system/other/mc0")])), "[]")
        self.assertEqual(json.loads(run(g.JS_EDAC, json.dumps([entry("/sys/devices/system/edac/mc/mc0")]))), [{"{#MC}": "mc0"}])

    def test_root_port(self) -> None:
        path = "/sys/devices/pci0000:00/0000:00:01.0"
        self.assertEqual(json.loads(run(g.JS_AER, json.dumps([entry(path + "/aer_rootport_total_err_fatal")]))),
                         [{"{#AER.PATH}": path, "{#AER.PORT}": "0000:00:01.0"}])


if __name__ == "__main__":
    unittest.main()
