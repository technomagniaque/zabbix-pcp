#!/usr/bin/env python3
"""Regression tests for the QNAP QTS-MIB template.

    QNAP_MIB=/path/to/NAS.mib python3 -m unittest tools/test_template.py

NAS.mib holds two modules (QTS-MIB, enterprises.55062, and NAS-MIB, enterprises.24681)
that reuse the same object names, so each module is resolved separately. The MIB tests
are skipped when no MIB file is found; the value-type tests always run.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

DEF_RE = re.compile(
    r"(?m)^[ \t]*([a-zA-Z][\w-]*)\s+(?:OBJECT-TYPE|OBJECT IDENTIFIER|MODULE-IDENTITY|OBJECT-IDENTITY)\b"
    r"(.*?)::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}",
    re.S,
)


def resolve_module(text: str) -> dict[str, str]:
    """Return {oid: object name} for one MIB module."""
    text = re.sub(r"--[^\n]*", "", text)
    parents = {m.group(1): (m.group(3), m.group(4)) for m in DEF_RE.finditer(text)}
    cache: dict[str, str | None] = {"enterprises": "1.3.6.1.4.1"}

    def oid(name: str, depth: int = 0) -> str | None:
        if name in cache:
            return cache[name]
        if name not in parents or depth > 64:
            return None
        parent, num = parents[name]
        base = oid(parent, depth + 1)
        cache[name] = None if base is None else f"{base}.{num}"
        return cache[name]

    return {o: n for n in parents if (o := oid(n))}


def load_mib() -> dict[str, str] | None:
    for cand in (os.environ.get("QNAP_MIB"), HERE.parent / "NAS.mib"):
        if cand and Path(cand).is_file():
            text = Path(cand).read_text(encoding="utf-8", errors="replace")
            out: dict[str, str] = {}
            for mod in re.finditer(r"(?ms)^[\w-]+ DEFINITIONS ::= BEGIN.*?^END", text):
                out.update(resolve_module(mod.group(0)))
            return out
    return None


def prototypes() -> dict[str, dict]:
    export = yaml.safe_load(gen.render_yaml())["zabbix_export"]["templates"][0]
    protos = {}
    for rule in export["discovery_rules"]:
        for proto in rule.get("item_prototypes", []):
            protos[proto["key"]] = proto
    return protos


class ValueTypeTest(unittest.TestCase):
    def test_signed_states_are_float(self) -> None:
        # fail/offline/error are negative in the MIB: an unsigned item turns unsupported on failure.
        protos = prototypes()
        for key in ("qnap.fan.status[{#SNMPINDEX}]", "qnap.psu.status[{#SNMPINDEX}]",
                    "qnap.lun.status[{#SNMPINDEX}]", "qnap.pool.status[{#SNMPINDEX}]",
                    "qnap.disk.smart[{#SNMPINDEX}]"):
            self.assertEqual(protos[key].get("value_type"), "FLOAT", key)

    def test_volume_ssd_cache_has_no_fault_trigger(self) -> None:
        proto = prototypes()["qnap.volume.status[{#SNMPINDEX}]"]
        self.assertNotIn("trigger_prototypes", proto)


class MibTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        mib = load_mib()
        if mib is None:
            raise unittest.SkipTest("NAS.mib not found: set QNAP_MIB=/path/to/NAS.mib")
        cls.mib = mib

    def name(self, oid: str) -> str | None:
        return self.mib.get(oid[:-2] if oid.endswith(".0") else oid)

    def test_vendor_oids_exist(self) -> None:
        missing = {k: v for k, v in gen.OIDS.items()
                   if (".55062." in v or ".24681." in v) and self.name(v) is None}
        self.assertEqual(missing, {})

    def test_column_meaning(self) -> None:
        self.assertEqual(self.name(gen.OIDS["volSSDCache"]), "volumeSSDCache")
        self.assertEqual(self.name(gen.OIDS["appDisplayPermission"]), "appDisplayPermission")
        self.assertEqual(self.name(gen.OIDS["poolStatus"]), "storagepoolStatus")


if __name__ == "__main__":
    unittest.main()
