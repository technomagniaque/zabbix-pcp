#!/usr/bin/env python3
"""Evaluate every alert with the DEFAULT macros on a disposable Zabbix server.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/live_defaults.py

run_live.py changes some macros, so it cannot see a default value that Zabbix refuses to evaluate. Here the host has no macro of its own.
On a host without any data, on a new host and on a host with two days of trends: no trigger in unknown state, no unsupported item. With trends, the
alerts that read them must fire. SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT.parent / "tools"), str(ROOT / "tools")]
import live_scenarios as s  # noqa: E402
import live_test as lt  # noqa: E402

FIRE = ("Fewer containers run than usual", "Memory of db grows without stopping")


def main() -> int:
    api, errors, _uid = lt.Api(), [], lt.extend.uid
    for path in sorted(ROOT.glob("template_*.yaml")):
        stamp = time.time_ns()
        lt.extend.uid = lambda seed, stamp=stamp: _uid(f"{stamp}/{seed}")
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        old = doc["zabbix_export"]["templates"][0]["template"]
        copy, name = lt.trapper_copy(lt.extend._rename(doc, old, f"{old} defaults {stamp}"))
        template = api.load(lt.extend.render(copy), name)
        for step, hours in (("no data", None), ("new host", 0), ("host with trends", 50)):
            host = f"defaults-{time.time_ns()}"
            hostid = api.host(host, [template])
            time.sleep(12)
            now = int(time.time())

            def push(clock: float, names: list[str], anon: float = 0.5 * s.GB) -> None:
                lt.push(api, host, [(clock, s.FAST, s.fast(names)), (clock, s.SLOW, s.slow(names, leak=anon))])

            few = s.NAMES if not hours else s.NAMES[:4]
            if hours is not None:
                # Older than the other values: it counts one more container, which would hide that fewer run now.
                lt.push(api, host, [(now - (hours + 10) * 3600, k, v) for k, v in s.DISCOVERY.items()])
                lt.wait("discovery", lambda: len(api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]})) >= 33)
                time.sleep(12)
                for h in range(hours * 2, 0, -1):
                    push(now - 1200 - h * 1800, s.NAMES, s.GB + (hours - h / 2) * s.GB / 20)
                    time.sleep(1)
                for minute in range(15, 0, -1):
                    push(now - minute * 60, few, s.GB + hours * s.GB / 20)
                    time.sleep(1)
                for _ in range(60):
                    push(time.time(), few, s.GB + hours * s.GB / 20)
                    time.sleep(1)
            else:
                time.sleep(60)
            triggers = api("trigger.get", {"hostids": hostid, "output": ["description", "state", "error"], "selectItems": ["status"]})
            # The items of a removed container are disabled: its triggers are no longer evaluated and keep their last state.
            triggers = [t for t in triggers if all(i["status"] == "0" for i in t["items"])]
            bad = [f"{step}: unknown state: {t['description']}: {t['error']}" for t in triggers if t["state"] == "1"]
            bad += [f"{step}: unsupported {u}" for u in lt.unsupported(api, hostid)]
            problems = sorted(p["name"] for p in api("problem.get", {"hostids": hostid, "output": ["name"]}))
            if hours:
                bad += [f"never fired with the default macros: {n}" for n in FIRE if not any(n in p for p in problems)]
            print(f"  {path.stem}, {step}: {len(triggers)} triggers, {len(bad)} error(s); open problems: {problems}")
            errors += bad
    for e in errors:
        print("  -", e)
    print("FAIL" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
