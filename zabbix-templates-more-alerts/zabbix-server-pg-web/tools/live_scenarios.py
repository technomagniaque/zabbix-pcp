"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MTIME = 'vfs.file.time["{$ZBXPG.EXPORTER.FILE}",modify]'
# Only the nodata windows are shortened, with the heartbeat that must stay well below them. The age of the file means nothing here.
MACROS = {"{$ZBXPG.HEARTBEAT}": "5s", "{$ZBXPG.LLD.HEARTBEAT}": "5s", "{$ZBXPG.NODATA.TIME}": "2m", "{$ZBXPG.NODATA.SERVER}": "30s",
          "{$ZBXPG.NODATA.HEALTH}": "30s", "{$ZBXPG.FILE.MAX_AGE}": "100d", "{$ZBXPG.CERT.HOST}": "zabbix.example.com"}
LIVE_SECONDS = 400
# Also in problem state before the first value, then again when the collection stops.
MAX_PROBLEMS = {"Zabbix server extra exporter: No data from collector": 2, "Zabbix server: No internal statistics for {$ZBXPG.NODATA.SERVER}": 2,
                "Zabbix server extra exporter: PostgreSQL health is not monitored (old exporter)": 3,
                "Zabbix server: Has been restarted": 2}  # once alone, once at the start of the restart loop
HOUR, DAY, GB = 3600, 86400, 1 << 30
DISK = 300 * GB
LIVE_BOOT = time.time() - DAY
seq = 0


def stats(c: float, boot: float, values: float, config: float = 20, trend: float = 10, index: float = 2, history: float = 0.1, mode: int = 0,
          items: int = 20000, unsupported: int = 5, preproc: int = 0, syncer: float = 5) -> str:
    """Answer of zabbix.stats, reduced to what the template reads."""
    def busy(v: float) -> dict:
        return {"busy": {"avg": v, "max": v, "min": v}, "idle": {"avg": 100 - v}, "count": 1}
    return json.dumps({"response": "success", "data": {
        "boottime": int(boot), "uptime": int(c - boot), "items": items, "items_unsupported": unsupported, "preprocessing_queue": preproc,
        "vcache": {"buffer": {"pused": 5}, "cache": {"requests": 9, "hits": 8, "misses": 1, "mode": mode}},
        "rcache": {"pused": config}, "wcache": {"values": {"all": int(values)}, "history": {"pused": history}, "index": {"pused": index}, "trend": {"pused": trend}},
        "process": {"history syncer": busy(syncer), "poller": busy(1), "housekeeper": busy(100)}}})


def exporter(c: float, health: dict | None = None, tsdb: dict | None = None, restarts: int = 0, result: str = "success",
             success: float | None = None, deadlocks: int = 0, extended: bool = True, pg_ok: int = 1) -> str:
    global seq
    seq += 1
    doc = {"schema": 1, "exporter_version": "1.1.0", "seq": seq, "ts": int(c), "db_name": "zabbix",
           "pg": dict.fromkeys(("xact_commit", "xact_rollback", "tup_inserted", "tup_fetched", "tup_updated", "tup_deleted", "blks_read"), 0)
           | {"ok": pg_ok, "error": "", "response_time": 0.01, "conns_total": 40, "conns_active": 1, "blks_hit": 100, "deadlocks": deadlocks},
           "pg_slow": {"ok": 1, "error": "", "ts": int(c), "db_size_b": 60 * GB, "tsdb_available": 1, "tsdb_chunks_total": 9, "tsdb_chunks_compressed": 8},
           "tcp": {"http": {"ports": "80,443", "conns": 1}}, "services": {"nginx": {"active": 1, "state": "active", "critical": 1}}}
    if extended:
        doc["services"]["nginx"]["restarts"] = restarts
        doc["health"] = {"ok": 1, "error": "", "postmaster_start": int(c - 30 * DAY), "crash_time": 0, "conns_pct": 40, "xid_pct": 3.4,
                         "xact_s": 0, "idle_xact_s": 0, "lock_waiters": 0, "lock_wait_s": 0} | (health or {})
        doc["tsdb"] = {"jobs_failed": 0, "jobs_failed_names": "", "jobs_late_s": 0, "compress_lag_s": 14000, "retention_lag_s": 0} | (tsdb or {})
        doc["jobs"] = {"zabbix-backup": {"max_age": 26 * HOUR, "result": result, "last_success": int(success or c - HOUR)}}
    return json.dumps(doc)


