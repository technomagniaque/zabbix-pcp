#!/usr/bin/env python3
"""../../tools/live_test.py for this template.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

The timeline is pushed one clock at a time, because the items of a trigger would otherwise not move at the same pace. The nodata() windows
stay long meanwhile, since these values are old and the alerts about a silent collector hide the others; they are shortened before the live phase.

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


def known_states(api, host):
    """No alert may be in the unknown state, in particular "Link is full" of wlan0, which has traffic and no value of the speed."""
    triggers = api("trigger.get", {"host": host, "output": ["description", "state", "error"], "expandDescription": True})
    if not any("wlan0" in t["description"] for t in triggers):
        raise SystemExit("FAILED: no alert was created for wlan0")
    unknown = [t for t in triggers if t["state"] == "1"]
    for t in unknown:
        print(f"UNKNOWN STATE {t['description']}: {t['error']}")
    if unknown:
        raise SystemExit(f"FAILED: {len(unknown)} alert(s) in the unknown state after the timeline")
    print(f"OK no unknown state after the timeline ({len(triggers)} alerts)")


def push(api, host, values):
    clocks = [list(part) for _, part in itertools.groupby(values, key=lambda v: v[0])]
    if len(clocks) >= 100:
        for before, part in zip([None, *clocks], clocks):
            send(api, host, part)
            time.sleep(1 if before and part[0][0] - before[0][0] < 3600 else 0.25)
        time.sleep(5)
        known_states(api, host)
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


live_test.push = push
raise SystemExit(live_test.main())
