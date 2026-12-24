#!/usr/bin/env python3
"""Fire and recover every added alert on a disposable Zabbix server (see disposable-zabbix.sh).

    ../tools/disposable-zabbix.sh run python3 -B ../tools/live_test.py FOLDER [--agent PORT]

``FOLDER/tools/live_scenarios.py`` provides, for the template of that folder:

* ``MACROS``: {macro: value} set on the test host (only to shorten the nodata windows);
* ``DISCOVERY``: {rule key: value returned by the rule};
* ``timeline(now)``: list of (clock, item key, value) with every alert condition in turn;
* ``live(second)``: list of (item key, value) pushed in real time to test the nodata alerts, and
  ``LIVE_SECONDS``, the duration of that phase.

Each template is imported twice: as is (real item types), and as a copy whose collecting items are
trappers, so that ``history.push`` can feed them. Preprocessing, dependent items, discovery,
overrides, dependencies and expressions are those of the published file.
Then, for every trigger that the standard version does not have, or whose expression was corrected, the events must be exactly
"problem, resolved", at least once. The test also checks that no item is unsupported, and that a
host can move from the standard version to this one and back with the same item IDs (history kept).

The default password of the disposable server is used; the tool refuses any address other than
127.0.0.1. SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import sys
import time
import urllib.request
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compare_versions as cv  # noqa: E402
import extend  # noqa: E402

API = "http://127.0.0.1:8080/api_jsonrpc.php"
COLLECTED = ("ZABBIX_PASSIVE", "ZABBIX_ACTIVE")
YES = {"createMissing": True, "updateExisting": True}
RULES = {k: dict(YES) for k in ("templates", "items", "discoveryRules", "triggers", "graphs", "valueMaps", "templateDashboards")}
RULES["template_groups"] = dict(YES)


class Api:
    def __init__(self) -> None:
        self.token = ""
        self.token = self("user.login", {"username": "Admin", "password": "zabbix"})

    def __call__(self, method: str, params) -> object:
        headers = {"Content-Type": "application/json-rpc"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1}).encode()
        with urllib.request.urlopen(urllib.request.Request(API, body, headers), timeout=120) as r:
            answer = json.load(r)
        if "error" in answer:
            raise RuntimeError(f"{method}: {answer['error']}")
        return answer["result"]

    def template_id(self, name: str) -> str:
        return self("template.get", {"filter": {"host": [name]}, "output": ["templateid"]})[0]["templateid"]

    def load(self, text: str, name: str) -> str:
        self("configuration.import", {"format": "yaml", "rules": RULES, "source": text})
        return self.template_id(name)

    def host(self, name: str, templates: list[str], macros: dict | None = None, port: int = 10050) -> str:
        group = self("hostgroup.get", {"output": ["groupid"], "limit": 1})[0]
        return self("host.create", {
            "host": name, "groups": [group], "templates": [{"templateid": t} for t in templates],
            "macros": [{"macro": k, "value": v} for k, v in (macros or {}).items()],
            "interfaces": [{"type": 1, "main": 1, "useip": 1, "ip": "127.0.0.1", "dns": "", "port": str(port)}]})["hostids"][0]


def wait(what: str, check, timeout: int = 120):
    end = time.time() + timeout
    while time.time() < end:
        result = check()
        if result:
            return result
        time.sleep(2)
    raise TimeoutError(f"{what}: not reached within {timeout}s")


def trapper_copy(doc: dict) -> tuple[dict, str]:
    """Same template with collecting items turned into trappers, under its own name and UUIDs."""
    old = doc["zabbix_export"]["templates"][0]["template"]
    new = f"{old} test copy"
    out = extend._rename(copy.deepcopy(doc), old, new)
    tpl = out["zabbix_export"]["templates"][0]
    tpl["name"] = new
    nodes = tpl["items"] + tpl.get("discovery_rules", [])
    nodes += [p for r in tpl.get("discovery_rules", []) for p in r.get("item_prototypes", [])]
    for n in nodes:
        if n.get("type", "ZABBIX_PASSIVE") in COLLECTED:
            n["type"], n["delay"] = "TRAP", "0"
    return out, new


def push(api: Api, host: str, values: list[tuple]) -> None:
    for i in range(0, len(values), 1000):
        part = [{"host": host, "key": k, "value": str(v), "clock": int(c), "ns": 0} for c, k, v in values[i:i + 1000]]
        result = api("history.push", part)
        bad = [(p["key"], d["error"]) for p, d in zip(part, result["data"]) if d.get("error")]
        if bad:
            raise RuntimeError(f"history.push: {bad[:3]}")


def unsupported(api: Api, hostid: str) -> list[str]:
    items = api("item.get", {"hostids": hostid, "output": ["key_", "error", "state"], "filter": {"state": 1}})
    rules = api("discoveryrule.get", {"hostids": hostid, "output": ["key_", "error", "state"], "filter": {"state": 1}})
    return [f"{i['key_']}: {i['error']}" for i in items + rules]


def changed_expressions(old: dict, new: dict) -> set[str]:
    """Triggers of the standard version whose expression was corrected in the extended one."""
    return {k.split(":", 1)[1] for k in old if k.startswith("trigger:") and k in new and old[k]["expression"] != new[k]["expression"]}


def fire_all(api: Api, folder: Path, filename: str, sc) -> list[str]:
    base = yaml.safe_load((cv.STANDARD / folder.name / filename).read_text(encoding="utf-8"))
    doc = yaml.safe_load((folder / filename).read_text(encoding="utf-8"))
    api.load((folder / filename).read_text(encoding="utf-8"), doc["zabbix_export"]["templates"][0]["template"])
    test_doc, name = trapper_copy(doc)
    host = f"live-{int(time.time())}"
    hostid = api.host(host, [api.load(extend.render(test_doc), name)], sc.MACROS)
    time.sleep(12)  # configuration cache of the disposable server: 5s
    push(api, host, [(time.time(), k, v) for k, v in sc.DISCOVERY.items()])
    lld = [p["key"] for r in doc["zabbix_export"]["templates"][0]["discovery_rules"] for p in r["item_prototypes"]]
    wait("discovery", lambda: len(api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]})) >= len(lld))
    time.sleep(12)
    values = sorted(sc.timeline(int(time.time())), key=lambda v: v[0])
    started = time.time()
    push(api, host, values)
    print(f"  {len(values)} values pushed in {time.time() - started:.0f}s")
    for second in range(0, sc.LIVE_SECONDS, 5):
        push(api, host, [(time.time(), k, v) for k, v in sc.live(second)])
        time.sleep(5)
    time.sleep(10)

    triggers = api("trigger.get", {"hostids": hostid, "output": ["description", "priority", "state", "error"],
                                   "selectTriggerDiscovery": ["parent_triggerid"], "selectItems": ["key_"]})
    prototypes = {t["triggerid"]: t["description"] for t in api(
        "triggerprototype.get", {"hostids": hostid, "output": ["description"]})}
    old, new = cv.flatten(base), cv.flatten(doc)
    wanted = set(cv.added_triggers(base, doc)) | changed_expressions(old, new)
    seen: dict[str, int] = {}
    errors = [f"unsupported {e}" for e in unsupported(api, hostid)]
    for t in triggers:
        parent = (t.get("triggerDiscovery") or {}).get("parent_triggerid")
        source = prototypes.get(parent, t["description"])
        if t["state"] == "1":
            errors.append(f"trigger in unknown state: {t['description']}: {t['error']}")
        if source not in wanted:
            continue
        events = api("event.get", {"objectids": t["triggerid"], "source": 0, "object": 0, "output": ["eventid", "clock", "value"],
                                   "sortfield": "eventid", "sortorder": "ASC"})
        states = [e["value"] for e in events]
        seen[source] = max(seen.get(source, 0), len(states) // 2)
        if states and states != ["1", "0"] * (len(states) // 2):
            errors.append(f"{t['description']}: events {states}, expected problem then resolved")
        expected = getattr(sc, "MAX_PROBLEMS", {}).get(source, 1)
        if len(states) // 2 > expected:
            errors.append(f"{t['description']}: {len(states) // 2} problems, expected {expected}: {[(e['clock'], e['value']) for e in events]}")
    errors += [f"never fired: {n}" for n in wanted if not seen.get(n)]
    fired = sum(1 for n in wanted if seen.get(n))
    print(f"  {fired} of {len(wanted)} added or corrected alerts fired and recovered; {len(triggers)} triggers on the host")
    return errors


def switch(api: Api, folder: Path, filename: str) -> list[str]:
    """Standard -> extended -> standard on one host: item IDs, hence history, must not change."""
    paths = [cv.STANDARD / folder.name / filename, folder / filename]
    ids = []
    for p in paths:
        text = p.read_text(encoding="utf-8")
        ids.append(api.load(text, yaml.safe_load(text)["zabbix_export"]["templates"][0]["template"]))
    corrected = changed_expressions(*(cv.flatten(yaml.safe_load(p.read_text(encoding="utf-8"))) for p in paths))
    hostid = api.host(f"switch-{int(time.time())}", [ids[0]])
    first, errors = None, []

    def snapshot() -> dict:
        items = api("item.get", {"hostids": hostid, "output": ["key_", "templateid"]})
        rules = api("discoveryrule.get", {"hostids": hostid, "output": ["key_", "templateid"]})
        return {i["key_"]: i["itemid"] for i in items + rules if i["templateid"] != "0"}

    first = snapshot()
    names = [t["description"] for t in api("trigger.get", {"hostids": hostid, "output": ["description"]})]
    for step, (old, new) in (("standard to extended", ids), ("extended to standard", ids[::-1])):
        api("host.update", {"hostid": hostid, "templates": [{"templateid": new}]})  # unlink without clearing
        now = snapshot()
        lost = [k for k in first if now.get(k) != first[k]]
        if lost:
            errors.append(f"{step}: item ID changed for {lost[:3]}")
        after = [t["description"] for t in api("trigger.get", {"hostids": hostid, "output": ["description"]})]
        # A corrected expression makes a different trigger: the old one stays on the host (see README).
        double = sorted({n for n in names if after.count(n) > 1} - corrected)
        if double:
            errors.append(f"{step}: trigger present twice: {double[:3]}")
        orphans = api("item.get", {"hostids": hostid, "output": ["key_"], "filter": {"templateid": "0", "flags": 0}})
        print(f"  {step}: {len(first)} item and rule IDs kept, {len(orphans)} item(s) no longer linked to a template")
    return errors


def real_agent(api: Api, folder: Path, filename: str, port: int) -> list[str]:
    """Collect from a real agent for two minutes; nothing may be unsupported."""
    text = (folder / filename).read_text(encoding="utf-8")
    name = yaml.safe_load(text)["zabbix_export"]["templates"][0]["template"]
    host = "live-agent-active" if filename.endswith("_active.yaml") else "live-agent"
    hostid = api.host(host, [api.load(text, name)], port=port)
    time.sleep(15)
    rules = [r["itemid"] for r in api("discoveryrule.get", {"hostids": hostid, "output": ["itemid"]})]
    if not host.endswith("active"):
        api("task.create", [{"type": 6, "request": {"itemid": i}} for i in rules])
    time.sleep(130)
    items = api("item.get", {"hostids": hostid, "output": ["key_", "lastclock", "lastvalue", "history"]})
    silent = [i["key_"] for i in items if i["lastclock"] == "0" and i["history"] != "0"]
    problems = api("problem.get", {"hostids": hostid, "output": ["name"]})
    print(f"  {host}: {len(items)} items, {len(silent)} without a value: {silent}")
    print(f"  {host}: open problems: {[p['name'] for p in problems]}")
    return [f"unsupported {e}" for e in unsupported(api, hostid)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--agent", type=int, help="port of a real test agent on 127.0.0.1")
    ap.add_argument("--only", choices=("fire", "switch", "agent"))
    ap.add_argument("--file", help="only this template file")
    args = ap.parse_args()
    folder = args.folder.resolve()
    spec = importlib.util.spec_from_file_location("live_scenarios", folder / "tools" / "live_scenarios.py")
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    api = Api()
    failed = 0
    for path in sorted(folder.glob(args.file or "template_*.yaml")):
        print(f"== {path.name}")
        errors = []
        if args.only in (None, "fire"):
            errors += fire_all(api, folder, path.name, sc)
        if args.only in (None, "switch"):
            errors += switch(api, folder, path.name)
        if args.agent and args.only in (None, "agent"):
            errors += real_agent(api, folder, path.name, args.agent)
        for e in errors:
            print("  -", e)
        failed += bool(errors)
    print("FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
