"""Scenarios of the added and corrected alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

FAST, SLOW = "pcp.fetch[atop-fast]", "pcp.fetch[atop-slow]"
# One value a minute stands for both collectors, then one every 5 seconds during the live phase.
MACROS = {"{$ATOP.FAST.INTERVAL}": "60s", "{$ATOP.SLOW.INTERVAL}": "60s", "{$ATOP.NODATA.KERNEL}": "40m", "{$ATOP.NODATA.SLOW}": "40m"}
# Five losses of pmcd around minute 60, then one more at minute 110: more than five within the hour again, after the 30 quiet minutes that closed the alert
MAX_PROBLEMS = {"PCP atop: pmcd keeps being lost (>={$ATOP.PMCD.LOST.MAX} times in 1h)": 2}
LIVE_MACROS = {"{$ATOP.FAST.INTERVAL}": "5s", "{$ATOP.SLOW.INTERVAL}": "5s", "{$ATOP.NODATA.KERNEL}": "1m", "{$ATOP.NODATA.SLOW}": "90s"}
LIVE_SECONDS, MINUTES = 900, 530
CORES, DISKS, VOLUMES, NICS, MOUNT = ["cpu0", "cpu1"], ["sda", "sdb"], ["vg-a", "vg-b"], ["eth0", "eth1", "wlan0"], "/mnt/share"
MEMORY = 16 * 1024 * 1024  # KiB


def instances(names: list[str]) -> str:
    return json.dumps([{"{#PCP.INST}": n} for n in names])


DISCOVERY = {g.CPU_RULE: instances(CORES), g.DISK_RULE: instances(DISKS), g.DM_RULE: instances(VOLUMES), g.NET_RULE: instances(NICS),
             "pcp.discovery[nfsclient.bytes.read.server]": instances([MOUNT])}

# Usual values of the metrics that have instances; everything else is 0 unless named in fast().
USUAL = {
    "kernel.percpu.cpu": (CORES, {"user": 20, "sys": 10, "wait.total": 0, "idle": 970}),
    "disk.dev": (DISKS, {"read": 5, "write": 5, "read_bytes": 100, "write_bytes": 100, "await": 5, "r_await": 5, "w_await": 5, "util": 3, "avg_qlen": 0.1, "inflight": 0}),
    "disk.dm": (VOLUMES, {"read": 5, "write": 5, "read_bytes": 100, "write_bytes": 100, "await": 5, "util": 3, "avg_qlen": 0.1}),
    "network.interface": (NICS, {"in.bytes": 1e4, "out.bytes": 1e4, "in.packets": 100, "out.packets": 100, "in.errors": 0, "out.errors": 0, "in.drops": 0,
                                 "out.drops": 0, "up": 1, "running": 1}),
    "nfsclient.bytes": ([MOUNT], {"read.server": 1e4, "write.server": 1e4}),
}


def names(profile: str) -> list[str]:
    lines = (g.ROOT / "files" / f"{profile}.metrics").read_text(encoding="utf-8").splitlines()
    return [n for line in lines if (n := line.split("#")[0].strip())]


def answer(values: dict, ms: float = 5.0, ok: int = 1) -> str:
    return json.dumps({"pmcd_ok": ok, "pmcd_error": "" if ok else "Connection refused", "fetch_ms": ms, "timestamp": 1, "metrics": values if ok else {}})


def fast(changes: dict | None = None, ms: float = 5.0, ok: int = 1, without: str = "") -> str:
    """``changes``: {metric: value} or {(metric, instance): value}. ``without``: module of pmcd that has stopped."""
    d: dict = dict.fromkeys(names("atop-fast"), 0)
    d |= {"kernel.cpu.util.idle": 97, "kernel.cpu.util.user": 2, "kernel.cpu.util.sys": 1, "mem.physmem": MEMORY, "mem.util.available": MEMORY // 2,
          "swap.length": 2 ** 32, "swap.free": 2 ** 32, "proc.nprocs": 300, "proc.runq.runnable": 1, "rpc.client.rpccnt": 10, "rpc.server.rpccnt": 10,
          "kernel.all.load": {"1 minute": 0.5, "5 minute": 0.5, "15 minute": 0.5}}
    d |= {f"kernel.all.pressure.{k}.avg": {"10 second": 0.1, "1 minute": 0.1, "5 minute": 0.1} for k in ("cpu.some", "memory.some", "memory.full", "io.some", "io.full")}
    d |= {f"{family}.{k}": dict.fromkeys(insts, v) for family, (insts, metrics) in USUAL.items() for k, v in metrics.items()}
    # Wi-Fi: 20 Mbit/s all the time and no value of the speed. No alert may open or stay in the unknown state.
    d["network.interface.in.bytes"] = d["network.interface.in.bytes"] | {"wlan0": 2.5e6}
    for where, value in (changes or {}).items():
        if isinstance(where, tuple):
            d[where[0]] = d[where[0]] | {where[1]: value}
        else:
            d[where] = value
    kernel = ("proc.", "nfsclient.")
    d = {k: v for k, v in d.items() if not (without == "linux" and not k.startswith(kernel) or without == "proc" and k.startswith("proc."))}
    return answer(d, ms, ok)


def slow(largest: float = 5, ok: int = 1, kernel: bool = True) -> str:
    """``largest``: memory of the largest process, in % of the memory."""
    d = {"hinv.ncpu": 8, "hinv.ndisk": 2, "hinv.ninterface": 2, "kernel.all.uptime": 1e5, "network.interface.baudrate": dict.fromkeys(NICS[:2], 125000000)}
    d = (d if kernel else {}) | {"proc.hog.cpu": {"000123 daemon": 1.5, "000456 editor": 0.2}, "proc.hog.mem": {"000123 daemon": int(MEMORY * largest / 100), "000456 editor": 9000}}
    return answer(d, ok=ok)


PSI, S10, S60 = "kernel.all.pressure.{}.avg", "10 second", "1 minute"
# (first minute, last minute excluded, {metric: value}); an alert that another one hides has its own period.
STEPS: list[tuple[int, int, dict]] = [
    # disks, volumes, one processor in the kernel, network
    (20, 30, {("disk.dev.inflight", "sda"): 3, ("disk.dev.read", "sda"): 0, ("disk.dev.write", "sda"): 0, ("disk.dev.util", "sda"): 50,
              ("disk.dm.read", "vg-a"): 0, ("disk.dm.write", "vg-a"): 0, ("disk.dm.util", "vg-a"): 100}),
    (20, 26, {("disk.dev.util", "sdb"): 100}),
    (20, 36, {("kernel.percpu.cpu.sys", "cpu0"): 950}),
    (20, 25, {("network.interface.in.errors", "eth0"): 1}),
    (40, 50, {("disk.dev.r_await", "sda"): 500, ("disk.dev.r_await", "sdb"): 3000, ("disk.dm.await", "vg-a"): 3000}),
    (65, 75, {("disk.dev.w_await", "sda"): 3000}),
    (60, 65, {("network.interface.in.drops", "eth0"): 50, ("network.interface.in.packets", "eth0"): 100000}),
    (60, 80, {("network.interface.out.drops", "eth1"): 8}),
    (130, 150, {("disk.dev.avg_qlen", "sda"): 100, ("disk.dm.avg_qlen", "vg-a"): 300, ("network.interface.in.bytes", "eth1"): 1.2e8}),
    (160, 167, {("disk.dev.await", "sda"): 100}),
    (130, 166, {("kernel.percpu.cpu.idle", "cpu1"): 10}),
    # processors, load, memory, storage pressure
    (130, 150, {"kernel.cpu.util.steal": 30, "kernel.cpu.util.intr": 60}),
    (155, 161, {"kernel.cpu.util.idle": 1}),
    (165, 171, {PSI.format("cpu.some"): {S10: 50, S60: 0}}),
    (175, 198, {PSI.format("cpu.some"): {S10: 0, S60: 90}}),
    (200, 209, {"kernel.all.load": {"1 minute": 20, "5 minute": 1, "15 minute": 1}}),
    (212, 233, {"kernel.all.load": {"1 minute": 1, "5 minute": 50, "15 minute": 1}}),
    (238, 244, {"mem.util.available": MEMORY // 20}),
    (248, 254, {"swap.pagesout": 100, "kernel.cpu.util.wait": 40}),
    (258, 262, {PSI.format("memory.full"): {S10: 20, S60: 0}, PSI.format("io.full"): {S10: 40, S60: 0}}),
    (265, 281, {PSI.format("memory.some"): {S10: 50, S60: 0}}),
    (285, 319, {PSI.format("io.some"): {S10: 90, S60: 0}}),
    # processes, NFS
    (335, 346, {"proc.runq.blocked": 100}),
    (350, 386, {"proc.runq.blocked": 5}),
    (350, 366, {"proc.runq.defunct": 500}),
    (390, 401, {"proc.nprocs": 2000}),
    (150, 154, {"rpc.client.rpcretrans": 5, "rpc.server.rpcerr": 5}),
]


def timeline(now: int) -> list[tuple]:
    start, out = now - MINUTES * 60, []
    for t in range(MINUTES):
        changes: dict = {}
        for first, last, values in STEPS:
            if first <= t < last:
                changes |= values
        # one value of three is not above the limit: the standard alerts, which want them all, stay silent
        if 420 <= t < 490:
            changes["kernel.cpu.util.idle"] = 11 if t % 3 == 0 else 1
        if 70 <= t < 142:
            changes["disk.dev.util", "sdb"] = 89 if t % 3 == 0 else 99
        if 160 <= t < 173:
            changes["network.interface.running", "eth1"] = t % 2
        if not (25 <= t < 48 and t % 5 == 0):  # one value of five is lost
            lost = t in (60, 62, 64, 66, 68) or 110 <= t < 119
            out.append((start + t * 60, FAST, fast(changes, ms=1500 if 50 <= t < 57 else 5, ok=0 if lost else 1)))
            if 19 <= t < 27:
                # "Interface errors" reads two items over 1m. With one value per minute, Zabbix can judge the second item while the window of the
                # first one is still empty: the alert closed and opened again in the same second. A real host has 60 values there; two are enough.
                out.append((start + t * 60 + 30, FAST, fast(changes)))
        out.append((start + t * 60, SLOW, slow(largest=90 if 125 <= t < 146 else 5)))
    return sorted(out, key=lambda x: x[0])


def live(second: int) -> list[tuple]:
    """The linux module stops (its slow values come back 30s after the fast ones), then the proc module, the slow profile goes silent, then the
    computer is switched off and starts again."""
    if 600 <= second < 760:
        return []                                         # switched off: nothing may fire
    if 760 <= second < 780:
        return [(FAST, fast(ok=0)), (SLOW, slow(ok=0))]   # the agent is ready before pmcd: nothing may fire either
    busy: dict = {}
    if 780 <= second < 840:                               # first minute of use, everything is busy: nothing may fire
        busy = {"kernel.cpu.util.idle": 1, "kernel.cpu.util.wait": 60, "proc.runq.blocked": 20, PSI.format("io.full"): {S10: 60, S60: 60}, PSI.format("cpu.some"): {S10: 60, S60: 60},
                ("disk.dev.util", "sda"): 100, ("disk.dev.await", "sda"): 300, ("disk.dev.r_await", "sda"): 300}
    out = [(FAST, fast(busy, without="linux" if 60 <= second < 170 else "proc" if 240 <= second < 340 else ""))]
    if not (400 <= second < 560 or 780 <= second < 805):  # the first slow values come after the fast ones
        out.append((SLOW, slow(kernel=not 60 <= second < 200)))
    return out


EMPTY = json.dumps({"pmcd_ok": 0, "pmcd_error": 'profile "atop-slow" not found', "fetch_ms": 0.1, "timestamp": 0, "metrics": {}})
UNREADABLE = [(FAST, EMPTY), (SLOW, EMPTY), (FAST, answer({"proc.nprocs": 1})), (SLOW, answer({"proc.hog.mem": {}})), (SLOW, answer({"proc.hog.mem": {"1 a": "x"}}))]
