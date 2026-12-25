#!/usr/bin/env python3
"""../../tools/live_test.py for this SNMP template, then a small model without PoE, fan or power supply table.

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


def closed_together(api, hostid):
    """One value closes an alert and the one that waits for it: both must close, once, and the second one not before the first."""
    errors, late = [], []
    events = {t["description"].removeprefix(sc.g.LABEL): [(int(e["clock"]), e["value"]) for e in api(
        "event.get", {"objectids": t["triggerid"], "source": 0, "object": 0, "output": ["clock", "value"], "sortfield": "eventid", "sortorder": "ASC"})]
        for t in api("trigger.get", {"hostids": hostid, "output": ["description"]})}
    for main, waiting in sc.TOGETHER:
        first, second = events[main], events[waiting]
        ends = [c for c, v in first if v == "0"]
        if not ends or [v for _, v in second] != ["1", "0"]:
            errors.append(f"{waiting}: events {second}, expected one problem then resolved; {main}: {first}")
            continue
        opened, closed = second[0][0], second[1][0]
        end = next((c for c in ends if c > opened), 0)
        late.append(closed - end)
        if not 0 <= closed - end <= sc.CLOSED_WITHIN:
            errors.append(f"{waiting}: closed {closed - end}s after {main}, expected 0 to {sc.CLOSED_WITHIN}")
    print(f"  {len(late)} of {len(sc.TOGETHER)} alerts closed with the one they wait for, after (s): {late}")
    return errors


def fire_then_bare(api, folder, filename, scenarios):
    errors = fire_all(api, folder, filename, scenarios)
    filled = max(api("host.get", {"output": ["hostid", "host"], "search": {"host": "live-"}, "startSearch": True}), key=lambda h: int(h["hostid"]))
    calm = [t for t in api("trigger.get", {"hostids": filled["hostid"], "output": ["description", "priority"]}) if sc.CALM in t["description"]]
    opened = {t["description"]: int(t["priority"]) for t in calm if api("event.get", {"objectids": t["triggerid"], "source": 0, "object": 0, "output": ["eventid"]})}
    print(f"  computer switched off in the evening: {len(calm)} alerts checked, opened: {opened}")
    errors += [f"must stay calm: {n}" for n, p in opened.items() if p > 1] + ([] if calm and opened else ["the computer port was not tested"])

    # Only the port that is really in half duplex: every other one loses its link and gets it back at some time
    half = {t["description"] for t in api("trigger.get", {"hostids": filled["hostid"], "output": ["description"]}) if "half-duplex" in t["description"]
            and api("event.get", {"objectids": t["triggerid"], "source": 0, "object": 0, "output": ["eventid"]})}
    print(f"  half duplex opened: {sorted(half)}")
    errors += [f"half duplex: opened {sorted(half)}"] if len(half) != 1 or f"gi{sc.HALF}(" not in "".join(half) else []

    errors += closed_together(api, filled["hostid"])

    base, doc = (yaml.safe_load((d / filename).read_text(encoding="utf-8")) for d in (lt.cv.STANDARD / folder.name, folder))
    added = lt.cv.added_triggers(base, doc)
    host = f"bare-{int(time.time())}"
    hostid = api.host(host, [api.template_id(lt.trapper_copy(doc)[1])], sc.BARE_MACROS)
    time.sleep(12)
    lt.push(api, host, [(0, k, v) for k, v in sc.bare_discovery().items()])
    lt.wait("discovery", lambda: api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]}))
    time.sleep(12)
    lt.push(api, host, sc.bare_timeline(int(time.time())))
    time.sleep(10)
    prototypes = {t["triggerid"]: t["description"] for t in api("triggerprototype.get", {"hostids": hostid, "output": ["description"]})}
    unknown = {"added": [], "standard": []}
    for t in api("trigger.get", {"hostids": hostid, "output": ["description", "error"], "filter": {"state": 1}, "selectTriggerDiscovery": ["parent_triggerid"]}):
        source = prototypes.get((t.get("triggerDiscovery") or {}).get("parent_triggerid"), t["description"])
        unknown["added" if source in added else "standard"].append(f"{t['description']}: {t['error']}")
    problems = {p["name"] for p in api("problem.get", {"hostids": hostid, "output": ["name"]})}
    print(f"  small model: unknown state: {len(unknown['added'])} added alert(s), {len(unknown['standard'])} of the standard version; open: {sorted(problems)}")
    for e in unknown["standard"]:
        print("    standard:", e)
    errors += [f"small model: unsupported {e}" for e in lt.unsupported(api, hostid)]
    errors += [f"small model: not open: {n}" for n in sc.BARE_OPEN if not any(p.startswith(n) for p in problems)]
    return errors + [f"small model: unknown state: {e}" for e in unknown["added"]]


lt.fire_all = fire_then_bare
raise SystemExit(lt.main())
