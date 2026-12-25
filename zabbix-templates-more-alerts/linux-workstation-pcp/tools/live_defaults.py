#!/usr/bin/env python3
"""Evaluate every alert with the DEFAULT macros on a disposable Zabbix server.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/live_defaults.py

run_live.py shortens some windows, so it cannot see a default value that Zabbix refuses to evaluate. Here the host has no macro of its own.
No trigger may be in the unknown state, no item unsupported and no problem open: on a new host without any value, once the instances are
discovered but have no value yet, and with normal values. SPDX-License-Identifier: MIT
"""
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
sys.path.insert(0, str(ROOT / "tools"))
import live_scenarios as sc  # noqa: E402
import live_test as lt  # noqa: E402

TIMER = 75  # the server evaluates the triggers with a time function every 30 seconds


def check(api: lt.Api, hostid: str, step: str) -> list[str]:
    triggers = api("trigger.get", {"hostids": hostid, "output": ["description", "state", "value", "error"]})
    bad = [f"{step}: unknown state: {t['description']}: {t['error']}" for t in triggers if t["state"] == "1"]
    bad += [f"{step}: open problem: {t['description']}" for t in triggers if t["value"] == "1"]
    bad += [f"{step}: unsupported {e}" for e in lt.unsupported(api, hostid)]
    print(f"  {step}: {len(triggers)} triggers, {len(bad)} error(s)")
    return bad


def main() -> int:
    api, errors = lt.Api(), []
    for path in sorted(ROOT.glob("template_*.yaml")):
        print(f"== {path.name}")
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        prototypes = sum(len(r["item_prototypes"]) for r in doc["zabbix_export"]["templates"][0]["discovery_rules"])
        copy, name = lt.trapper_copy(doc)
        host = f"defaults-{time.time_ns()}"
        hostid = api.host(host, [api.load(lt.extend.render(copy), name)])
        time.sleep(TIMER)
        errors += check(api, hostid, "new host, no value")
        lt.push(api, host, [(time.time(), k, v) for k, v in sc.DISCOVERY.items()])
        lt.wait("discovery", lambda: len(api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]})) >= prototypes)
        time.sleep(TIMER)
        errors += check(api, hostid, "discovered, no value")
        for second in range(TIMER + 60):
            lt.push(api, host, [(time.time(), sc.FAST, sc.fast())] + ([(time.time(), sc.SLOW, sc.slow())] if second % 30 == 0 else []))
            time.sleep(1)
        errors += check(api, hostid, "normal values")
    for e in errors:
        print("  -", e)
    print("FAIL" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
