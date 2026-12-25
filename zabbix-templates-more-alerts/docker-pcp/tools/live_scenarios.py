"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json

FAST, SLOW = "pcp.fetch[docker-fast]", "pcp.fetch[docker-slow]"
# One value a minute stands for the 1s collection. The windows of the standard "no data" alerts are out of reach: these values are old, and
# these alerts hide the others. Every other macro keeps its default, but the day in which new containers are counted.
MACROS = {"{$DOCKER.NODATA.TIME}": "100h", "{$DOCKER.SLOW.NODATA.TIME}": "100h", "{$DOCKER.GAPS.MIN.COUNT}": "5", "{$DOCKER.CHURN.WINDOW}": "2h",
          "{$DOCKER.EXPECTED}": "web, api", "{$DOCKER.STATS.NODATA}": "10m"}
LIVE_MACROS = {"{$DOCKER.STATS.NODATA}": "1m", "{$DOCKER.NODATA.TIME}": "1m"}
LIVE_SECONDS = 520
MAX_PROBLEMS = {"Docker: Expected container does not run (for {$DOCKER.EXPECTED.TIME})": 2}  # api is paused, then everything stops
NAMES = ["web", "api", "db", "loop1", "loop2", "loop3", "big"]
GB = 1024 ** 3


def cid(name: str) -> str:
    return (name.encode().hex() + "0" * 64)[:64] if not name.startswith("eph") else (f"{int(name[3:]):012x}" + "e" * 64)[:64]


def fast(names: list[str], *, status: int = 0, fetch_ms: int = 5, frozen: bool = False, dead: int = 0, timing: bool = True, change: dict | None = None, without: tuple = ()) -> str:
    normal = {"running": 1, "paused": 0, "restarting": 0, "pid": 7, "cpu_stats.cpu_usage.total_usage": 1e8, "cpu_stats.system_cpu_usage": 0 if frozen else 3e8,
              "memory_stats.usage": 5e8, "memory_stats.limit": 2e9, "memory_stats.stats.pgmajfault": 0}
    metrics: dict = {"docker.name": {cid(n): n for n in names}}
    for key, value in normal.items():
        metrics[f"docker.{key}"] = {cid(n): (change or {}).get((n, key), value) for n in names if (n, key) not in without}
    metrics["docker.running"] |= {f"{i:064x}": 0 for i in range(dead)}
    if status:
        metrics = {}
    return json.dumps({"pmcd_ok": 1, "fetch_ms": fetch_ms, "metrics": metrics | {"pmcd.agent.status": {"docker": status}} | ({"docker.control.timing": 1} if timing else {})})


def slow(names: list[str], version: str = "29.0", leak: float = 0.5 * GB) -> str:
    anon = {cid(n): leak if n == "db" else 2 * GB if n == "big" else 1e8 for n in names}
    return json.dumps({"pmcd_ok": 1, "metrics": {"docker.version": version, "docker.memory_stats.stats.active_anon": anon,
                                                 "docker.memory_stats.stats.inactive_anon": dict.fromkeys(anon, 0)}})


# Not like any later document, so that "discard unchanged" keeps the first old value.
DISCOVERY = {FAST: fast([*NAMES, "eph9999"], change={("api", "paused"): 2})}


def timeline(now: int) -> list[tuple]:
    minutes, out = 260, []
    start = now - minutes * 60
    permanent = [n for n in NAMES if n != "big"]
    # --- two days before: the usual number of containers, and the memory of db that grows for 36 hours
    for t in range(start - 50 * 3600, start, 1800):
        hours = (t - start) / 3600 + 50
        out += [(t, FAST, fast(permanent)), (t, SLOW, slow(permanent, leak=GB + min(hours, 36) * GB / 20))]
    for t in range(minutes):
        names, change, kw = list(NAMES), {}, {}

        def during(a: int, b: int) -> bool:
            return a <= t < b

        if during(5, 67):
            names.append(f"eph{t}")  # a build container that lives for one minute
        if during(5, 75):
            kw["dead"] = 60
        if during(10, 60):
            change[("api", "paused")] = 2
        if during(70, 85):
            change |= {(n, "restarting"): 4 for n in ("loop1", "loop2", "loop3")}
        if during(100, 125):
            change |= {(n, k): 0 for n in ("loop2", "loop3") for k in ("running", "pid")}
        if during(140, 147):
            change |= {(n, k): 0 for n in NAMES for k in ("running", "pid")}
        kw["frozen"] = during(160, 170)
        if during(170, 185):
            kw["fetch_ms"] = 1500
        if during(205, 212) and t % 2:
            kw["status"] = 1
        if during(215, 230):
            change[("web", "memory_stats.stats.pgmajfault")] = 200
        clock = start + t * 60
        if not (during(190, 202) and t % 3):
            out.append((clock, FAST, fast(names, change=change, **kw)))
        out.append((clock, SLOW, slow(names, version="29.0" if t < 90 else "29.1", leak=GB + 36 * GB / 20)))
    return out


def live(second: int) -> list[tuple]:
    """The memory of a running container is no longer known, then comes back; later, the PMDA answers but gives no control value."""
    lost = 80 <= second < 260
    return [(FAST, fast(NAMES, without=(("web", "memory_stats.usage"),) if lost else (), timing=not 320 <= second < 440)), (SLOW, slow(NAMES, version="29.1", leak=GB + 36 * GB / 20))]


# For ../../tools/live_errors.py: pmcd stopped, PMDA stopped, no container at all.
UNREADABLE = [(FAST, '{"pmcd_ok":0,"fetch_ms":1,"metrics":{}}'), (FAST, fast([], status=1)), (FAST, fast([])), (SLOW, '{"pmcd_ok":0,"metrics":{}}')]
