#!/usr/bin/env python3
"""Play the life of the caches and of the disk on the disposable server and check when the "full in less than" alerts open and close.

    cd zabbix-templates-more-alerts
    tools/disposable-zabbix.sh run python3 -u -B zabbix-server-pg-web/tools/live_forecast.py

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

lt.COLLECTED = (*lt.COLLECTED, "INTERNAL")
DAY = 86400
# Start in %, then (days, change per day) or a jump. Expected events of each level, in days since the start:
# (+1 opens / -1 closes, earliest, latest).
CACHE = {
    # Shape of a real failure: two bursts of new items with a quiet night between them, then a larger cache.
    "two bursts, then enlarged": (36, [(1.5, 0), (0.3, 130), (0.5, 0), (0.15, 150), -85, (2, 0)],
                                  {"AVG": [(1, 1.5, 1.7), (-1, 2.44, 2.47)], "HIGH": [(1, 1.5, 1.9), (-1, 2.44, 2.47)]}),
    "enlarged, growth goes on": (20, [(1, 0), (4, 14), -64, (4, 14)], {"AVG": [(1, 1.4, 2), (-1, 4.99, 5.03), (1, 5.8, 6.3)], "HIGH": []}),
    "restart, the cache fills up again": (20, [(2, 0), -16, (1 / 24, 384), (2, 0)], {"AVG": [], "HIGH": []}),
    "growth stops": (20, [(1, 0), (4, 14), (3, 0)], {"AVG": [(1, 1.4, 2), (-1, 5.1, 6)], "HIGH": []}),
}
DISK = {
    "steady growth": (25, [(4, 0), (18, -1)], {"AVG": [(1, 7, 10)]}),
    "6% freed at once": (20, [(3, 0), (12, -1), 6, (8, 0)], {"AVG": [(1, 5, 8), (-1, 15, 15.25)]}),
    "growth comes back after that": (20, [(3, 0), (12, -1), 6, (13, -1)], {"AVG": [(1, 5, 8), (-1, 15, 15.25), (1, 19, 23)]}),
    "growth stops, nothing freed": (20, [(3, 0), (12, -1), (10, 0)], {"AVG": [(1, 5, 8), (-1, 15, 17)]}),
    "fast growth, then 60% freed": (66, [(1, 0), (6.6, -9), 60, (8, 0)], {"HIGH": [(1, 2, 5), (-1, 7.6, 7.85)]}),
}


def points(start: float, steps: list, step_s: int) -> list[tuple[float, float, bool]]:
    """(day, value, just after a jump)"""
    out, day, value, jumped = [], 0.0, float(start), False
    for step in steps:
        if not isinstance(step, tuple):
            value, jumped = value + step, True
            continue
        for _ in range(round(step[0] * DAY / step_s)):
            out.append((day, value, jumped))
            day, value, jumped = day + step_s / DAY, value + step[1] * step_s / DAY, False
    return out


def main() -> int:
    api, failed = lt.Api(), 0
    doc, name = lt.trapper_copy(yaml.safe_load((g.ROOT / g.FILES[0]).read_text(encoding="utf-8")))
    template = api.load(extend.render(doc), name)
    runs = []
    for subject, cases, step_s in (("cache", CACHE, 600), ("disk", DISK, 3600)):
        for case, (start, steps, expected) in cases.items():
            host = f"forecast-{len(runs)}-{int(time.time())}"
            runs.append((subject, case, points(start, steps, step_s), expected, host, api.host(host, [template], sc.MACROS)))
    time.sleep(15)  # configuration cache of the disposable server: 5s
    for subject, case, data, expected, host, hostid in runs:
        begin, values = int(time.time() - data[-1][0] * DAY), []
        boot = begin - 40 * DAY
        for day, value, jumped in data:
            clock = int(begin + day * DAY)
            if subject == "disk":
                values += [(clock, g.FREE, int(sc.DISK * value / 100)), (clock, g.PFREE, value)]
            else:
                boot = clock if jumped else boot  # a larger cache needs a restart
                values.append((clock, g.STATS, sc.stats(clock, boot, 500 * (clock - begin), config=value, trend=value)))
        lt.push(api, host, values)
        time.sleep(10)
        triggers = api("trigger.get", {"hostids": hostid, "output": ["description"]})
        for label in ("Disk",) if subject == "disk" else ("Configuration", "Trend"):
            for level, wanted in expected.items():
                found = [t for t in triggers if f"FULL.TIME.{level}}}" in t["description"] and label in t["description"]]
                events = api("event.get", {"objectids": found[0]["triggerid"], "source": 0, "object": 0, "output": ["clock", "value"], "sortfield": "eventid"})
                seen = [(1 if e["value"] == "1" else -1, round((int(e["clock"]) - begin) / DAY, 2)) for e in events]
                ok = len(found) == 1 and len(seen) == len(wanted) and all(s == way and low <= d <= high for (s, d), (way, low, high) in zip(seen, wanted))
                failed += not ok
                print(f"{'OK  ' if ok else 'FAIL'} {label:13} {level:4} {case}: {' '.join(('open' if s > 0 else 'close') + f' day {d}' for s, d in seen) or 'nothing'}")
    print("FAIL" if failed else "OK")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
