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


def push(api, host, values):
    clocks = [list(part) for _, part in itertools.groupby(values, key=lambda v: v[0])]
    if len(clocks) >= 100:
        for before, part in zip([None, *clocks], clocks):
            send(api, host, part)
            time.sleep(1 if before and part[0][0] - before[0][0] < 3600 else 0.25)
        state.update(timeline=True, live=False)  # the next file has its own host, whose macros are to be shortened too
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
unsupported = live_test.unsupported
# Standard alerts that depend on the way the PMDA answers: 2 and 4 instead of 1, and frozen values when Docker stops.
CORRECTED = ("Container is paused", "Container restarted or restarting", "values are frozen (for {$DOCKER.FROZEN.TIME})")


def check(api, hostid):
    errors = unsupported(api, hostid)
    triggers = api("trigger.get", {"hostids": hostid, "output": ["description"]})
    for name in CORRECTED:
        ids = [t["triggerid"] for t in triggers if t["description"].endswith(name)]
        if not api("event.get", {"objectids": ids, "source": 0, "object": 0, "value": 1, "output": ["eventid"]}):
            errors.append(f"corrected standard alert never fired: {name}")
    return errors


live_test.unsupported = check
fire_all = live_test.fire_all


def fire(*args):
    """A build container without any value yet has an unknown nodata() over the 100h of this test; live_ephemeral.py checks the default window."""
    return [e for e in fire_all(*args) if not ("Container metrics disappeared" in e and "100h" in e)]


live_test.fire_all = fire
raise SystemExit(live_test.main())
