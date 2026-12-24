"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MACROS = {"{$PCPZFS.INTERVAL.FAST}": "1m", "{$PCPZFS.NODATA.FAST}": "40m", "{$PCPZFS.NODATA.SLOW}": "40m", "{$PCPZFS.SMART.NODATA}": "40m"}
LIVE_MACROS = {"{$PCPZFS.NODATA.FAST}": "1m", "{$PCPZFS.NODATA.SLOW}": "40s", "{$PCPZFS.SMART.NODATA}": "1m"}
LIVE_SECONDS = 540
MAX_PROBLEMS = {"PCP: pmcd has been restarted": 2,        # one restart alone, then the beginning of a loop
                "PCP: A module of pmcd has been restarted": 2}
DISKS, MODULES = ["sda", "sdb", "sdc", "sdd"], ["linux", "pmcd", "smart", "sockets", "zfs"]
HOUR, MINUTES = 3600, 400


def instances(*names: str) -> str:
    return json.dumps([{"{#PCP.INST}": n} for n in names])


DISCOVERY = {"pcp.discovery[kernel.pernode.cpu.user]": instances("node0"), "pcp.discovery[zfs.pool.state]": instances("tank"),
             g.SMART_RULE: instances(*DISKS), g.DISK_RULE: instances(*DISKS, "sr0"), g.IF_RULE: instances("lo", "eth0"),
             g.PMDA_RULE: json.dumps([{"{#PMDA.NAME}": n} for n in MODULES])}


def answer(metrics: dict, ms: float = 5.0, ok: int = 1) -> str:
    return json.dumps({"pmcd_ok": ok, "pmcd_error": "" if ok else "profile not found", "fetch_ms": ms, "timestamp": 1, "metrics": metrics if ok else {}})


def fast(ms: float = 5.0, missing: int = 0, **over) -> str:
    names = [line.split("#")[0].strip().split(":")[0] for line in (g.ROOT / "files" / "zfs-fast.metrics").read_text().splitlines()]
    d = {n: 0 for n in names if n} | {"kernel.all.pswitch": 4000.5, "kernel.pernode.cpu.user": {"node0": 100}, "kernel.pernode.cpu.sys": {"node0": 50},
                                      "nfs4.server.reqs": dict.fromkeys(("read", "write", "commit", "getattr", "lookup", "open"), 1)}
    for n in ("rcnt", "wcnt", "rtime", "wtime", "nread", "nwritten"):
        d[f"zfs.pool.{n}"] = {"tank": 0}
    d |= {k.replace("__", "."): v for k, v in over.items()}
    for n in [k for k in d if k.startswith("network.tcp")][:missing]:
        del d[n]
    return answer(d, ms)


def slow(slab: int = 5, stall: float = 0, temps: dict | None = None, smart: bool = True) -> str:
    names = [line.split("#")[0].strip().split(":")[0] for line in (g.ROOT / "files" / "zfs-slow.metrics").read_text().splitlines()]
    d = {n: 1 for n in names if n and not n.startswith("smart.")}
    d |= {"hinv.physmem": 32000, "mem.util.slab": 32000 * 1024 * slab // 100, "mem.vmstat.allocstall_normal": stall, "mem.util.corrupthardware": 0,
          "zfs.pool.state": {"tank": 1}, "pmcd.agent.status": dict.fromkeys(MODULES, 0)}
    if smart:
        for a in ("reallocated_sector_count", "current_pending_sector", "offline_uncorrectable", "udma_crc_error_count", "power_on_hours", "power_cycle_count"):
            d[f"smart.attributes.{a}.raw"] = dict.fromkeys(DISKS, 0)
        d["smart.attributes.temperature_celsius.raw"] = dict.fromkeys(DISKS, 35) if temps is None else temps
    return answer(d)


