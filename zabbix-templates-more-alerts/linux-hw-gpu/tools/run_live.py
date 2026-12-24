#!/usr/bin/env python3
"""../../tools/live_test.py with the last part of the scenarios sent one clock per second.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

Many values sent at once would reach the items of a trigger at different speeds, and a trigger that reads several of them
would flap, which does not happen with one document per second.

SPDX-License-Identifier: MIT
"""
import itertools
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import live_test  # noqa: E402

send = live_test.push


def push(api, host, values):
    clocks = [list(part) for _, part in itertools.groupby(values, key=lambda v: v[0])]
    if len(clocks) < 100:
        send(api, host, values)
        return
    detail = next(i for i in range(1, len(clocks)) if clocks[i][0][0] - clocks[i - 1][0][0] < 3600)
    for i in range(0, detail - 1, 10):
        send(api, host, [v for part in clocks[i:min(i + 10, detail - 1)] for v in part])
        time.sleep(1)
    time.sleep(20)
    for part in clocks[detail - 1:]:
        send(api, host, part)
        time.sleep(1)


live_test.push = push
raise SystemExit(live_test.main())
