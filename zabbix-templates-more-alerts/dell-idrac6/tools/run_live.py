#!/usr/bin/env python3
"""../../tools/live_test.py for a template that only has SNMP, trap and internal items, and no discovery rule.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

* SNMP, trap and internal items become trappers in the test copy, and the hosts get an SNMP interface;
* the values are pushed one clock at a time: the items of a trigger would otherwise not move at the same pace;
* the alerts listed in ``EXPECT`` of the scenarios are checked on the way;
* an alert closed by hand must stay closed;
* a second host that never receives a trap must keep all its triggers in a known state.

SPDX-License-Identifier: MIT
"""
import itertools
import sys
import time
import types
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import live_test  # noqa: E402

live_test.COLLECTED = (*live_test.COLLECTED, "SNMP_AGENT", "SNMP_TRAP", "INTERNAL")
send, trapper_copy, fire_all = live_test.push, live_test.trapper_copy, live_test.fire_all
sc = None
late: list[str] = []
quiet: dict[str, str] = {}


def safe_load(text):
    doc = yaml.safe_load(text)
    doc["zabbix_export"]["templates"][0].setdefault("discovery_rules", [])
    return doc


def copy_without_oid(doc):
    out, name = trapper_copy(doc)
    for i in out["zabbix_export"]["templates"][0]["items"]:
        i.pop("snmp_oid", None)
    return out, name


def new_host(api, name, templates, macros=None, port=10050):
    group = api("hostgroup.get", {"output": ["groupid"], "limit": 1})[0]
    common = {"main": 1, "useip": 1, "ip": "127.0.0.1", "dns": ""}

    def create(host):
        return api("host.create", {
            "host": host, "groups": [group], "templates": [{"templateid": t} for t in templates],
            "macros": [{"macro": k, "value": v} for k, v in (macros or {}).items()],
            "interfaces": [common | {"type": 2, "port": "161", "details": {"version": 2, "bulk": 1, "community": "{$SNMP_COMMUNITY}"}}]})["hostids"][0]
    if name.startswith("live-"):
        quiet["name"], quiet["id"] = f"quiet-{name}", create(f"quiet-{name}")
    return create(name)


def check(api, host, wanted):
    """Wait up to 15 s for the expected states, since the values are processed in the background."""
    end = time.time() + 15
    while True:
        now = {t["description"]: int(t["value"]) for t in api("trigger.get", {"host": host, "output": ["description", "value"]})}
        wrong = [(n, v) for n, v in wanted if now.get(n) != v]
        if not wrong or time.time() > end:
            return [f"{n}: expected state {v}, got {now.get(n)}" for n, v in wrong]
        time.sleep(1)


def push(api, host, values):
    if len(values) <= 4:
        send(api, host, values)
        send(api, quiet["name"], [v for v in values if v[1] in (sc.g.UPTIME, sc.g.STATUS)])
        return
    started = time.time()
    for clock, part in itertools.groupby(values, key=lambda v: v[0]):
        send(api, host, [(time.time() if clock > started - 60 else clock, k, v) for _, k, v in part])
        time.sleep(1.1)  # history.push gives no order to two values of the same second
        late.extend(check(api, host, sc.EXPECT.get(clock, [])))


def manual_close(api, host):
    """An alert closed by hand stays closed, even when the health status moves and no "cleared" event came."""
    name = f"{sc.g.P}Fan has failed"
    send(api, host, [(time.time(), sc.g.TRAPS, sc.trap(262402))])
    errors = check(api, host, [(name, 1)])
    time.sleep(150)
    errors += check(api, host, [(name, 1)])  # still open after the 2 minutes of the problem expression
    problem = [p for p in api("problem.get", {"output": ["eventid", "name"], "hostids": api("host.get", {"filter": {"host": host}})[0]["hostid"]}) if p["name"] == name]
    api("event.acknowledge", {"eventids": [p["eventid"] for p in problem], "action": 1})
    errors += check(api, host, [(name, 0)])
    send(api, host, [(time.time(), sc.g.STATUS, 4)])
    time.sleep(70)
    errors += check(api, host, [(name, 0)])
    print(f"  manual close: {'OK' if not errors else errors}")
    return [f"manual close: {e}" for e in errors]


def fire(api, folder, filename, scenarios):
    global sc
    sc = scenarios  # the instance loaded by live_test, whose timeline fills EXPECT
    errors = fire_all(api, folder, filename, scenarios) + late
    triggers = api("trigger.get", {"hostids": quiet["id"], "output": ["description", "state", "value", "error"]})
    print(f"  {sum(map(len, sc.EXPECT.values()))} states checked on the way, {len(late)} wrong; host without traps: {len(triggers)} triggers")
    errors += [f"host without traps: {t['description']}: {t['error'] or 'in problem state'}" for t in triggers if t["state"] == "1" or t["value"] == "1"]
    return errors + manual_close(api, quiet["name"].removeprefix("quiet-"))


live_test.yaml = types.SimpleNamespace(safe_load=safe_load)
live_test.trapper_copy, live_test.push, live_test.fire_all, live_test.Api.host = copy_without_oid, push, fire, new_host
raise SystemExit(live_test.main())
