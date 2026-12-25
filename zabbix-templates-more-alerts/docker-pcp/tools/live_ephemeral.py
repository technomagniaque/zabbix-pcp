#!/usr/bin/env python3
"""Short-lived containers on a disposable Zabbix server, with the default value of every macro.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/live_ephemeral.py

For the standard and the extended version: 240 containers start and are removed. None of them may raise an alert, their items must be disabled,
no alert may be in unknown state. Prints the configuration cache that each version still uses afterwards. SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import itertools
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT.parent / "tools"), str(ROOT / "tools")]
import live_scenarios as s  # noqa: E402
import live_test as lt  # noqa: E402

ROUNDS, EACH = 6, 40
# New UUIDs for each import: a copy of the standard template would otherwise replace the extended one, whose UUIDs are derived in the same way.
_uid, _stamp = lt.extend.uid, itertools.count(int(time.time()))
CACHE = "zabbix[rcache,buffer,used]"


def cache(api) -> int:
    """Bytes used, once the server has read its configuration again (every 5s here)."""
    time.sleep(20)
    return int(api("item.get", {"filter": {"key_": CACHE}, "output": ["lastvalue"]})[0]["lastvalue"])


def play(api, folder: Path, filename: str) -> list[str]:
    stamp = next(_stamp)
    lt.extend.uid = lambda seed: _uid(f"{stamp}/{seed}")
    doc, name = lt.trapper_copy(yaml.safe_load((folder / filename).read_text(encoding="utf-8")))
    before = cache(api)
    host = f"ephemeral-{int(time.time())}"
    hostid = api.host(host, [api.load(lt.extend.render(doc), name)])
    time.sleep(12)

    def feed(names: list[str], seconds: int) -> None:
        for _ in range(seconds):
            lt.push(api, host, [(time.time(), s.FAST, s.fast(names)), (time.time(), s.SLOW, s.slow(names))])
            time.sleep(1)

    feed(s.NAMES, 20)
    alive = cache(api)
    for n in range(ROUNDS):
        feed([*s.NAMES, *(f"eph{n * EACH + i}" for i in range(EACH))], 25)
        feed(s.NAMES, 5)
    feed(s.NAMES, 60)
    items = api("item.get", {"hostids": hostid, "output": ["key_", "status"], "search": {"key_": "e" * 52}})
    triggers = api("trigger.get", {"hostids": hostid, "output": ["description", "state", "error", "status"]})
    problems = api("problem.get", {"hostids": hostid, "output": ["name"]})
    errors = [f"removed containers: {sum(i['status'] == '0' for i in items)} items still enabled"] if any(i["status"] == "0" for i in items) else []
    if len(items) != 33 * ROUNDS * EACH:
        errors.append(f"{len(items)} items of short-lived containers, expected {33 * ROUNDS * EACH}")
    unknown = sorted({t["description"].split(": ", 1)[1] + ": " + t["error"] for t in triggers if t["state"] == "1"})
    errors += [f"unknown state: {u}" for u in unknown] + [f"open problem: {p['name']}" for p in problems]
    events = api("event.get", {"hostids": hostid, "source": 0, "object": 0, "value": 1, "output": ["name"]})
    errors += [f"alert raised: {n}" for n in sorted({e["name"] for e in events})]
    errors += lt.unsupported(api, hostid)
    dead = cache(api)
    # The items of removed containers are deleted at once with a lifetime of 0: shows what they still used while disabled.
    api("usermacro.create", {"hostid": hostid, "macro": "{$DOCKER.LLD.LIFETIME}", "value": "0"})
    time.sleep(12)
    feed([*s.NAMES, "eph9999"], 5)
    feed(s.NAMES, 20)
    left = len(api("item.get", {"hostids": hostid, "output": ["itemid"], "search": {"key_": "e" * 52}}))
    gone = cache(api)
    print(f"  {folder.parent.name}: configuration cache in KiB: {len(s.NAMES)} containers +{(alive - before) // 1024}, then {ROUNDS * EACH} removed ones "
          f"({len(items)} disabled items, {len(triggers)} triggers in all) +{(dead - alive) // 1024}, once deleted ({left} items left) {(gone - dead) // 1024}")
    return errors


def main() -> int:
    api, failed = lt.Api(), 0
    group = api("hostgroup.get", {"output": ["groupid"], "limit": 1})[0]
    if not api("item.get", {"filter": {"key_": CACHE}, "output": ["itemid"]}):
        hostid = api("host.create", {"host": "cache", "groups": [group]})["hostids"][0]
        api("item.create", {"hostid": hostid, "name": "cache", "key_": CACHE, "type": 5, "value_type": 3, "delay": "5s"})
        time.sleep(15)
    for folder in (lt.cv.STANDARD / ROOT.name, ROOT):
        errors = play(api, folder, "template_docker_pcp_agent2.yaml")
        for e in errors:
            print("  -", e)
        failed += bool(errors) and folder == ROOT
    print("FAIL" if failed else "OK")
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
