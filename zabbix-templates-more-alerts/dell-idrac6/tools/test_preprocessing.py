#!/usr/bin/env python3
"""Decode traps in the formats written by the usual receivers (needs node). SPDX-License-Identifier: MIT"""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402
import live_scenarios as sc  # noqa: E402


def run(value: str) -> str:
    program = "process.stdout.write(String((function(value){" + g.JS_EVENT + "})(process.argv[1])))"
    r = subprocess.run(["node", "-e", program, value], capture_output=True, text=True, timeout=20)
    r.check_returncode()
    return r.stdout


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Decode(unittest.TestCase):
    def test_receiver_formats(self) -> None:
        for oid in ("SNMPv2-SMI::enterprises.3183.1.1.0.552707", ".1.3.6.1.4.1.3183.1.1.0.552707",
                    ".1.3.6.1.4.1.3183.1.1.552707", "DELL-ASF-MIB::asfPetEvts.0.552707"):
            self.assertEqual(run(sc.trap(0, oid=oid)), "[psu] critical: Power supply AC lost (552707)", oid)

    def test_other_traps_are_ignored(self) -> None:
        for oid in ("SNMPv2-MIB::coldStart", ".1.3.6.1.4.1.674.10892.2.0.1001", ".1.3.6.1.4.1.9999.3183.1.1", ".1.3.6.1.4.1.3183.1.2.0.552707"):
            self.assertEqual("", run(sc.trap(0, oid=oid)), oid)
        self.assertEqual("", run(""))

    def test_payload_is_not_taken_for_an_event(self) -> None:
        self.assertEqual("", run("SNMPv2-SMI::enterprises.3183.1.1.1  type=4  value=Hex-STRING: 44 45 4C 4C 262402"))

    def test_unknown_number(self) -> None:
        self.assertEqual(run(sc.trap(999999)), "[other] unknown: Event (999999)")

    def test_every_event_reaches_its_family(self) -> None:
        doc = g.build(g.FILES[0])["zabbix_export"]["templates"][0]
        steps = {i["key"]: i["preprocessing"][0]["parameters"][0] for i in doc["items"] if i["key"].startswith("dell.server.pet.state[")}
        for number, (family, level, _) in g.PET.items():
            text = run(sc.trap(number))
            hits = [k for k, pattern in steps.items() if re.search(pattern, text)]
            self.assertEqual(hits, [] if level == g.INFO else [f"dell.server.pet.state[{family}]"], text)

    def test_no_error_handler_on_javascript(self) -> None:
        """Zabbix accepts it at import and ignores it: a foreign trap made every item not supported."""
        for i in g.build(g.FILES[0])["zabbix_export"]["templates"][0]["items"]:
            for step in i.get("preprocessing", []):
                self.assertFalse(step["type"] == "JAVASCRIPT" and "error_handler" in step, i["key"])

    def test_every_alert_has_an_event_and_every_event_an_alert(self) -> None:
        for family, (_, alerts, _) in g.FAMILIES.items():
            levels = {lv for f, lv, _ in g.PET.values() if f == family} - {g.OK, g.INFO}
            self.assertEqual(levels, set(alerts), family)


if __name__ == "__main__":
    unittest.main()
