#!/usr/bin/env python3
"""../../tools/live_test.py with the detailed part of the scenarios sent one document per second.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

Hundreds of documents sent at once would reach the items of a trigger at different speeds, and a trigger that reads two of
them would flap, which does not happen when the exporter is read once per second. The test copy also keeps its history longer:
Zabbix refuses values older than the storage period, and one alert compares the runtime with that of two months ago.

SPDX-License-Identifier: MIT
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import live_test  # noqa: E402

send, trapper_copy = live_test.push, live_test.trapper_copy


def push(api, host, values):
    first = next((i for i, v in enumerate(values) if i and v[0] - values[i - 1][0] < 3600), len(values))
    if len(values) < 1000:
        return send(api, host, values)
    for i in range(0, first, 100):
        send(api, host, values[i:i + 100])
        time.sleep(1)
    time.sleep(20)
    for v in values[first:]:
        send(api, host, [v])
        time.sleep(1)


def keep_longer(doc):
    out, name = trapper_copy(doc)
    for rule in out["zabbix_export"]["templates"][0]["discovery_rules"]:
        for i in rule["item_prototypes"]:
            if i.get("history") != "0":
                i["history"] = "90d"
    return out, name


live_test.push, live_test.trapper_copy = push, keep_longer
raise SystemExit(live_test.main())
