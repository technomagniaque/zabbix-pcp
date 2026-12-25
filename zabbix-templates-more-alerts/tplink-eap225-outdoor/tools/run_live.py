#!/usr/bin/env python3
"""../../tools/live_test.py for this SNMP template, then an access point with another firmware, without the optional values.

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


def fire_then_bare(api, folder, filename, scenarios):
    errors = fire_all(api, folder, filename, scenarios)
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
    print(f"  bare access point: unknown state: {len(unknown['added'])} added alert(s), {len(unknown['standard'])} of the standard version; open: {sorted(problems)}")
    for e in unknown["standard"]:
        print("    standard:", e)
    errors += [f"bare access point: unsupported {e}" for e in lt.unsupported(api, hostid)]
    errors += [f"bare access point: not open: {n}" for n in sc.BARE_OPEN if not any(p.startswith(n) for p in problems)]
    events = api("event.get", {"hostids": hostid, "source": 0, "object": 0, "value": 1, "output": ["name"]})
    errors += [f"bare access point: opened {e['name']}" for e in events if any(c in e["name"] for c in sc.BARE_CLOSED)]
    return errors + [f"bare access point: unknown state: {e}" for e in unknown["added"]]


lt.fire_all = fire_then_bare
raise SystemExit(lt.main())
