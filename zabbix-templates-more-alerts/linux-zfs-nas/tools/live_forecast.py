#!/usr/bin/env python3
"""Play the life of a pool on the disposable server and check when the "full in less than" alerts open and close.

    cd zabbix-templates-more-alerts
    tools/disposable-zabbix.sh run python3 -B linux-zfs-nas/tools/live_forecast.py

Each case is played for the estimate on raw space (no nas.zpool.status) and for the one on usable space.
SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "tools")]
import extend  # noqa: E402
import generate_template as g  # noqa: E402
import live_scenarios as sc  # noqa: E402
import live_test as lt  # noqa: E402
import yaml  # noqa: E402

DAY, HOUR = 86400, 3600
# Free space in % of the pool: start, then (days, change per day) or a jump. Expected events, in days since the start:
# (+1 opens / -1 closes, earliest, latest).
CASES = {
    "steady growth": (25, [(4, 0), (18, -1)], "AVG", [(1, 7, 10)]),
    "6% freed at once": (20, [(3, 0), (12, -1), 6, (8, 0)], "AVG", [(1, 5, 8), (-1, 15, 15.25)]),
    "growth comes back after that": (20, [(3, 0), (12, -1), 6, (13, -1)], "AVG", [(1, 5, 8), (-1, 15, 15.25), (1, 19, 23)]),
    "growth stops, nothing freed": (20, [(3, 0), (12, -1), (10, 0)], "AVG", [(1, 5, 8), (-1, 15, 17)]),
    "0.3% freed, growth goes on": (20, [(3, 0), (10, -1), 0.3, (3, -1)], "AVG", [(1, 5, 8)]),
    "fast growth, then 60% freed": (66, [(1, 0), (7, -9), 60, (8, 0)], "HIGH", [(1, 2, 5), (-1, 8, 8.25)]),
}


def points(start: float, steps: list) -> list[tuple[float, float]]:
    out, day, free = [], 0.0, start
    for step in steps:
        if not isinstance(step, tuple):
            free += step
            continue
        for _ in range(step[0] * 24):
            out.append((day, free))
            day, free = day + HOUR / DAY, free + step[1] / 24
    return out


def main() -> int:
    api, failed = lt.Api(), 0
    doc, name = lt.trapper_copy(yaml.safe_load((g.ROOT / g.FILES[0]).read_text(encoding="utf-8")))
    template = api.load(extend.render(doc), name)
    runs = []
    for case, (start, steps, level, expected) in CASES.items():
        for kind in ("raw", "usable"):
            host = f"forecast-{len(runs)}-{int(time.time())}"
            runs.append((case, kind, level, expected, points(start, steps), host, api.host(host, [template], sc.MACROS)))
    time.sleep(60)  # nodata() on a new item: the raw estimate only works without usable space
    for case, kind, level, expected, data, host, hostid in runs:
        begin = int(time.time() - data[-1][0] * DAY)
        values = []
        for day, free in data:
            clock = int(begin + day * DAY)
            values.append((clock, g.SLOW_MASTER, sc.slow(free / 100)))
            if kind == "usable":
                values.append((clock, g.STATUS, sc.status(clock, free / 100)))
        lt.push(api, host, values)
        time.sleep(8)
        found = [t for t in api("trigger.get", {"hostids": hostid, "output": ["description"]})
                 if f"FULL.TIME.{level}}}" in t["description"] and ("Raw" in t["description"]) == (kind == "raw")]
        events = api("event.get", {"objectids": found[0]["triggerid"], "source": 0, "object": 0, "output": ["clock", "value"], "sortfield": "eventid"})
        seen = [(1 if e["value"] == "1" else -1, round((int(e["clock"]) - begin) / DAY, 2)) for e in events]
        ok = len(found) == 1 and len(seen) == len(expected) and all(s == way and low <= d <= high for (s, d), (way, low, high) in zip(seen, expected))
        failed += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {kind:6} {level:4} {case}: {' '.join(('open' if s > 0 else 'close') + f' day {d}' for s, d in seen) or 'nothing'}")
    print("FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
