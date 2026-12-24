"""Scenarios of the added alerts, played by ../../tools/live_test.py. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

# Only the nodata windows are shortened, with the heartbeat that must stay well below them (1m for 3m by default),
# and the gap threshold follows the 10s step used here.
MACROS = {"{$LKH.NODATA.NATIVE}": "1m", "{$LKH.NVME.NODATA}": "1m", "{$LKH.RESTARTS.NODATA}": "1m",
          "{$LKH.NODATA.SLOW}": "30s", "{$LKH.HEARTBEAT}": "5s", "{$LKH.GAPS.MIN.COUNT}": "15"}
LIVE_SECONDS = 420
# Also in problem state before the first value, then again when the collection stops at the end.
MAX_PROBLEMS = {"Linux kernel telemetry: No fast telemetry data": 2, "Linux kernel telemetry: No slow telemetry data": 2}
AER = "/sys/devices/pci0000:00/0000:00:01.0"
SENSORS = {"coretemp_0_Core_0": 40, "spd5118_0_temp1": 45, "nvme_0_Composite": 42, "cxgb4_0_temp1": 77}


def _entries(paths: list[str]) -> str:
    return json.dumps([{"basename": p.rsplit("/", 1)[1], "pathname": p, "dirname": p.rsplit("/", 1)[0]} for p in paths])


def sensors(*lost: str) -> str:
    return json.dumps([{"{#TEMP.ID}": s, "{#TEMP.CHIP}": s.rsplit("_", 1)[0], "{#TEMP.LABEL}": s.rsplit("_", 1)[1]}
                       for s in SENSORS if s not in lost])


TEMP_KEY = "linux.telemetry[temp.discovery]"
DISCOVERY = {
    TEMP_KEY: sensors(),
    g.NODES_KEY: _entries(["/sys/devices/system/node/node0", "/sys/devices/system/node/node1"]),
    g.EDAC_KEY: _entries(["/sys/devices/system/edac/mc/mc0"]),
    g.AER_KEY: _entries([AER + "/aer_rootport_total_err_fatal"]),
}


def fast(counters: dict) -> str:
    return json.dumps({"entropy_avail": counters.get("entropy", 256), "file_nr_alloc": 5000, "cpu_freq_avg_hz": 0, "tcp_curr_estab": 10,
                       "vm_pgfault": 0, "vm_pgmajfault": 0, "tcp_in_segs": 0, "udp_in_dgrams": 0, "udp_out_dgrams": 0,
                       "softnet_packets": 0, "softnet_dropped": 0} | {k: counters.get(k, 0) for k in (
                           "vm_pswpin", "vm_pswpout", "tcp_out_segs", "tcp_retrans_segs", "udp_rcvbuf_errs", "softnet_time_squeeze")})


def slow(failed: int = 0, active: int = 100, restarts: int | None = 7, temps: dict | None = None) -> str:
    d = {"systemd_failed": failed, "systemd_active": active, "temps": SENSORS | (temps or {})}
    if restarts is not None:
        d["systemd_restarts_total"] = restarts
    d["temps"] = {k: v for k, v in d["temps"].items() if v is not None}
    return json.dumps(d)


def node(avail_pct: float) -> str:
    total = 32_000_000
    return (f"Node 0 MemTotal: {total} kB\nNode 0 MemFree: {int(total * avail_pct / 100)} kB\nNode 0 Active(file): 0 kB\n"
            "Node 0 Inactive(file): 0 kB\nNode 0 SReclaimable: 0 kB\n")


def irq(name: str, n: int) -> str:
    return f" {name}:   {n}   0   1   Something interrupts"


def timeline(now: int) -> list[tuple]:
    """Two hours and a half of data, after a day of normal systemd values."""
    v: list[tuple] = []
    start = now - 150 * 60
    # The average of the previous day needs a day of history.
    v += [(c, g.SLOW_MASTER, slow()) for c in range(start - 26 * 3600, start, 600)]

    def between(m: float, a: float, b: float) -> bool:
        return a <= m < b

    # --- fast: everything goes wrong between minutes 30 and 48; gaps between 80 and 92
    total = {k: 0.0 for k in ("vm_pswpin", "vm_pswpout", "tcp_out_segs", "tcp_retrans_segs", "udp_rcvbuf_errs", "softnet_time_squeeze")}
    for c in range(start, now, 10):
        m = (c - start) / 60
        bad = between(m, 30, 48)
        for key, normal, wrong in (("vm_pswpin", 0, 2000), ("vm_pswpout", 0, 1500), ("tcp_out_segs", 1000, 1000),
                                   ("tcp_retrans_segs", 5, 100), ("udp_rcvbuf_errs", 0, 50), ("softnet_time_squeeze", 0, 40)):
            total[key] += (wrong if bad else normal) * 10
        if between(m, 80, 92) and (c - start) % 30:
            continue
        v.append((c, g.FAST_MASTER, fast({k: int(x) for k, x in total.items()} | {"entropy": 40 if bad else 256})))

    for c in range(start, now, 30):
        m = (c - start) / 60
        # --- systemd: failures 10-17, missing units 30-70, slow loop from 20, fast loop 25-60; memory module at 88°C 30-45
        restarts = 7 + int(max(0, min(m, 25) - 20) * 1.5) + int(max(0, min(m, 60) - 25) * 5)
        v.append((c, g.SLOW_MASTER, slow(failed=6 if between(m, 10, 17) else 0, active=80 if between(m, 30, 70) else 100,
                                         restarts=restarts, temps={"spd5118_0_temp1": 88} if between(m, 30, 45) else None)))
        # --- memory
        v.append((c, g.OOM, 3 if m < 40 else 4))
        used = 95 if between(m, 20, 35) else 10
        v.append((c, g.MEMINFO, f"MemTotal: 1000 kB\nSwapTotal:       1000 kB\nSwapFree:         {1000 - used * 10} kB\n"))
        v.append((c, g.PSI, 25 if between(m, 20, 25) else 60 if between(m, 25, 30) else 0))
        # node 0 is permanently at 3.5% (a large virtual machine fills it): no alert expected
        for n in (0, 1):
            pct = 3.5 if n == 0 else 1.5 if between(m, 20, 32) else 0.4 if between(m, 32, 36) else 50
            v.append((c, f'vfs.file.contents["/sys/devices/system/node/node{n}/meminfo"]', node(pct)))
        # --- kernel
        v.append((c, g.BLOCKED, 25 if between(m, 20, 32) else 1))
        v.append((c, g.HUNG, 0 if m < 30 else 2))
        # out-of-tree and unsigned modules only (12288) must stay silent
        v.append((c, g.TAINT, 12288 | (512 if between(m, 20, 60) else 0) | (128 if between(m, 40, 60) else 0)))
        # --- connection tracking
        v.append((c, g.CT_MAX, 1000))
        v.append((c, g.CT_COUNT, 800 if between(m, 20, 27) else 950 if between(m, 27, 31) else 50))
        # --- hardware counters
        if (c - start) % 60 == 0:
            step = m >= 30
            for key, n in ((g.MCE, 1), (g.THR, 15), (g.TRM, 5000)):
                v.append((c, key, irq(key.split("*")[1].split(":")[0], n if step else 0)))
            for f, n in (("ue", 1), ("ce", 15)):
                v.append((c, f'vfs.file.contents["/sys/devices/system/edac/mc/mc0/{f}_count"]', n if step else 0))
            for kind, n in (("fatal", 1), ("nonfatal", 1), ("cor", 150)):
                v.append((c, f'vfs.file.contents["{AER}/aer_rootport_total_err_{kind}"]', n if step else 0))
    return v


def live(second: int) -> list[tuple]:
    """Real time silences, each followed by data again.

    0-160 native items, NVMe sensor and restart counter; 200-270 slow collector; 300-370 everything:
    only "No fast telemetry data" may fire then, the others depend on it.
    The lost NVMe drive also leaves the discovery at once: its alert must sound all the same.
    """
    partial = second < 160
    if 300 <= second < 370:
        return []
    out = [(g.FAST_MASTER, fast({}))]
    if second in (0, 160):
        out.append((TEMP_KEY, sensors("nvme_0_Composite") if partial else sensors()))
    if not 200 <= second < 270:
        out.append((g.SLOW_MASTER, slow(restarts=None if partial else 189, temps={"nvme_0_Composite": None} if partial else None)))
    return out if partial else [*out, (g.OOM, 4)]


# For ../../tools/live_errors.py: host without swap, processor without these interrupt lines.
UNREADABLE = [(g.MEMINFO, "MemTotal: 9 kB\nSwapTotal:       0 kB\nSwapFree:        0 kB\n")] + [(k, "") for k in (g.MCE, g.THR, g.TRM)]
