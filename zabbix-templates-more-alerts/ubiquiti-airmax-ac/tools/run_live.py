#!/usr/bin/env python3
"""../../tools/live_test.py for this SNMP template, then two more hosts: a station end without the optional values, and both ends of a bridge that is cut.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

SPDX-License-Identifier: MIT
"""
import time

import snmp_copy
import yaml

import live_scenarios as sc

lt = snmp_copy.live_test
snmp_copy.install()
fire_all = lt.fire_all
FAR = {"{$AIRMAX.LINK.CONTROL}": "0", "{$AIRMAX.PING.WINDOW}": "4m"}
P = "Ubiquiti airMAX: "


def new_host(api, name, template, macros, discovery):
    hostid = api.host(name, [template], macros)
    time.sleep(12)
    lt.push(api, name, [(0, k, v) for k, v in discovery.items()])
    lt.wait("discovery", lambda: api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]}))
    return hostid


def opened(api, hostid, start=0, end=2**31 - 1):
    return [(int(e["clock"]), e["name"]) for e in api("event.get", {"hostids": hostid, "source": 0, "object": 0, "value": 1, "time_from": start, "time_till": end, "output": ["clock", "name"], "sortfield": "eventid"})]


def shower(api, scenarios):
    host = api("host.get", {"search": {"host": "live-"}, "startSearch": True, "output": ["hostid"]})[-1]
    names = opened(api, host["hostid"], *scenarios.RAIN)
    last = {}
    for e in api("event.get", {"hostids": host["hostid"], "source": 0, "object": 0, "output": ["objectid", "clock", "value", "name", "opdata"], "sortfield": "eventid"}):
        if e["value"] == "1":
            last[e["objectid"]] = e
        elif e["objectid"] in last:
            begun = last[e["objectid"]]
            print(f"    open for {(int(e['clock']) - int(begun['clock'])) / 3600:.1f}h: {begun['name']} | {begun['opdata']}")
    print(f"  shower of 20 minutes: {len(names)} alert(s) opened")
    return [f"shower: opened {n}" for _, n in names]


def bare(api, doc, base, template):
    name = f"bare-{int(time.time())}"
    hostid = new_host(api, name, template, {}, sc.bare_discovery())
    time.sleep(12)
    lt.push(api, name, sc.bare_timeline(int(time.time())))
    time.sleep(10)
    added = lt.cv.added_triggers(base, doc)
    prototypes = {t["triggerid"]: t["description"] for t in api("triggerprototype.get", {"hostids": hostid, "output": ["description"]})}
    unknown = {"added": [], "standard": []}
    for t in api("trigger.get", {"hostids": hostid, "output": ["description", "error"], "filter": {"state": 1}, "selectTriggerDiscovery": ["parent_triggerid"]}):
        source = prototypes.get((t.get("triggerDiscovery") or {}).get("parent_triggerid"), t["description"])
        unknown["added" if source in added else "standard"].append(f"{t['description']}: {t['error']}")
    problems = sorted(p["name"] for p in api("problem.get", {"hostids": hostid, "output": ["name"]}))
    print(f"  bare station end: unknown state: {len(unknown['added'])} added alert(s), {len(unknown['standard'])} of the standard version; open: {problems}")
    for e in unknown["standard"]:
        print("    standard:", e)
    errors = [f"bare station end: unsupported {e}" for e in lt.unsupported(api, hostid)]
    errors += [f"bare station end: not open: {n}" for n in sc.BARE_OPEN if not any(n in p for p in problems)]
    errors += [f"bare station end: opened {n}" for _, n in opened(api, hostid) if any(c in n for c in sc.BARE_CLOSED)]
    return errors + [f"bare station end: unknown state: {e}" for e in unknown["added"]]


def bridge(api, template):
    """Set up as the README says, the cut of the bridge opens one alert. A far end left with the default macros shows what it avoids."""
    stamp = int(time.time())
    names = {k: f"{k}-{stamp}" for k in ("near", "far", "plain")}
    ids = {k: new_host(api, names[k], template, FAR if k == "far" else {}, sc.DISCOVERY) for k in names}

    def trigger(host, text):
        return api("trigger.get", {"hostids": ids[host], "search": {"description": P + text}, "output": ["triggerid", "description"], "selectDependencies": ["triggerid"]})[0]

    dead = trigger("far", "Unavailable by ICMP ping")
    causes = [trigger("near", t)["triggerid"] for t in ("Wireless link down", "Unavailable by ICMP ping")]
    api("trigger.update", {"triggerid": dead["triggerid"], "dependencies": dead["dependencies"] + [{"triggerid": c} for c in causes]})
    time.sleep(12)
    for clock, near, far in sc.bridge_timeline(int(time.time())):
        for host, values in (("near", near), ("far", far), ("plain", far)):
            snmp_copy.send(api, names[host], [(clock, k, v) for k, v in values.items()])
        time.sleep(1)
    time.sleep(10)
    seen = {k: [n for _, n in opened(api, ids[k])] for k in names}
    print(f"  bridge cut for 10 minutes: {seen}")
    ok = len(seen["near"]) == 1 and "Wireless link down" in seen["near"][0] and not seen["far"] and any("Unavailable by ICMP ping" in n for n in seen["plain"])
    errors = [] if ok else [f"bridge: expected one alert, from the near end: {seen}"]
    ports = {t["description"].removeprefix(P): t["priority"] for t in api("trigger.get", {"hostids": ids["near"], "output": ["description", "priority"]})}
    levels = {n: ports.get(f"Interface {n}: Link down") for n in ("eth0", "ath0", "br0")}
    cable = sorted(n for n in ports if n.startswith("Wired link") or "speed degraded" in n)
    print(f"  severity of Link down: {levels}; alerts of the cable: {cable}")
    if levels != {"eth0": "4", "ath0": "1", "br0": "1"} or len(cable) != 4 or not all("eth0" in n for n in cable):
        errors.append("overrides: wrong severity of Link down, or alerts of the cable on another interface")
    return errors


def fire_and_more(api, folder, filename, scenarios):
    errors = fire_all(api, folder, filename, scenarios)
    base, doc = (yaml.safe_load((d / filename).read_text(encoding="utf-8")) for d in (lt.cv.STANDARD / folder.name, folder))
    template = api.template_id(lt.trapper_copy(doc)[1])
    return errors + shower(api, scenarios) + bare(api, doc, base, template) + bridge(api, template)


lt.fire_all = fire_and_more
raise SystemExit(lt.main())
