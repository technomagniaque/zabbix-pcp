#!/usr/bin/env python3
"""Check every MIKROTIK-MIB OID used by the generator against the MIB file.

    MIKROTIK_MIB=/path/to/MIKROTIK-MIB.mib python3 -m unittest tools/test_mib_oids.py

Without MIKROTIK_MIB, the test looks for the MIB next to the template (MIKROTIK-MIB.mib)
and skips with a clear message when none is found.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

DEF_RE = re.compile(
    r"(?m)^[ \t]*([a-zA-Z][\w-]*)\s+(?:OBJECT-TYPE|OBJECT IDENTIFIER|MODULE-IDENTITY|OBJECT-IDENTITY)\b"
    r"(.*?)::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}",
    re.S,
)
ROOTS = {"enterprises": "1.3.6.1.4.1"}


def mib_path() -> Path | None:
    for cand in (os.environ.get("MIKROTIK_MIB"), HERE.parent / "MIKROTIK-MIB.mib"):
        if cand and Path(cand).is_file():
            return Path(cand)
    return None


def resolve(text: str) -> dict[str, tuple[str, str]]:
    """Return {oid: (name, syntax)} for every object defined in the MIB text."""
    text = re.sub(r"--[^\n]*", "", text)
    parents: dict[str, tuple[str, int, str]] = {}
    for m in DEF_RE.finditer(text):
        name, body, parent, num = m.groups()
        syn = re.search(r"SYNTAX\s+([^\n]+)", body)
        parents[name] = (parent, int(num), syn.group(1).strip() if syn else "")
    cache: dict[str, str | None] = dict(ROOTS)

    def oid(name: str, depth: int = 0) -> str | None:
        if name in cache:
            return cache[name]
        if name not in parents or depth > 64:
            return None
        parent, num, _ = parents[name]
        base = oid(parent, depth + 1)
        cache[name] = None if base is None else f"{base}.{num}"
        return cache[name]

    return {o: (n, parents[n][2]) for n in parents if (o := oid(n))}


class MikrotikOidTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        path = mib_path()
        if path is None:
            raise unittest.SkipTest("MIKROTIK-MIB not found: set MIKROTIK_MIB=/path/to/MIKROTIK-MIB.mib")
        cls.mib = resolve(path.read_text(encoding="utf-8", errors="replace"))

    def lookup(self, oid: str) -> str | None:
        base = oid[:-2] if oid.endswith(".0") else oid
        found = self.mib.get(base)
        return found[0] if found else None

    def test_every_mikrotik_oid_exists(self) -> None:
        missing = {k: v for k, v in gen.OIDS.items() if v.startswith("1.3.6.1.4.1.14988") and not self.lookup(v)}
        self.assertEqual(missing, {}, "OIDs absent from MIKROTIK-MIB")

    def test_walk_subtrees_exist(self) -> None:
        for oid in gen.FAST_WALK_OIDS + gen.SLOW_WALK_OIDS + gen.SVC_WALK_OIDS + gen.IFSTATS_WALK_OIDS:
            if oid.startswith("1.3.6.1.4.1.14988"):
                self.assertIsNotNone(self.lookup(oid), oid)

    def test_known_regressions(self) -> None:
        # LTE table has no name column: .2 is RSSI, .3 RSRQ, .4 RSRP (fixed 2026-12-06).
        self.assertEqual(self.lookup(gen.OIDS["mtxrLTEModemSignalRSSI"]), "mtxrLTEModemSignalRSSI")
        self.assertEqual(self.lookup(gen.OIDS["mtxrLTEModemSignalRSRQ"]), "mtxrLTEModemSignalRSRQ")
        self.assertEqual(self.lookup(gen.OIDS["mtxrLTEModemSignalRSRP"]), "mtxrLTEModemSignalRSRP")
        self.assertEqual(self.lookup(gen.OIDS["mtxrLTEModemSignalSINR"]), "mtxrLTEModemSignalSINR")
        # IPsec counter is the scalar mtxrIkeSACount (.20.1.0), not .20.1.1.0.
        self.assertEqual(self.lookup(gen.OIDS["mtxrIkeSACount"]), "mtxrIkeSACount")
        self.assertEqual(self.lookup(gen.OIDS["mtxrHotspotHostCount"]), "mtxrHotspotHostCount")


if __name__ == "__main__":
    unittest.main()
