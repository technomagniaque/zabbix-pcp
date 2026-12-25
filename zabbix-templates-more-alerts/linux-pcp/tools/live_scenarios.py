"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json

# One value a minute stands for the fast collector, and the long windows are shortened.
MACROS = {"{$PCP.INTERVAL.FAST}": "60", "{$PCP.NODATA.FAST}": "40m", "{$PCP.NODATA.SLOW}": "40m", "{$PCP.NVME.NODATA}": "40m", "{$PCP.JBD2.NODATA}": "40m",
          "{$PCP.NVME.EVENT.WINDOW}": "30m", "{$PCP.NVME.SPARE.WINDOW}": "1h", "{$PCP.NVME.WEAR.WINDOW}": "1h"}
LIVE_MACROS = {"{$PCP.NODATA.FAST}": "1m", "{$PCP.NODATA.SLOW}": "40s", "{$PCP.NVME.NODATA}": "1m", "{$PCP.JBD2.NODATA}": "1m"}
LIVE_SECONDS = 420
NODES, DRIVES, JOURNALS = ["node0", "node1"], ["nvme0n1", "nvme1n1"], ["dm-1-8", "sdb1-8"]
MINUTES, GB, RAM = 320, 1024 ** 3, 32 * 1024 ** 3


def instances(macro: str, names: list[str]) -> str:
    return json.dumps([{macro: n} for n in names])


DISCOVERY = {"pcp.numa.discovery": instances("{#PCP.NUMA}", NODES), "pcp.nvme.discovery": instances("{#PCP.NVME}", DRIVES),
             "pcp.jbd2.discovery": instances("{#PCP.JBD2}", JOURNALS)}


def each(key: str, names: list[str], value: float) -> dict:
    return {f"{key}[{n}]": value for n in names}


FAST = {"kernel.all.blocked": 0, "kernel.all.runnable": 1, "kernel.all.pswitch": 4000, "kernel.all.sysfork": 10, "linux.pcp.mem.dirty_bytes": 5e6,
        "linux.pcp.mem.writeback_bytes": 0, "network.softnet.dropped": 0, "network.softnet.time_squeeze": 0, "network.tcp.listendrops": 0,
        "network.tcp.listenoverflows": 0, "network.tcpconn.established": 200, "network.tcpconn.time_wait": 20, "network.tcpconn.close_wait": 1}
FAST |= each("kernel.pernode.cpu.user", NODES, 100) | each("kernel.pernode.cpu.sys", NODES, 50)
FAST |= each("jbd2.transaction.count", JOURNALS, 0.2) | each("jbd2.transaction.average.time.running", JOURNALS, 5000)
SLOW = {"linux.pcp.mem.anon_bytes": 4 * GB, "linux.pcp.mem.corrupthardware_bytes": 0, "linux.pcp.mem.pagetables_bytes": 1e8, "linux.pcp.mem.shmem_bytes": 1e8,
        "linux.pcp.mem.slab_bytes": RAM * 0.05, "linux.pcp.mem.slab_pct": 5, "linux.pcp.mem.slab_reclaimable_bytes": RAM * 0.03,
        "linux.pcp.mem.slab_unreclaimable_bytes": RAM * 0.02, "linux.pcp.oom_kill_total": 7, "mem.vmstat.allocstall_normal": 0, "mem.vmstat.pgscan_kswapd": 0,
        "mem.vmstat.pgsteal_kswapd": 0, "vfs.dentry.count": 1e5, "vfs.inodes.count": 1e5, "zswap.pool_limit_hit": 0, "zswap.pool_total_size": 0,
        "zswap.reject_alloc_fail": 0, "zswap.reject_reclaim_fail": 0, "zswap.stored_pages": 0}
SMART = {"available_spare": 100, "composite_temperature": 40, "critical_warning": "0x00", "media_and_data_integrity_errors": 0, "percentage_used": 10,
         "power_on_hours": 1000, "unsafe_shutdowns": 5}
for name, normal in SMART.items():
    SLOW |= each(f"smart.nvme_attributes.{name}", DRIVES, normal)
