#!/usr/bin/env python3
"""../../tools/live_test.py for this template.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

Three days with one value an hour (for the trends), five hours with one value a minute, then a live phase. The timeline is pushed one clock at a
time, because the items of a trigger would otherwise not move at the same pace. The nodata() windows are shortened before the live phase only.
An alert whose recovery alone was corrected is tested like the others.

SPDX-License-Identifier: MIT
"""
import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_scenarios  # noqa: E402
import live_test  # noqa: E402

send = live_test.push
state = {"timeline": False, "live": False}


def changed(old: dict, new: dict) -> set[str]:
    fields = ("expression", "recovery_expression")
    return {k.split(":", 1)[1] for k in old if k.startswith("trigger:") and k in new and any(old[k].get(f) != new[k].get(f) for f in fields)}


def push(api, host, values):
    clocks = [list(part) for _, part in itertools.groupby(values, key=lambda v: v[0])]
    if len(clocks) >= 100:
        for i in range(0, live_scenarios.HISTORY, 6):
            send(api, host, [v for part in clocks[i:min(i + 6, live_scenarios.HISTORY)] for v in part])
            time.sleep(1)
        time.sleep(65)  # nodata() follows the real clock: the discovery document must be older than its windows of one minute
        for part in clocks[live_scenarios.HISTORY:]:
            send(api, host, part)
            time.sleep(1)
        state.update(timeline=True, live=False)  # each template has its own host, whose nodata() windows are still long
        return
    if state["timeline"] and not state["live"]:
        state["live"] = True
        hostid = api("host.get", {"filter": {"host": [host]}, "output": ["hostid"]})[0]["hostid"]
        send(api, host, values)
        time.sleep(5)
        send(api, host, [(time.time(), k, v) for _, k, v in values])
        for macro in api("usermacro.get", {"hostids": hostid, "output": ["hostmacroid", "macro"]}):
            if macro["macro"] in live_scenarios.LIVE_MACROS:
                api("usermacro.update", {"hostmacroid": macro["hostmacroid"], "value": live_scenarios.LIVE_MACROS[macro["macro"]]})
    send(api, host, values if not state["live"] else [(time.time(), k, v) for _, k, v in values])


if __name__ == "__main__":
    live_test.push, only_expression = push, live_test.changed_expressions
    fire = live_test.fire_all

    def fire_all(*args):
        live_test.changed_expressions = changed
        try:
            return fire(*args)
        finally:
            live_test.changed_expressions = only_expression

    live_test.fire_all = fire_all
    raise SystemExit(live_test.main())
