#!/usr/bin/env python3
"""Evaluate every alert with the DEFAULT macros on a disposable Zabbix server.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/live_defaults.py [TEMPLATE.yaml]

run_live.py shortens some windows, so it cannot see a default value that Zabbix refuses to evaluate. Here the host has no macro of its own:
26 hours of normal values build the trends, then one drive has worn out and lost spare blocks. No trigger may be in the unknown state, before
the first trend exists as well as after, and the two alerts that read the trends must fire. SPDX-License-Identifier: MIT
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

FIRE = ("Spare blocks are being used up", "The drive wears out too fast")
NORMAL = sc.values(sc.FAST, sc.SLOW, sc.HEALTH)
WORN = sc.values(sc.FAST, sc.SLOW | {sc.nvme("percentage_used"): 13, sc.nvme("available_spare"): 96}, sc.HEALTH)


def unknown(api: lt.Api, hostid: str, step: str) -> list[str]:
    triggers = api("trigger.get", {"hostids": hostid, "output": ["description", "state", "error"]})
    bad = [f"{step}: unknown state: {t['description']}: {t['error']}" for t in triggers if t["state"] == "1"]
    print(f"  {step}: {len(triggers)} triggers, {len(bad)} in the unknown state")
    return bad


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "template_linux_pcp_pcp2zabbix.yaml"
    api, errors = lt.Api(), []
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    old = doc["zabbix_export"]["templates"][0]["template"]
    copy, name = lt.trapper_copy(lt.extend._rename(doc, old, f"{old} defaults {time.time_ns()}"))
    template = api.load(lt.extend.render(copy), name)
    for step, hours in (("new host", 0), ("host with trends", 26)):
        host = f"defaults-{time.time_ns()}"
        hostid = api.host(host, [template])
        time.sleep(12)
        lt.push(api, host, [(time.time(), k, v) for k, v in sc.DISCOVERY.items()])
        lt.wait("discovery", lambda: len(api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]})) >= 22)
        time.sleep(12)
        now = int(time.time())
        for clock in [now - h * 3600 for h in range(hours, 0, -1)] + [now - m * 60 for m in range(45, 0, -5)]:
            lt.push(api, host, [(clock, k, v) for k, v in NORMAL])
            time.sleep(1)
        for _ in range(12):
            lt.push(api, host, [(time.time(), k, v) for k, v in (WORN if hours else NORMAL)])
            time.sleep(5)
        errors += unknown(api, hostid, step)
        problems = [p["name"] for p in api("problem.get", {"hostids": hostid, "output": ["name"]})]
        print(f"  {step}: open problems: {problems}")
        if hours:
            errors += [f"never fired with the default macros: {n}" for n in FIRE if not any(n in p for p in problems)]
    for e in errors:
        print("  -", e)
    print("FAIL" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
