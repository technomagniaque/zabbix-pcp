"""Scenarios of the added alerts, played by ../../tools/live_test.py. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402
import zpool_samples as z  # noqa: E402

# Only the nodata windows are shortened, with the heartbeat that must stay well below them. Those of the fast and slow data
# must not end before the first values arrive: these two alerts hide others.
MACROS = {"{$LZFS.HEARTBEAT}": "5s", "{$LZFS.NODATA.FAST}": "2m", "{$LZFS.NODATA.SLOW}": "2m", "{$LZFS.NODATA.NATIVE}": "30s",
          "{$LZFS.NODATA.POOL}": "30s", "{$LZFS.NODATA.STATUS}": "20s"}
LIVE_SECONDS = 640
# Also in problem state before the first value, then again when the collection stops.
MAX_PROBLEMS = {"ZFS NAS telemetry: No fast data from agent": 2, "ZFS NAS telemetry: No slow data from agent": 2,
                "ZFS NAS telemetry: Native items have no data": 2, "ZFS NAS telemetry: Detailed pool status stopped arriving": 2,
                "ZFS pool {#POOL}: No longer imported": 2,
                # Two separate scenarios each; the lower alert of the pair must still open only once.
                "ZFS pool: Files are damaged (permanent data errors)": 2, "ZFS pool: No complete scrub for more than {$LZFS.SCRUB.AGE.AVG}, or never": 2}
HOUR, DAY, GB, SIZE = 3600, 86400, 1 << 30, 20 * z.TB
STATE = g.POOL_STATE.replace("{#POOL}", "tank")
SMB = g.SMB_LISTEN
DISCOVERY = {g.POOLS_KEY: json.dumps([{"basename": "state", "dirname": "/proc/spl/kstat/zfs/tank", "pathname": "/proc/spl/kstat/zfs/tank/state"}])}


def fast(clients: int = 2) -> str:
    keys = ("arc_hits", "arc_misses", "l2_hits", "l2_misses", "pool_arc_read_ops", "pool_arc_read_bytes", "pool_arc_write_ops",
            "pool_arc_write_bytes", "pool_direct_read_bytes", "pool_direct_write_bytes", "smb_conns", "app_webui_conns")
    return json.dumps(dict.fromkeys(keys, 0) | {"arc_size_b": 15 * GB, "arc_c_max_b": 30 * GB, "arc_hit_pct": 99.0, "nfs_rdma_conns": clients})


def slow(free: float = 0.6, frag: int = 30) -> str:
    return json.dumps({"pool_size_b": SIZE, "pool_alloc_b": int(SIZE * (1 - free)), "pool_free_b": int(SIZE * free), "pool_frag_pct": frag,
                       "pool_cap_pct": int(100 * (1 - free)), "pool_healthy": 1, "rdma_up": 1, "svc_smb": 1, "svc_nfs": 1, "svc_app": 1})


def status(now: float, free: float = 0.6, scan: dict | None = None, **kw) -> str:
    scan = scan or z.scrub("FINISHED", now - 11 * DAY, now - 10 * DAY)
    return z.answer(scan=scan, used=SIZE * (1 - free), usable=SIZE * free, **kw)


def native(throttle: int = 3, target: int = 20 * GB, available: int = 8 * GB, zed: int = 1, ports: str = "rdma 20049\ntcp 2049", smb: int = 1,
           state: str = "ONLINE") -> list[tuple]:
    return [(g.THROTTLE, throttle), (g.TARGET, target), (g.AVAILABLE, available), (g.ZED, zed), (g.PORTLIST, ports), (SMB, smb), (STATE, state)]


def timeline(now: int) -> list[tuple]:
    """Nine days, one value per hour, for the forecasts and the paused scrub; then three hours in detail."""
    time.sleep(45)  # no detailed status has ever arrived: the "missing" alert fires, which needs 30 to 45s on a new item
    v: list[tuple] = []
    start = now - 180 * 60
    for c in range(start - 9 * DAY, start, HOUR):
        day = (c - start) / DAY
        # 60% free, then the pool fills up from day -7 to half a day ago (down to 1%), then space is freed.
        # The trend of the last 7 days still points down at the end: the estimates must close all the same.
        free = 0.6 - 0.59 * (day + 7) / 6.5 if -7 <= day < -0.5 else 0.6
        scan = z.scrub("SCANNING", c - 2 * DAY, paused=c - DAY) if -3 <= day < -1.5 else None
        v += [(c, g.SLOW_MASTER, slow(free)), (c, g.STATUS, status(c, free, scan)), (c, g.FAST_MASTER, fast())]
        v += [(c, k, x) for k, x in native()]

    for c in range(start, now, 30):
        m = (c - start) / 60

        def during(a: float, b: float) -> bool:
            return a <= m < b

        v.append((c, g.FAST_MASTER, fast(0 if during(100, 115) else 2)))
        v.append((c, g.SLOW_MASTER, slow(frag=60 if during(20, 95) else 30)))
        # minutes 120-160: a small target with free memory, as after a boot, must stay silent
        v += [(c, k, x) for k, x in native(
            throttle=3 if m < 30 else 5,
            target=GB if during(30, 65) or during(120, 160) else 20 * GB, available=-GB if during(30, 65) else 8 * GB,
            zed=0 if during(20, 35) else 1, smb=0 if during(20, 25) else 1,
            ports="tcp 2049" if during(20, 25) else "" if during(40, 45) else "rdma 20049\ntcp 2049",
            state="SUSPENDED" if during(20, 25) else "DEGRADED" if during(30, 35) else "ONLINE")]
        if (c - start) % 60:
            continue
        # --- detailed status, one failure at a time
        disks = {"sda": {"read_errors": (1 if m >= 10 else 0) + (12 if m >= 90 else 0), "checksum_errors": 1 if m >= 12 else 0,
                         "slow_ios": 20 if m >= 10 else 0}}
        kw: dict = {"disks": disks}
        if during(5, 9):
            kw |= {"disks": disks | z.MISSING_DISK, "state": "DEGRADED"}
        if during(20, 25):
            kw["data_errors"] = 2
        if during(28, 32):
            kw["scan"] = z.scrub("FINISHED", c - 11 * DAY, c - 10 * DAY, errors=3)
        if during(35, 45):
            kw["scan"] = z.scrub("FINISHED", c - 42 * DAY, c - (41 if m < 40 else 80) * DAY)
        if during(125, 130):  # the scrub reports errors and damaged files at the same time: one alert, "Files are damaged"
            kw |= {"scan": z.scrub("FINISHED", c - 11 * DAY, c - 10 * DAY, errors=3), "data_errors": 2}
        if during(140, 145):  # never scrubbed: only the higher of the two age alerts
            kw["scan"] = z.scrub("NONE", function="NONE")
        if during(50, 55):
            kw["scan"] = z.scrub("SCANNING", c - 50 * HOUR)
        if during(60, 65):
            kw["scan"] = z.scrub("SCANNING", c - HOUR, function="RESILVER")
        v.append((c, g.STATUS, status(c, **kw)))
    return v


def live(second: int) -> list[tuple]:
    """Each source goes silent in turn, then comes back."""
    now, out = time.time(), []
    disks = {"sda": {"read_errors": 13, "checksum_errors": 1, "slow_ios": 20}}
    if not 20 <= second < 70:
        out.append((g.STATUS, status(now, disks=disks)))
    if not 240 <= second < 400:
        out.append((g.FAST_MASTER, fast()))
    if not 420 <= second < 580:
        out.append((g.SLOW_MASTER, slow()))
    for k, x in native(throttle=5):
        if not (k == STATE and 90 <= second < 150) and not (k != STATE and 170 <= second < 220):
            out.append((k, x))
    return out