def extra(pid: int = 1000, seq: int = 14, available: float = 30, hit: float = 99, retrans: float = 0.1, latency: dict | None = None, health: dict | None = None,
          errors: float = 0, drops: float = 0, used: float = 5, ok: int = 1) -> str:
    ms = dict.fromkeys(DISKS, 7.0) | (latency or {})
    net = {"in.bytes": 1192.0929 * 1048576 * used / 100, "out.bytes": 1000, "in.errors": errors, "out.errors": 0, "in.drops": drops, "out.drops": 0, "speed": 1192.0929}
    return answer({"pmcd.pid": pid, "pmcd.seqnum": seq, "hinv.physmem": 32000, "mem.util.available": int(32000 * 1024 * available / 100),
                   "disk.dev.total": dict.fromkeys(DISKS, 10.0), "disk.dev.total_rawactive": {k: v * 10 for k, v in ms.items()},
                   "zfs.arc.demand.data_hits": 5 * hit, "zfs.arc.demand.data_misses": 5 * (100 - hit), "zfs.arc.demand.metadata_hits": 5 * hit,
                   "zfs.arc.demand.metadata_misses": 5 * (100 - hit), "network.tcp.outsegs": 1000, "network.tcp.retranssegs": 10 * retrans,
                   "smart.health": dict.fromkeys(DISKS, "PASSED") | (health or {})} | {f"network.interface.{k}": {"lo": 0, "eth0": v} for k, v in net.items()}, ok=ok)


def timeline(now: int) -> list[tuple]:
    start = now - MINUTES * 60
    v = [(start - h * HOUR, k, x) for h in range(24, 0, -1) for k, x in ((g.FAST, fast()), (g.SLOW, slow()), (g.EXTRA, extra()))]
    for t in range(MINUTES):
        def during(a: int, b: int) -> bool:
            return a <= t < b

        c = start + t * 60
        # --- fast: one value of five is lost, then blocked readings, frozen counters, missing metrics
        if not (during(5, 28) and t % 5 == 0):
            v.append((c, g.FAST, fast(
                ms=1500 if during(30, 37) else 5, missing=5 if during(60, 76) else 0, kernel__all__pswitch=0 if during(50, 58) else 4000.5,
                kernel__all__blocked=30 if during(90, 115) else 0, mem__util__writeback=5000 if during(120, 135) else 0,
                rpc__server__rpcerr=3 if during(140, 148) else 0, rpc__server__fh_stale=20 if during(150, 165) else 0)))
        v.append((c, g.SLOW, slow(slab=40 if during(100, 170) else 5, stall=50 if during(20, 35) else 0, smart=not during(80, 96),
                                  temps=dict.fromkeys(DISKS, 35) | ({"sdb": 65 if t >= 212 else 55} if during(206, 222) else {}))))
        # pmcd restarts alone, then three times; a module restarts alone, then three times
        pid = 1000 + sum(t >= a for a in (100, 120, 125, 130))
        seq = 14 + sum(t >= a for a in (195, 265, 267, 269))
        # one slow disk, long enough for the lower alert to be true as well; then all of them
        lat = {"sda": 150.0} if during(140, 158) else dict.fromkeys(DISKS, 200.0) if during(170, 190) else {}
        v.append((c, g.EXTRA, extra(pid, seq, available=3 if during(5, 14) else 30, hit=30 if during(230, 310) else 99, retrans=10 if during(120, 136) else 0.1,
                                    latency=lat, health={"sdb": "FAILED!", "sdc": ""} if during(200, 205) else None, errors=5 if during(140, 160) else 0,
                                    drops=100 if during(170, 190) else 0, used=98 if during(200, 222) else 5, ok=0 if during(345, 358) else 1)))
    return v


def live(second: int) -> list[tuple]:
    """One disk goes silent, then the whole slow collector, then the extra one."""
    out = [(g.FAST, fast())]
    if not 380 <= second < 470:
        out.append((g.EXTRA, extra(1004, 18)))
    if not 240 <= second < 340:
        temps = {d: 35 for d in DISKS if d != "sdb" or not 60 <= second < 180}
        out.append((g.SLOW, slow(temps=temps)))
    return out
