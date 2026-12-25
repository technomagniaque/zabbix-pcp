#!/usr/bin/env python3
"""Check that ordinary life raises nothing, with the DEFAULT macros and the real pace of the agent, on a disposable Zabbix server.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/live_quiet.py [TEMPLATE.yaml]

No problem may ever open and no item may become unsupported: on a new host without any value, with cards that have no value yet, with normal
values, with busy cards (one of them without the optional sensors), while the computer is switched off, at its next start, with a card that is
cut to save energy, and when the card comes back. Unknown states are the subject of ../../tools/live_defaults.py. About 30 minutes per template.
SPDX-License-Identifier: MIT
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
    triggers = api("trigger.get", {"hostids": hostid, "output": ["triggerid"]})
    events = api("event.get", {"hostids": hostid, "source": 0, "object": 0, "value": 1, "output": ["name"]})
    bad = [f"{step}: problem since the beginning: {n}" for n in sorted({e["name"] for e in events})]
    bad += [f"{step}: unsupported {e}" for e in lt.unsupported(api, hostid)]
    print(f"  {step}: {len(triggers)} triggers, {len(bad)} error(s)")
    return bad


def main() -> int:
    api, errors = lt.Api(), []
    for path in sorted(ROOT.glob(sys.argv[1] if len(sys.argv) > 1 else "template_*.yaml")):
        print(f"== {path.name}")
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        prototypes = sum(len(r["item_prototypes"]) for r in doc["zabbix_export"]["templates"][0]["discovery_rules"])
        copy, name = lt.trapper_copy(doc)
        host = f"defaults-{time.time_ns()}"
        hostid = api.host(host, [api.load(lt.extend.render(copy), name)])

        def feed(seconds: int, fast, slow) -> None:
            """One fast value a second and one slow value every 30 seconds, as the agent does."""
            begin, sent = time.time(), set()
            while time.time() < begin + seconds:
                now = int(time.time())
                if now not in sent:
                    sent.add(now)
                    lt.push(api, host, [(now, sc.FAST, fast())] + ([(now, sc.SLOW, slow())] if len(sent) % 30 == 1 else []))
                time.sleep(max(0.05, now + 1 - time.time()))

        time.sleep(TIMER)
        errors += check(api, hostid, "new host, no value")
        lt.push(api, host, [(time.time(), k, v) for k, v in sc.DISCOVERY.items()])
        lt.wait("discovery", lambda: len(api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]})) >= prototypes)
        time.sleep(TIMER)
        errors += check(api, hostid, "discovered, no value")
        feed(120, sc.fast, sc.slow)
        errors += check(api, hostid, "normal values")
        busy = {n: {"utilization.gpu": 99, "temperature.gpu": 75} for n in sc.CARDS} | {"laptop": {"utilization.gpu": 99, "temperature.gpu": 75, "clocks.graphics": 1500}}
        feed(660, lambda: sc.fast(busy), sc.slow)
        errors += check(api, hostid, "busy cards for 11 minutes")
        time.sleep(400)
        errors += check(api, hostid, "switched off")
        feed(10, lambda: sc.fast(ok=0), lambda: sc.slow(ok=0))
        feed(20, lambda: dict(sc.cut())[sc.FAST], lambda: dict(sc.cut())[sc.SLOW])
        feed(90, sc.fast, sc.slow)
        errors += check(api, hostid, "started again")
        begin = time.time()
        feed(400, lambda: dict(sc.cut())[sc.FAST], lambda: dict(sc.cut(int(time.time() - begin) // 30))[sc.SLOW])
        errors += check(api, hostid, "card cut to save energy")
        feed(90, sc.fast, lambda: sc.slow(restarts=14))
        errors += check(api, hostid, "card back")
    for e in sorted(set(errors)):
        print("  -", e)
    print("FAIL" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
