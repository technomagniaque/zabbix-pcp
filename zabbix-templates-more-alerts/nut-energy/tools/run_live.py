#!/usr/bin/env python3
"""../../tools/live_test.py for this template, which has no discovery rule.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

* the timeline is pushed one document at a time, so that the items of a trigger move together and the hourly trends are written in order;
* the test copy keeps its history longer, since Zabbix refuses values older than the storage period and last month is simulated;
* the windows without data are shortened just before the live phase.

SPDX-License-Identifier: MIT
"""
import sys
import time
import types
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_scenarios  # noqa: E402
import live_test  # noqa: E402

send, trapper_copy = live_test.push, live_test.trapper_copy
state = {"live": False}


def safe_load(text):
    doc = yaml.safe_load(text)
    doc["zabbix_export"]["templates"][0].setdefault("discovery_rules", [])
    return doc


def keep_longer(doc):
    out, name = trapper_copy(doc)
    for i in out["zabbix_export"]["templates"][0]["items"]:
        if i.get("history") != "0":
            i["history"] = "90d"
    return out, name


def push(api, host, values):
    if len(values) > 10:
        before = 0
        for v in values:
            send(api, host, [v])
            time.sleep(0.3 if v[0] - before >= 3 * 3600 else 1.1)
            before = v[0]
        return
    send(api, host, values)
    if values and not state["live"]:
        state["live"] = True
        hostid = api("host.get", {"filter": {"host": [host]}, "output": ["hostid"]})[0]["hostid"]
        for macro in api("usermacro.get", {"hostids": hostid, "output": ["hostmacroid", "macro"]}):
            if macro["macro"] in live_scenarios.LIVE_MACROS:
                api("usermacro.update", {"hostmacroid": macro["hostmacroid"], "value": live_scenarios.LIVE_MACROS[macro["macro"]]})


live_test.yaml = types.SimpleNamespace(safe_load=safe_load)
live_test.trapper_copy, live_test.push = keep_longer, push
raise SystemExit(live_test.main())
