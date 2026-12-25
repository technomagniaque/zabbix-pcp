#!/usr/bin/env python3
"""Evaluate every alert with the DEFAULT macros on a disposable Zabbix server (see disposable-zabbix.sh).

    ../tools/disposable-zabbix.sh run python3 -u -B ../tools/live_defaults.py FOLDER [--file TEMPLATE.yaml]

live_test.py shortens some windows, so it cannot see a default value that Zabbix refuses to evaluate, such as the trend window 7d:now/h.
Here the host has no macro of its own, and receives ordinary values, in three cases: a new host without any value, the same host with its first
values, and a host with 26 hours of history and trends. No item or discovery rule may be unsupported. A trigger may be in the unknown state only
while it waits for data, which Zabbix does by design and which ends by itself; these are counted as "waiting". After 26 hours of history the only
accepted reasons are a nodata() window that has not elapsed since the host was created, and an item that has no previous value to compare with.
Dependencies between alerts are removed from the test copy, so more alerts are open than on a real host.

``FOLDER/tools/live_scenarios.py`` gives the values. The first value of each key in ``timeline()`` is the ordinary one, then ``live(0)`` for
the other keys. Optional: ``defaults()`` returns ({key: value}, [text of an alert]): pushed at the end of the third case, these values must
open these alerts. Calculated items are left as they are; everything that collects becomes a trapper, so a key that an agent would refuse is not seen.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live_test as lt  # noqa: E402

lt.COLLECTED = (*lt.COLLECTED, "SNMP_AGENT", "SNMP_TRAP", "SIMPLE", "INTERNAL")
TRAPPER, HOURS, UID = "2", 26, lt.extend.uid
NEW_ITEM = "item does not have enough data after server start or item creation"  # only given by nodata()
NO_DATA = ("not enough data", "cannot get values from value cache")
PREVIOUS = re.compile(r"function (?:change\(/[^/]+/(?P<a>.+)\)|last\(/[^/]+/(?P<b>.+),#2\)): ")


def load_scenarios(folder: Path):
    spec = importlib.util.spec_from_file_location("live_scenarios", folder / "tools" / "live_scenarios.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SPAN: dict[str, float] = {}
SLOW: dict[str, dict] = {}


def ordinary(sc, clock: int) -> dict[str, object]:
    """One value for each key, as if collected at ``clock`` (some documents contain their own time)."""
    if sc.__file__ in SLOW:
        return SLOW[sc.__file__]
    now = started = int(time.time())
    if sc.__file__ not in SPAN:
        SPAN[sc.__file__] = now - min(c for c, _, _ in sc.timeline(now))
        started = time.time()
    values: dict[str, object] = {}
    for _, key, value in sorted(sc.timeline(int(clock + SPAN[sc.__file__])), key=lambda v: v[0]):
        values.setdefault(key, value)
    for key, value in sc.live(0):
        values.setdefault(key, value)
    if time.time() - started > 5:  # a very long scenario: its first values serve for every clock
        SLOW[sc.__file__] = values
    return values


def without_dependencies(node) -> None:
    """While the alert that a trigger depends on is open, Zabbix does not record the state of this trigger: it would hide an unknown state,
    or keep one that has ended. Both were seen."""
    if isinstance(node, dict):
        if "expression" in node:
            node.pop("dependencies", None)
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            without_dependencies(v)


class Host:
    def __init__(self, api: lt.Api, template: str) -> None:
        self.api, self.name = api, f"defaults-{time.time_ns()}"
        self.id = api.host(self.name, [template])
        # 1 when the value cache of the server is full. Functions then answer "not enough data" although the values exist.
        # The other one is the free part of the trend cache, in %: without room the hourly trends are not built.
        self.cache = [api("item.create", {"hostid": self.id, "name": key, "key_": key, "type": 5, "value_type": 0, "delay": "10s"})["itemids"][0]
                      for key in ("zabbix[vcache,cache,mode]", "zabbix[wcache,trend,pfree]")]
        time.sleep(12)  # configuration cache of the disposable server: 5s

    def push(self, clock: float, values: dict) -> None:
        """Only the keys that exist as trappers: the others are calculated, or not discovered yet."""
        fed = {i["key_"] for method in ("item.get", "discoveryrule.get")
               for i in self.api(method, {"hostids": self.id, "output": ["key_"], "filter": {"type": TRAPPER}})}
        lt.push(self.api, self.name, [(clock, k, v) for k, v in values.items() if k in fed])

    def discover(self, sc, age: int = 0) -> None:
        """``age``: nothing may be newer than the history that follows. After a value of now, then older ones, the value cache of Zabbix
        does not see the older ones: avg(1d:now-1h) answers "not enough data" for good. A real host sends its values in order."""
        for step in range(2):  # rules that depend on a collected document, then the items they created
            clock = time.time() - age + step
            self.push(clock, dict(sc.DISCOVERY))
            time.sleep(3)
            if not sc.DISCOVERY:
                self.push(clock, ordinary(sc, int(clock)))
            time.sleep(15)

    def problems(self) -> list[str]:
        return sorted(p["name"] for p in self.api("problem.get", {"hostids": self.id, "output": ["name"]}))

    def count(self, key: str) -> int:
        item = self.api("item.get", {"hostids": self.id, "output": ["itemid", "value_type"], "filter": {"key_": key}})[0]
        return len(self.api("history.get", {"itemids": item["itemid"], "history": item["value_type"], "output": ["clock"], "limit": 2}))

    def waiting(self, error: str, history: bool) -> bool:
        if NEW_ITEM in error:
            return True
        if not error.rstrip(".").endswith(NO_DATA):
            return False
        previous = PREVIOUS.search(error)
        return not history or bool(previous) and self.count(previous["a"] or previous["b"]) < 2

    def check(self, step: str, history: bool = False) -> list[str]:
        triggers = self.api("trigger.get", {"hostids": self.id, "output": ["description", "state", "error"]})
        items = self.api("item.get", {"hostids": self.id, "output": ["itemid"]})
        unknown = [t for t in triggers if t["state"] == "1"]
        bad = [f"{step}: unknown state: {t['description']}: {t['error']}" for t in unknown if not self.waiting(t["error"], history)]
        waiting = len(unknown) - len(bad)
        bad += [f"{step}: unsupported: {e}" for e in lt.unsupported(self.api, self.id)]
        mode, trends = ({i["itemid"]: i for i in self.api("item.get", {"itemids": self.cache, "output": ["lastvalue", "lastclock"]})}[c] for c in self.cache)
        if "0" in (mode["lastclock"], trends["lastclock"]) or float(mode["lastvalue"]) != 0 or float(trends["lastvalue"]) < 5:
            raise SystemExit("FAIL: a cache of the test server is full, or its state is unknown: no result is reliable. Use a new server (ZBX_POD).")
        print(f"  {step}: {len(triggers)} triggers, {len(items) - len(self.cache)} items, {waiting} waiting for data, {len(bad)} error(s); open: {self.problems()}")
        return bad


def run(api: lt.Api, folder: Path, path: Path) -> list[str]:
    sc = load_scenarios(folder)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    old = doc["zabbix_export"]["templates"][0]["template"]
    # New UUIDs at each run: with the same ones, an import renames and changes the template of the previous run.
    stamp = time.time_ns()
    lt.extend.uid = lambda seed: UID(f"{stamp}/{seed}")
    copy, name = lt.trapper_copy(lt.extend._rename(doc, old, f"{old} defaults {stamp}"))
    tpl = copy["zabbix_export"]["templates"][0]
    for node in tpl["items"] + [p for r in tpl.get("discovery_rules", []) for p in [r, *r["item_prototypes"]]]:
        if node.get("type") == "TRAP":
            node.pop("snmp_oid", None)
    without_dependencies(copy)
    template = api.load(lt.extend.render(copy), name)

    new = Host(api, template)
    time.sleep(45)  # nodata() is evaluated every 30s
    errors = new.check("no value")
    new.discover(sc)
    for _ in range(8):
        new.push(time.time(), ordinary(sc, int(time.time())))
        time.sleep(5)
    errors += new.check("first values")

    host = Host(api, template)
    host.discover(sc, (HOURS + 1) * 3600)
    now = int(time.time())
    for clock in [now - h * 3600 for h in range(HOURS, 0, -1)] + [now - m * 60 for m in range(45, 0, -5)]:
        host.push(clock, ordinary(sc, clock))
        time.sleep(1)
    last, wanted = sc.defaults() if hasattr(sc, "defaults") else ({}, [])
    for _ in range(12):
        host.push(time.time(), ordinary(sc, int(time.time())) | last)
        time.sleep(5)
    errors += host.check(f"{HOURS} hours of history", history=True)
    problems = host.problems()
    return errors + [f"never fired with the default macros: {w}" for w in wanted if not any(w in p for p in problems)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--file", type=Path, help="only this template file, which may be outside the folder (previous version)")
    args = ap.parse_args()
    folder, api, failed = args.folder.resolve(), lt.Api(), 0
    for path in [args.file] if args.file else sorted(folder.glob("template_*.yaml")):
        print(f"== {folder.name}: {path.name}, default macros")
        errors = run(api, folder, path)
        for e in errors:
            print("  -", e)
        failed += bool(errors)
    print("FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
