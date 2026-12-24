#!/usr/bin/env python3
"""Tests of the extended exporter (fake systemctl and database) and of the added preprocessing (needs node).

    python3 -B tools/test_exporter.py

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as g  # noqa: E402
import live_scenarios as sc  # noqa: E402

sys.dont_write_bytecode = True
NAME = "files/zabbix-server-extra-exporter"


def load(path: Path):
    loader = importlib.machinery.SourceFileLoader(path.parts[-3].replace("-", "_") + str(len(path.parts)), str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


ex = load(g.ROOT / NAME)
standard = load(g.extend.STANDARD / g.ROOT.name / NAME)


class FakeDb:
    """Answers each query from a table; a value that is an exception is raised."""
    closed = 0

    def __init__(self, **answers) -> None:
        self.answers = {"SQL_FAST": (40, 1, 5, 0, 1, 1, 1, 1, 9, 1, 0), "SQL_DB_SIZE": (1000,), "SQL_HAS_TSDB": (True,), "SQL_TSDB_CHUNKS": (9, 8),
                        "SQL_HEALTH": (1000, 1001, 41, 97, 3.37, 170000), "SQL_XACTS": (0, 0), "SQL_LOCKS": (0, 0), "SQL_LOCKS_13": (7, 7),
                        "SQL_TSDB_JOBS": (0, "", 0), "SQL_TSDB_COMPRESS_LAG": (14000,), "SQL_OLDEST_HISTORY": (61 * 86400,),
                        "SQL_SETTINGS": (1, 1, "60d"), "SQL_CONFIG": (1, 1, "30d"), "tables": (True, False)} | answers
        self.log: list[str] = []

    def cursor(self):
        return contextlib.nullcontext(self)

    def execute(self, sql: str) -> None:
        self.log.append(sql)
        name = next((n for n in self.answers if getattr(ex, n, None) == sql), "tables" if "to_regclass" in sql else None)
        self.row = self.answers.get(name)
        if isinstance(self.row, Exception):
            raise self.row

    def fetchone(self):
        return self.row

    def close(self) -> None:
        self.closed = 1


def systemctl(units: dict[str, dict]):
    def run(cmd, **_):
        names = cmd[2:] if cmd[1] == "is-active" else cmd[cmd.index("--") + 1:]
        if cmd[1] == "is-active":
            text = "".join(units[n].get("ActiveState", "inactive") + "\n" for n in names)
        else:
            text = "\n".join("".join(f"{k}={v}\n" for k, v in units[n].items()) for n in names)
        return subprocess.CompletedProcess(cmd, 0, text, "")
    return mock.patch.object(ex.subprocess, "run", run)


def unit(state="active", restarts=0, result="success", ended=0, load="loaded") -> dict:
    return {"LoadState": load, "ActiveState": state, "NRestarts": restarts, "Result": result, "ExecMainExitTimestampMonotonic": ended}


class ConfigTest(unittest.TestCase):
    def test_durations(self) -> None:
        self.assertEqual([ex.parse_duration(t) for t in ("90", "26h", "32d", "2w", " 5m ")], [90, 93600, 2764800, 1209600, 300])
        self.assertRaises(ValueError, ex.parse_duration, "soon")

    def test_jobs_with_mistakes_are_reported_not_fatal(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(ex.parse_jobs("a:26h, b@x.service:1d,c,d:,:5h,e:0,f:x,"), {"a": 93600, "b@x.service": 86400})
        self.assertEqual(err.getvalue().count("ignored"), 5)
        self.assertEqual(ex.parse_jobs(""), {})


class JobTest(unittest.TestCase):
    def read(self, u: dict) -> dict:
        with systemctl({"b": u}):
            return ex.read_jobs({"b": 60}, ex.show_units(["b"]), now=100000, mono=5000)["b"]

    def test_success(self) -> None:
        self.assertEqual(self.read(unit("inactive", ended=4000 * 10**6)), {"max_age": 60, "result": "success", "last_success": 99000})

    def test_failure_has_no_success_time(self) -> None:
        self.assertEqual(self.read(unit("failed", result="exit-code", ended=4000 * 10**6)), {"max_age": 60, "result": "exit-code"})

    def test_nothing_is_said_during_a_run(self) -> None:
        self.assertEqual(self.read(unit("activating")), {"max_age": 60})

    def test_after_a_reboot_the_time_is_unknown(self) -> None:
        self.assertNotIn("last_success", self.read(unit("inactive")))

    def test_wrong_name(self) -> None:
        self.assertEqual(self.read(unit("inactive", load="not-found"))["result"], "unit not-found")

    def test_systemctl_failure(self) -> None:
        with mock.patch.object(ex.subprocess, "run", side_effect=OSError):
            self.assertEqual(ex.show_units(["b"]), {})
        self.assertEqual(ex.read_jobs({"b": 60}, {}, 1, 1), {})


class HealthTest(unittest.TestCase):
    def poll(self, tsdb: bool = True, **answers) -> tuple[dict, FakeDb]:
        db = FakeDb(**answers)
        return ex.poll_health(db, tsdb), db

    def test_healthy(self) -> None:
        out, db = self.poll()
        self.assertEqual(out["health"]["ok"], 1)
        self.assertEqual(out["health"]["crash_time"], 0)
        self.assertAlmostEqual(out["health"]["conns_pct"], 42.27)
        self.assertEqual(out["tsdb"]["retention_lag_s"], 86400)
        self.assertTrue(db.log[0].startswith("SET statement_timeout"))
        self.assertEqual(db.log[-1], "RESET statement_timeout")

    def test_crash_recovery(self) -> None:
        self.assertEqual(self.poll(SQL_HEALTH=(1000, 5000, 1, 97, 3, 170000))[0]["health"]["crash_time"], 5000)

    def test_missing_permission_is_an_error(self) -> None:
        health = self.poll(SQL_HEALTH=(1000, None, 0, 97, 3, 170000))[0]["health"]
        self.assertEqual(health["ok"], 0)
        self.assertIn("pg_monitor", health["error"])
        self.assertNotIn("crash_time", health)

    def test_old_postgresql(self) -> None:
        self.assertEqual(self.poll(SQL_HEALTH=(1000, 1001, 1, 97, 3, 130000))[0]["health"]["lock_wait_s"], 7)

    def test_without_timescaledb(self) -> None:
        self.assertNotIn("tsdb", self.poll(tsdb=False)[0])

    def test_retention(self) -> None:
        self.assertEqual(self.poll(tables=(False, True))[0]["tsdb"]["retention_lag_s"], 31 * 86400)  # Zabbix 7.0
        for case in ({"SQL_SETTINGS": (1, 0, "60d")}, {"SQL_SETTINGS": (0, 1, "60d")}, {"tables": (False, False)}, {"SQL_OLDEST_HISTORY": (None,)}):
            with self.subTest(case):
                self.assertNotIn("retention_lag_s", self.poll(**case)[0]["tsdb"])

    def test_nothing_to_compress(self) -> None:
        for lag in (None, -5000):
            self.assertEqual(self.poll(SQL_TSDB_COMPRESS_LAG=(lag,))[0]["tsdb"]["compress_lag_s"], 0)

    def test_timeout_is_reset(self) -> None:
        db = FakeDb(SQL_LOCKS=RuntimeError("canceling statement due to statement timeout"))
        self.assertRaises(RuntimeError, ex.poll_health, db, True)
        self.assertEqual(db.log[-1], "RESET statement_timeout")


class DocumentTest(unittest.TestCase):
    def poll(self, module, db) -> dict:
        cfg = dict(module.DEFAULTS, SERVICES="nginx!", TCP_PORTS="") | ({"JOBS": "b:26h"} if "JOBS" in module.DEFAULTS else {})
        with mock.patch.object(module, "connect_pg", return_value=db), systemctl({"nginx": unit(restarts=203), "b": unit("inactive")}):
            return module.Collector(cfg).poll_once(force_slow=True)

    def test_fields_of_the_standard_version_are_unchanged(self) -> None:
        old, new = self.poll(standard, FakeDb()), self.poll(ex, FakeDb())
        for doc in (old, new):  # not comparable: time and version
            doc["pg"].pop("response_time")
            doc["pg_slow"].pop("ts")
            for k in ("ts", "exporter_version"):
                doc.pop(k)
        self.assertEqual(new["services"]["nginx"].pop("restarts"), 203)
        self.assertEqual({k: new.pop(k) for k in ("health", "tsdb", "jobs")}.keys(), {"health", "tsdb", "jobs"})
        self.assertEqual(new, old)

    def test_health_failure_does_not_stop_the_rest(self) -> None:
        doc = self.poll(ex, FakeDb(SQL_XACTS=RuntimeError("canceling statement\nmore")))
        self.assertEqual(doc["health"], {"ok": 0, "error": "canceling statement"})
        self.assertEqual((doc["pg"]["ok"], doc["pg_slow"]["ok"]), (1, 1))
        self.assertNotIn("tsdb", doc)

    def test_database_down(self) -> None:
        doc = self.poll(ex, FakeDb(SQL_FAST=RuntimeError("connection refused")))
        self.assertEqual((doc["pg"]["ok"], doc["health"]), (0, {"ok": 0, "error": "connection refused"}))
        self.assertEqual(doc["services"]["nginx"]["active"], 1)

    def test_scenarios_send_the_same_fields(self) -> None:
        fake, real = json.loads(sc.exporter(0)), self.poll(ex, FakeDb())
        for block in ("health", "tsdb"):
            self.assertEqual(fake[block].keys(), real[block].keys())


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PreprocessingTest(unittest.TestCase):
    def run_js(self, code: str, value: str) -> str:
        for name, default, _ in g.MACROS:
            code = code.replace("{$ZBXPG." + name + "}", default)
        r = subprocess.run(["node", "-e", f"process.stdout.write(String((function (value) {{{code}}})({json.dumps(value)})))"], capture_output=True, text=True)
        if r.returncode:
            raise ValueError(r.stderr)
        return r.stdout

    def test_busy_ignores_the_housekeeper(self) -> None:
        self.assertEqual(json.loads(self.run_js(g.JS_BUSY, sc.stats(0, 0, 0, syncer=97))), {"max": 97, "names": "history syncer"})
        self.assertEqual(json.loads(self.run_js(g.JS_BUSY, sc.stats(0, 0, 0))), {"max": 5, "names": "none"})

    def test_refused_statistics_are_an_error(self) -> None:
        self.assertRaises(ValueError, self.run_js, g.JS_STATS, '{"response":"failed","info":"Permission denied."}')

    def test_queue(self) -> None:
        self.assertEqual([self.run_js(g.JS_QUEUE, v) for v in ('{"response":"success","queue":8}', "8")], ["8", "8"])
        self.assertRaises(ValueError, self.run_js, g.JS_QUEUE, '{"response":"failed"}')

    def test_job_discovery(self) -> None:
        self.assertEqual(json.loads(self.run_js(g.JS_JOBS, sc.exporter(0))), [{"{#ZBXPG.JOB}": "zabbix-backup", "{#ZBXPG.JOB.MAX_AGE}": "93600"}])
        self.assertEqual(self.run_js(g.JS_JOBS, sc.exporter(0, extended=False)), "[]")


if __name__ == "__main__":
    unittest.main()
