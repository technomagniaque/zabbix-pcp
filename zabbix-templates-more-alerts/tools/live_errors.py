#!/usr/bin/env python3
"""Send unreadable values to a template on a disposable Zabbix server (see disposable-zabbix.sh).

    ../tools/disposable-zabbix.sh run python3 -B ../tools/live_errors.py FOLDER

Three checks for each template of the folder:

* Zabbix kept the ``error_handler`` of every preprocessing step (it drops it silently on some step types);
* no item becomes unsupported with the values of ``live_scenarios.UNREADABLE``: list of (item key, value) that the
  collector may really return, such as a device that stopped answering;
* the alerts named in ``live_scenarios.when_a_value_is_missing()`` open although another item of their expression has
  nothing to store: an unsupported item would make the whole expression unknown. That optional function returns
  ({macro: value}, steps, {trigger name}), where steps are (seconds to wait, item key, value).

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_test as lt  # noqa: E402

lt.COLLECTED = (*lt.COLLECTED, "INTERNAL")  # the test copy must not poll anything by itself
# Each run imports new objects: when the type of an existing step changes, Zabbix keeps its old error handler in the database,
# so an earlier import could hide a dropped one.
STAMP, _uid = str(int(time.time())), lt.extend.uid
lt.extend.uid = lambda seed: _uid(f"{STAMP}/{seed}")
HANDLERS = {"ORIGINAL_ERROR": "0", "DISCARD_VALUE": "1", "CUSTOM_VALUE": "2", "CUSTOM_ERROR": "3"}


def dropped_handlers(api: lt.Api, tpl: dict, templateid: str) -> list[str]:
    stored = {}
    for method in ("item.get", "itemprototype.get", "discoveryrule.get"):
        for i in api(method, {"templateids": templateid, "output": ["key_"], "selectPreprocessing": ["type", "error_handler"]}):
            stored[i["key_"]] = [s["error_handler"] for s in i["preprocessing"]]
    nodes = tpl["items"] + tpl.get("discovery_rules", []) + [p for r in tpl.get("discovery_rules", []) for p in r["item_prototypes"]]
    errors = []
    for node in nodes:
        for n, step in enumerate(node.get("preprocessing", [])):
            if "error_handler" in step and stored[node["key"]][n] != HANDLERS[step["error_handler"]]:
                errors.append(f"{node['key']}: step {n + 1} ({step['type']}): {step['error_handler']} dropped by Zabbix")
    return errors


def check(api: lt.Api, path: Path, sc) -> list[str]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    name = doc["zabbix_export"]["templates"][0]["template"]
    doc = lt.extend._rename(doc, name, f"{name} {STAMP}")
    tpl = doc["zabbix_export"]["templates"][0]
    tpl["name"] = tpl["template"]
    errors = dropped_handlers(api, tpl, api.load(lt.extend.render(doc), tpl["template"]))
    values = getattr(sc, "UNREADABLE", [])
    if not values:
        return errors
    macros, steps, wanted = sc.when_a_value_is_missing() if hasattr(sc, "when_a_value_is_missing") else ({}, [], set())
    copy, name = lt.trapper_copy(doc)
    host = f"errors-{int(time.time())}"
    hostid = api.host(host, [api.load(lt.extend.render(copy), name)], macros)
    time.sleep(12)  # configuration cache of the disposable server: 5s
    lt.push(api, host, [(time.time(), k, v) for k, v in sc.DISCOVERY.items()])
    if sc.DISCOVERY:
        lt.wait("discovery", lambda: api("item.get", {"hostids": hostid, "filter": {"flags": 4}, "output": ["key_"]}))
    time.sleep(15)
    opened = set()
    for delay, key, value in steps:
        lt.push(api, host, [(time.time(), key, value)])
        time.sleep(delay)
        opened |= {p["name"] for p in api("problem.get", {"hostids": hostid, "output": ["name"]})}
    errors += [f"alert not opened: {n}" for n in sorted(wanted - opened)]
    for key, value in values:
        lt.push(api, host, [(time.time(), key, value)])
        time.sleep(4)
        errors += [f"unsupported after an unreadable value: {e}" for e in lt.unsupported(api, hostid)]
    return sorted(set(errors))


def main() -> int:
    folder = Path(sys.argv[1]).resolve()
    spec = importlib.util.spec_from_file_location("live_scenarios", folder / "tools" / "live_scenarios.py")
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    api, failed = lt.Api(), 0
    for path in sorted(folder.glob("template_*.yaml")):
        errors = check(api, path, sc)
        print(f"== {path.name}: {len(errors)} error(s)")
        for e in errors:
            print("  -", e)
        failed += bool(errors)
    print("FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