def others(c: float, free: float = 0.6, web: str = 'name="password"', cert_days: float = 60, late: int = 8) -> list[tuple]:
    return [(g.FREE, int(DISK * free)), (g.PFREE, 100 * free), (g.WEB, web), (MTIME, int(c)), (g.QUEUE, json.dumps({"response": "success", "queue": late})),
            (g.CERT, json.dumps({"x509": {"not_after": {"timestamp": int(c + cert_days * DAY)}}, "result": {"value": "valid"}}))]


# This value is newer than the timeline: "discard unchanged" would drop every later value equal to it. "pg.ok" never changes
# in the timeline and an alert reads it, so it starts at 0 here.
DISCOVERY = {g.MASTER: exporter(time.time(), pg_ok=0)}


def timeline(now: int) -> list[tuple]:
    """Nine days, one value per hour, for the forecasts (and one long interruption); then four hours in detail."""
    v: list[tuple] = []
    start = now - 240 * 60
    boot, values = start - 40 * DAY, 0.0
    for c in range(start - 9 * DAY, start, HOUR):
        day, values = (c - start) / DAY, values + 500 * HOUR
        # Caches fill up from day -7.5 to day -5.5, then are enlarged; the disk from day -7 to day -4, then space is freed.
        ramp = (day + 7.5) / 2 if -7.5 <= day < -5.5 else 0
        free = 0.6 - 0.59 * (day + 7) / 3 if -7 <= day < -4 else 0.6
        v += [(c, g.STATS, stats(c, boot, values, config=20 + 75 * ramp, trend=10 + 85 * ramp, index=2 + 90 * ramp)), (c, g.MASTER, exporter(c))]
        v += [(c, k, x) for k, x in others(c, free, web="0" if day < -8.9 else 'name="password"')]

    for c in range(start, now, 60):
        m = (c - start) // 60

        def during(a: float, b: float) -> bool:
            return a <= m < b

        boot = {75: c, 160: c, 163: c, 166: c}.get(m, boot)
        # One hour separates the first value from the last hourly one.
        values += 500 * HOUR if not m else (10 if during(120, 146) else 500) * 60
        v.append((c, g.STATS, stats(
            c, boot, values, history=60 if during(60, 70) else 0.1, mode=1 if during(60, 75) else 0, items=23000 if during(100, 110) else 20000,
            unsupported=200 if during(100, 110) else 5, preproc=90000 if during(60, 75) else 0, syncer=97 if during(60, 80) else 5)))
        v += [(c, k, x) for k, x in others(
            c, web="0" if during(90, 97) else 'name="password"', cert_days=15 if during(20, 25) else 3 if during(30, 35) else 60,
            late=500 if during(60, 75) else 8)]
        health: dict = {}
        if during(20, 28):
            health["crash_time"] = start + 20 * 60 - 10
        if m >= 40:
            health["postmaster_start"] = start + 40 * 60
        if during(60, 65):
            health |= {"conns_pct": 95, "lock_wait_s": 400}
        if during(70, 73):
            health["idle_xact_s"] = 2000
        if during(80, 83):
            health["xact_s"] = 8000
        if during(90, 96):
            health["xid_pct"] = 50 if m < 93 else 80
        if during(150, 175):
            health |= {"ok": 0, "error": "canceling statement due to statement timeout"}
        tsdb: dict = {}
        if during(110, 125):
            tsdb = {"jobs_failed": 1, "jobs_failed_names": "policy_compression history"}
        if during(130, 135):
            tsdb["jobs_late_s"] = 4000
        if during(140, 145):
            tsdb |= {"compress_lag_s": 200000, "retention_lag_s": 300000}
        v.append((c, g.MASTER, exporter(c, health, tsdb, restarts=6 if m >= 165 else 0, result="exit-code" if during(170, 175) else "success",
                                        success=c - 40 * HOUR if during(180, 185) else None, deadlocks=1 if m >= 100 else 0)))
    return v


def live(second: int) -> list[tuple]:
    """Each source goes silent in turn, then comes back."""
    now, out = time.time(), []
    if not 90 <= second < 150:
        out.append((g.STATS, stats(now, LIVE_BOOT, 9e9 + 500 * second)))
    if not 170 <= second < 330:
        out.append((g.MASTER, exporter(now, {"postmaster_start": int(now - DAY)}, restarts=6, deadlocks=1, extended=not 20 <= second < 70)))
    return out + others(now)


# For ../../tools/live_errors.py: PostgreSQL does not answer the exporter.
UNREADABLE = [(g.MASTER, exporter(time.time(), pg_ok=0))]