HEALTH = {"exporter.pmcd.active": 1, "exporter.fast.active": 1, "exporter.slow.active": 1, "exporter.publisher.version": "1.0.0"}


def values(*groups: dict) -> list[tuple]:
    return [(f"pcp.{k}", v) for g in groups for k, v in g.items()]


def nvme(name: str, drive: int = 0) -> str:
    return f"smart.nvme_attributes.{name}[{DRIVES[drive]}]"


def timeline(now: int) -> list[tuple]:
    start, out = now - MINUTES * 60, []
    for t in range(MINUTES):
        fast, slow, health = dict(FAST), dict(SLOW), dict(HEALTH)

        def during(a: int, b: int, group: dict, key: str, value) -> None:
            if a <= t < b:
                group[key] = value

        during(20, 40, fast, "kernel.all.sysfork", 1000)
        during(50, 58, fast, "kernel.all.pswitch", 0)
        for a in (62, 64, 66):
            during(a, a + 1, health, "exporter.fast.active", 0)
        slow["linux.pcp.oom_kill_total"] += sum(t >= a for a in (80, 85, 90))
        during(100, 150, slow, "linux.pcp.mem.pagetables_bytes", RAM * 0.2)
        during(110, 130, slow, "linux.pcp.mem.shmem_bytes", RAM * 0.7)
        during(140, 160, slow, "mem.vmstat.pgscan_kswapd", 10000)
        during(140, 160, slow, "mem.vmstat.pgsteal_kswapd", 500)
        during(165, 180, fast, "linux.pcp.mem.writeback_bytes", 5e7)
        during(170, 250, slow, "linux.pcp.mem.slab_unreclaimable_bytes", RAM * 0.4)
        during(170, 250, slow, "linux.pcp.mem.slab_bytes", RAM * 0.43)
        during(170, 250, slow, "linux.pcp.mem.slab_pct", 43)
        during(185, 205, fast, "linux.pcp.mem.dirty_bytes", RAM * 0.4)
        during(210, 225, slow, "zswap.pool_limit_hit", 5)
        during(240, 255, slow, "zswap.reject_reclaim_fail", 10)
        during(250, 251, fast, "network.tcp.listendrops", 0.8)
        during(255, 290, fast, "network.tcpconn.close_wait", 500)
        during(255, 270, fast, "network.tcpconn.time_wait", 30000)
        during(275, 300, fast, "network.tcpconn.established", 5)
        during(100, 160, fast, "jbd2.transaction.count[sdb1-8]", 500)
        during(60, 999, slow, nvme("media_and_data_integrity_errors"), 3)
        during(100, 999, slow, nvme("unsafe_shutdowns"), 6)
        during(130, 999, slow, nvme("available_spare"), 96)
        during(170, 999, slow, nvme("percentage_used"), 13)
        during(200, 210, slow, nvme("percentage_used", 1), 101)
        during(215, 220, slow, nvme("critical_warning"), "0x08")
        lost = 5 <= t < 28 and t % 5 == 0  # one fast value of five
        out += [(start + t * 60, k, v) for k, v in values(*(() if lost else (fast,)), slow, health)]
    return out


def live(second: int) -> list[tuple]:
    """One drive and one file system are lost, then the whole slow collector goes silent."""
    fast, slow = dict(FAST), dict(SLOW)
    slow["linux.pcp.oom_kill_total"] = 10
    if 60 <= second < 180:
        fast = {k: v for k, v in fast.items() if "sdb1-8" not in k}
        slow = {k: v for k, v in slow.items() if DRIVES[1] not in k}
    return values(fast, HEALTH, *(() if 240 <= second < 340 else (slow,)))


def defaults() -> tuple[dict, list[str]]:
    """One drive has worn out and lost spare blocks (../../tools/live_defaults.py)."""
    return ({f"pcp.{nvme('percentage_used')}": 13, f"pcp.{nvme('available_spare')}": 96},
            ["Spare blocks are being used up", "The drive wears out too fast"])
