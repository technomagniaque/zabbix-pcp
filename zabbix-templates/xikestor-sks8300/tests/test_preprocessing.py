#!/usr/bin/env python3
"""Unit tests of the preprocessing of the private UNIPOE items, on real device data.

The template is generated, then each dependent item's preprocessing steps are replayed on a walk
built from three synchronized SNMP/CLI captures of an SKS8300-8X family switch (firmware
V300SP10250312): SNMP walk value, regular expression, multiplier, and the calculated memory
utilization script (played by node, when it is installed). Python's re module stands in for PCRE (the patterns only use \\s, [0-9],
groups and literals, which behave the same in both).

Run: python3 -m unittest discover -s tests  (from the template directory)

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import generate_template as gen  # noqa: E402
import validate_template as val  # noqa: E402

BASE = gen.UNIPOE_SYSTEM
FLASH_TEXT = ("total  14365K\n-rw-        14706767        nos.img\n-rw-        2149            startup.cfg\n"
              "\nDrive : flash:\nSize:30.0M  Used:14.9M  Available:15.1M  Use:50%\n")
MEM_TOTAL = 536870912
MEM_FREE_CLI = 302444544          # CLI: "total 512 MB, free 302444544 bytes, usage is 43.67%"
MEM_USED = 234426368              # SNMP .7

# CLI idle % (5 s, 30 s, 5 min, since boot) and SNMP busy % (.10, .14, .15, .16, .17), three captures.
CAPTURES = [
    {"idle": (41, 79, 83, 89), "busy5s": 59, "busy30s": 21, "busy1m": 27, "busy5m": 17, "busyboot": 11},
    {"idle": (47, 71, 82, 89), "busy5s": 53, "busy30s": 29, "busy1m": 27, "busy5m": 18, "busyboot": 11},
    {"idle": (58, 68, 83, 89), "busy5s": 42, "busy30s": 32, "busy1m": 26, "busy5m": 17, "busyboot": 11},
]


def build_walk(cap: dict) -> str:
    """Text of a walk[] of the UNIPOE subtree, in the format produced by Zabbix (net-snmp style)."""
    vals = [
        (1, 'STRING: "RTL8390"'),
        (2, f"INTEGER: {cap['idle'][0]}"), (3, f"INTEGER: {cap['idle'][1]}"),
        (4, f"INTEGER: {cap['idle'][2]}"), (5, f"INTEGER: {cap['idle'][3]}"),
        (6, f"INTEGER: {MEM_TOTAL}"), (7, f"INTEGER: {MEM_USED}"),
        (8, "INTEGER: 30"), (9, "INTEGER: 0"),
        (10, f"INTEGER: {cap['busy5s']}"),
        (12, 'STRING: "' + FLASH_TEXT + '"'),
        (13, f"INTEGER: {cap['busy5s']}"),
        (14, f"INTEGER: {cap['busy30s']}"), (15, f"INTEGER: {cap['busy1m']}"),
        (16, f"INTEGER: {cap['busy5m']}"), (17, f"INTEGER: {cap['busyboot']}"),
    ]
    return "\n".join(f".{BASE}.{n}.0 = {v}" for n, v in vals)


WALK_LINE_RE = re.compile(r'^\.?([0-9.]+) = [A-Za-z0-9-]+: ("(?:[^"\\]|\\.)*"|[^\n]*)', re.M | re.S)


def snmp_walk_value(walk: str, oid: str) -> str:
    for m in WALK_LINE_RE.finditer(walk):
        if m.group(1) == oid:
            v = m.group(2)
            return v[1:-1] if v.startswith('"') else v
    raise LookupError(oid)


def zbx_regex(value: str, pattern: str, output: str) -> str:
    m = re.search(pattern, value)
    if m is None:
        raise ValueError(f"no match for {pattern!r}")
    return re.sub(r"\\([0-9])", lambda g: m.group(int(g.group(1))) or "", output)


def run_js(code: str, value: str) -> str:
    """Same contract as Zabbix: the script is the body of function(value). A script that throws raises CalledProcessError."""
    program = f"process.stdout.write(String((function (value) {{{code}\n}})(require('fs').readFileSync(0, 'utf8'))))"
    return subprocess.run(["node", "-e", program], input=value, capture_output=True, text=True, check=True).stdout


def run_steps(item: dict, walk: str) -> float | str:
    value: float | str = walk
    for step in item["preprocessing"]:
        t, p = step["type"], step["parameters"]
        if t == "SNMP_WALK_VALUE":
            value = snmp_walk_value(str(value), p[0])
        elif t == "REGEX":
            value = zbx_regex(str(value), p[0], p[1])
        elif t == "MULTIPLIER":
            value = float(value) * float(p[0])
        elif t == "JAVASCRIPT":
            value = run_js(p[0], str(value))
        elif t == "DISCARD_UNCHANGED_HEARTBEAT":
            continue
        else:
            raise NotImplementedError(t)
    if item.get("value_type", "UNSIGNED") == "UNSIGNED":
        return int(float(value))          # Zabbix truncates the decimal part
    if item.get("value_type") == "FLOAT":
        return float(value)
    return value


class TemplatePreprocessingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = yaml.safe_load(gen.render())
        cls.items = {it["key"]: it for it in data["zabbix_export"]["templates"][0]["items"]}

    def values(self, cap: dict) -> dict:
        walk = build_walk(cap)
        return {k: run_steps(it, walk) for k, it in self.items.items()
                if it.get("master_item", {}).get("key") == gen.PERF_WALK_KEY
                and k != gen.MEM_UTIL_KEY}   # has its own test, which needs node

    def test_cpu_busy_matches_cli_idle(self):
        for cap in CAPTURES:
            v = self.values(cap)
            self.assertEqual(v["sks8300.cpu.util[5s]"], 100 - cap["idle"][0])
            self.assertEqual(v["sks8300.cpu.util[30s]"], 100 - cap["idle"][1])
            self.assertEqual(v["sks8300.cpu.util[5m]"], 100 - cap["idle"][2])
            self.assertEqual(v["sks8300.cpu.util[1m]"], cap["busy1m"])

    def test_memory(self):
        v = self.values(CAPTURES[0])
        self.assertEqual(v["sks8300.memory.total"], MEM_TOTAL)
        self.assertEqual(v["sks8300.memory.used"], MEM_TOTAL - MEM_FREE_CLI)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_memory_utilization(self):
        item = self.items["sks8300.memory.util"]
        walk = build_walk(CAPTURES[0])
        self.assertAlmostEqual(run_steps(item, walk), 43.67, places=2)
        without_used = "\n".join(x for x in walk.splitlines() if not x.startswith(f".{BASE}.7.0"))
        for bad in ("", without_used, walk.replace(f"INTEGER: {MEM_TOTAL}", "INTEGER: 0")):
            with self.assertRaises(subprocess.CalledProcessError):
                run_steps(item, bad)

    def test_flash(self):
        v = self.values(CAPTURES[0])
        self.assertEqual(v["sks8300.flash.util"], 50.0)
        self.assertEqual(v["sks8300.flash.total"], 30 * 1048576)
        self.assertEqual(v["sks8300.flash.used"], int(14.9 * 1048576))
        self.assertEqual(v["sks8300.flash.free"], int(15.1 * 1048576))

    def test_flash_regex_on_other_values(self):
        text = "Drive : flash:\nSize:30.0M  Used:28.4M  Available:1.6M  Use:94%\n"
        self.assertEqual(zbx_regex(text, gen.FLASH_REGEX["util"], "\\1"), "94")
        self.assertEqual(zbx_regex(text, gen.FLASH_REGEX["free"], "\\1"), "1.6")
        with self.assertRaises(ValueError):
            zbx_regex("garbage", gen.FLASH_REGEX["util"], "\\1")

    def test_chip_string(self):
        self.assertEqual(self.values(CAPTURES[0])["sks8300.chip.name"], "RTL8390")


class HalfDuplexTest(unittest.TestCase):
    def test_alert_counts_several_readings(self):
        rule = next(r for r in yaml.safe_load(gen.render())["zabbix_export"]["templates"][0]["discovery_rules"] if r["key"] == "sks8300.if.discovery")
        duplex = next(i for i in rule["item_prototypes"] if i["key"].startswith("sks8300.if.duplex["))
        self.assertNotIn("DISCARD_UNCHANGED_HEARTBEAT", [s["type"] for s in duplex["preprocessing"]])
        self.assertIn('5m,"eq","2")>=3', duplex["trigger_prototypes"][0]["expression"])


class ComplementRuleTest(unittest.TestCase):
    def setUp(self):
        val.errors.clear()

    def test_traffic_oid_is_rejected(self):
        val.check_oid("t", "1.3.6.1.2.1.31.1.1.1.6", set(gen.OIDS.values()))       # ifHCInOctets
        val.check_oid("t", "1.3.6.1.2.1.16.1.1.1", set(gen.OIDS.values()))         # etherStatsEntry
        self.assertEqual(sum("owned by RMON" in e for e in val.errors), 2)

    def test_unknown_private_oid_is_rejected(self):
        val.check_oid("t", BASE + ".8.0", {BASE + ".8.0"})
        self.assertTrue(any("unknown meaning" in e for e in val.errors))

    def test_template_oids_are_clean(self):
        self.assertEqual(val.main(), 0, val.errors)


if __name__ == "__main__":
    unittest.main()
