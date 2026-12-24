#!/usr/bin/env python3
"""Tests of the extended exporter (fake upsd) and of the added preprocessing (needs node).

    python3 -B tools/test_exporter.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402
import live_scenarios as sc  # noqa: E402

NAME = "files/zabbix-nut-exporter"


def load(path: Path, name: str):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ex = load(g.ROOT / NAME, "extended")
standard = load(g.extend.STANDARD / g.ROOT.name / NAME, "standard")
OPTS = {"timeout": 2, "username": "", "password": "", "interval": 1, "retries": 1}


class FakeUpsd(threading.Thread):
    """Two devices, one of them stale. ``clients``: answer to GET NUMLOGINS; None closes the connection."""

    def __init__(self, clients: str | None = "NUMLOGINS ups1 2") -> None:
        super().__init__(daemon=True)
        self.clients, self.seen = clients, []
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        self.start()

    def run(self) -> None:
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c) -> None:
        with c, c.makefile("rwb") as f:
            for raw in f:
                line = raw.decode().strip()
                self.seen.append(line)
                if line.startswith("GET NUMLOGINS") and self.clients is None:
                    c.shutdown(socket.SHUT_RDWR)
                    return
                f.write(({"VER": "upsd 2.8.1", "NETVER": "1.3",
                          "LIST UPS": 'BEGIN LIST UPS\nUPS ups1 "One"\nUPS old "Stale"\nEND LIST UPS',
                          "LIST VAR ups1": 'BEGIN LIST VAR ups1\nVAR ups1 ups.status "OL"\nVAR ups1 ups.load "40"\nEND LIST VAR ups1',
                          "LIST VAR old": "ERR DATA-STALE", "GET NUMLOGINS ups1": self.clients}.get(line, "ERR UNKNOWN-COMMAND") + "\n").encode())
                f.flush()


def poll(module, server: FakeUpsd):
    p = module.Poller("127.0.0.1", server.port, OPTS, threading.Event())
    p.poll_once()
    p.conn.close()
    return p


def run_js(code: str, value: str):
    script = "const f = new Function('value', process.argv[1]); try { console.log(JSON.stringify({ok: f(process.argv[2])})); } catch (e) { console.log(JSON.stringify({error: String(e)})); }"
    return json.loads(subprocess.run(["node", "-e", script, code, value], capture_output=True, text=True, check=True).stdout)


def device(available: int = 1, **variables) -> str:
    return json.dumps({"available": available, "vars": {k.replace("_", "."): v for k, v in variables.items()}})


class Exporter(unittest.TestCase):
    def test_clients_are_read(self):
        s = FakeUpsd()
        p = poll(ex, s)
        up, old = (p.devices[f"{n}@127.0.0.1:{s.port}"] for n in ("ups1", "old"))
        self.assertEqual(up["vars"]["upsd.clients"], "2")
        self.assertIn("upsd.clients", up["known_vars"] + list(up["vars"]))
        self.assertEqual((old["available"], old["vars"]), (0, {}))
        self.assertNotIn("GET NUMLOGINS old", s.seen)
        self.assertTrue(all(c.split()[0] in ("VER", "NETVER", "LIST", "GET", "LOGOUT") for c in s.seen), "read-only commands")

    def test_known_vars_let_the_discovery_see_the_value(self):
        s = FakeUpsd()
        self.assertIn("upsd.clients", poll(ex, s).devices[f"ups1@127.0.0.1:{s.port}"]["known_vars"])

    def test_refusal_changes_nothing_else(self):
        for answer in ("ERR UNKNOWN-COMMAND", "ERR ACCESS-DENIED", "NUMLOGINS ups1 many", "nonsense"):
            s = FakeUpsd(answer)
            p = poll(ex, s)
            self.assertEqual(p.state["connected"], 1, answer)
            self.assertEqual(p.devices[f"ups1@127.0.0.1:{s.port}"]["vars"], {"ups.status": "OL", "ups.load": "40"}, answer)

    def test_connection_lost_is_a_failure(self):
        self.assertEqual(poll(ex, FakeUpsd(None)).state["connected"], 0)

    def test_same_document_as_the_standard_exporter(self):
        s = FakeUpsd()
        new, old = poll(ex, s), poll(standard, s)
        for d in new.devices.values():
            d["vars"].pop("upsd.clients", None)
            d["known_vars"] = [k for k in d["known_vars"] if k != "upsd.clients"]
        self.assertEqual(new.devices, old.devices)
        self.assertEqual(set(new.state), set(old.state))


@unittest.skipUnless(subprocess.run(["which", "node"], capture_output=True).returncode == 0, "node is missing")
class Preprocessing(unittest.TestCase):
    def test_status_flags(self):
        for status, battery, avr in (("OL", 0, 0), ("OB DISCHRG", 1, 0), ("OL BOOST", 0, 2), ("OL TRIM CHRG", 0, 1), ("NOBODY", 0, 0), ("", 0, 0)):
            self.assertEqual(run_js(g.JS_ON_BATTERY, device(ups_status=status)), {"ok": battery}, status)
            self.assertEqual(run_js(g.JS_AVR, device(ups_status=status)), {"ok": avr}, status)
        self.assertIn("error", run_js(g.JS_ON_BATTERY, device(0)))

    def test_fingerprint(self):
        a, b = (run_js(g.JS_FINGERPRINT, device(input_voltage=v, output_voltage="120", ups_load="40")) for v in ("120", "121"))
        self.assertNotEqual(a, b)
        self.assertEqual(run_js(g.JS_FINGERPRINT, device(input_voltage="120", ups_load="40")), {"ok": "-"})
        self.assertIn("error", run_js(g.JS_FINGERPRINT, device(0)))

    def test_output_deviation(self):
        self.assertEqual(run_js(g.JS_OUTPUT, device(output_voltage="102", input_voltage_nominal="120")), {"ok": -15})
        self.assertEqual(run_js(g.JS_OUTPUT, device(output_voltage="230", output_voltage_nominal="230", input_voltage_nominal="120")), {"ok": 0})
        self.assertEqual(run_js(g.JS_OUTPUT, device(output_voltage="0", input_voltage_nominal="120", ups_status="OL")), {"ok": -100})
        self.assertEqual(run_js(g.JS_OUTPUT, device(output_voltage="0", input_voltage_nominal="120", ups_status="OL OFF")), {"ok": 0})
        self.assertIn("error", run_js(g.JS_OUTPUT, device(output_voltage="120")))

    def test_shutdown_timer(self):
        for timer, status, want in (("120", "OB LB", 120), ("-60", "OL", 0), ("0", "OL", 0), ("120", "FSD OB LB", 0)):
            self.assertEqual(run_js(g.JS_TIMER, device(ups_timer_shutdown=timer, ups_status=status)), {"ok": want}, timer)
        self.assertIn("error", run_js(g.JS_TIMER, device(ups_status="OL")))

    def test_battery_date(self):
        want = 1622505600  # 2021-06-01
        for text in ("2021/06/01", "2021-06-01", "06/01/21", "06/01/2021", "2021/06/01 10:00"):
            self.assertEqual(run_js(g.JS_DATE, device(battery_date=text)), {"ok": want}, text)
        for text in ("CPS", "", "2001/09/25", "2099/01/01", "13/45", "not set"):
            self.assertEqual(run_js(g.JS_DATE, device(battery_date=text)), {"ok": 0}, text)
        self.assertEqual(run_js(g.JS_DATE, device(battery_date="CPS", battery_mfr_date="2021/06/01")), {"ok": want})

    def test_uptime(self):
        self.assertEqual(run_js(g.JS_UPTIME, json.dumps({"seq": 47, "interval": 2.0})), {"ok": 90})

    def test_scenario_document_is_what_the_exporter_writes(self):
        real = ex.document([poll(ex, FakeUpsd())], 1, {"interval": "1"})
        fake = json.loads(sc.document(time.time()))
        self.assertEqual(set(real["exporter"]), set(fake["exporter"]))
        self.assertLessEqual(set(next(iter(fake["servers"].values()))), set(next(iter(real["servers"].values()))))
        self.assertEqual(set(next(iter(real["devices"].values()))), set(next(iter(fake["devices"].values()))))


if __name__ == "__main__":
    unittest.main()
