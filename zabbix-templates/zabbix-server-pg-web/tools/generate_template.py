#!/usr/bin/env python3
"""Generate template_zabbix_server_pg_web_zabbix_agent.yaml (Zabbix 7.0+ export).

Deterministic UUIDv4 generation, Zabbix template guidelines compliant:
  - Export version 7.0 (importable on Zabbix 7.0, 7.4 and 8.0)
  - 0 lab-specific names (services and TCP port groups discovered by LLD)
  - 1s / 30s collection via persistent collector (vfs.file.contents, 0 forks/s)
  - History retention controlled by macros (default 60d fast/slow, 1095d trends)
  - Collector health items & triggers (stalled sequence, stale file, DB error)
  - LLD overrides use REGEXP on resolved names (no unexpanded LLD macros)

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import re
import sys
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTPUT = ROOT / "template_zabbix_server_pg_web_zabbix_agent.yaml"

NS = uuid.UUID("7f3c91a4-5e2b-4c8d-9a10-2b4d6e8f1a3c")
EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-2"
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-zabbix-server-pg-web"
T = "Zabbix Server PostgreSQL and Web by Zabbix agent"
GROUP = "Templates/Applications"
MASTER_KEY = 'vfs.file.contents["{$ZBXPG.EXPORTER.FILE}"]'
MTIME_KEY = 'vfs.file.time["{$ZBXPG.EXPORTER.FILE}",modify]'


def uid(seed: str) -> str:
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def pcre_escape(s: str) -> str:
    return re.sub(r"([.^$*+?{}\[\]\\|()])", r"\\\1", s)


def ref(key: str) -> str:
    return f"/{T}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jsonpath(expr: str, discard_on_fail: bool = False) -> dict:
    step: dict = {"type": "JSONPATH", "parameters": [expr]}
    if discard_on_fail:
        step["error_handler"] = "DISCARD_VALUE"
    return step


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code.strip()]}


def js_or_discard(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"}]


def heartbeat(period: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}


def cps() -> dict:
    return {"type": "CHANGE_PER_SECOND"}


def dep(tr: dict) -> dict:
    d = {"name": tr["name"], "expression": tr["expression"]}
    if "recovery_expression" in tr:
        d["recovery_expression"] = tr["recovery_expression"]
    return d


MACROS = [
    ("{$ZBXPG.EXPORTER.FILE}", "/run/zabbix/zabbix-server-extra.json",
     "Path to the atomic JSON file written by zabbix-server-extra-exporter."),
    ("{$ZBXPG.INTERVAL.FAST}", "1s",
     "Polling interval for fast metrics (PostgreSQL counters and TCP sockets)."),
    ("{$ZBXPG.INTERVAL.SLOW}", "30s",
     "Polling interval for file freshness checks."),
    ("{$ZBXPG.HISTORY.FAST}", "60d",
     "History retention period for fast (1s) items."),
    ("{$ZBXPG.HISTORY.SLOW}", "60d",
     "History retention period for slow (30s) and state items."),
    ("{$ZBXPG.TRENDS}", "1095d",
     "Trends retention period (default 3 years)."),
    ("{$ZBXPG.HEARTBEAT}", "1m",
     "Discard-unchanged heartbeat for slow or low-churn items."),
    ("{$ZBXPG.LLD.HEARTBEAT}", "1h",
     "Discard-unchanged heartbeat for discovery rules."),
    ("{$ZBXPG.FILE.MAX_AGE}", "15",
     "Maximum age (seconds) of the exporter JSON file before raising a stale-file trigger."),
    ("{$ZBXPG.NODATA.TIME}", "30s",
     "Period without new exporter sequence increments before raising a stalled-collector trigger."),
    ("{$ZBXPG.PG.CONNS.MAX.WARN}", "80",
     "Warning threshold for total PostgreSQL connections to the monitored database."),
    ("{$ZBXPG.PG.CACHE_HIT.MIN.WARN}", "90",
     "Warning threshold (%) for PostgreSQL buffer cache hit ratio."),
    ("{$ZBXPG.SVC.FILTER.MATCHES}", ".*",
     "Regex of systemd service names to include in discovery."),
    ("{$ZBXPG.SVC.FILTER.NOT_MATCHES}", "CHANGE_IF_NEEDED",
     "Regex of systemd service names to exclude from discovery."),
    ("{$ZBXPG.TCP.FILTER.MATCHES}", ".*",
     "Regex of TCP port group labels to include in discovery."),
    ("{$ZBXPG.TCP.FILTER.NOT_MATCHES}", "CHANGE_IF_NEEDED",
     "Regex of TCP port group labels to exclude from discovery."),
]

JS_CACHE_HIT = """
var d = JSON.parse(value);
if (!d.pg || d.pg.ok !== 1) throw 'pg unavailable';
var hit = Number(d.pg.blks_hit || 0);
var read = Number(d.pg.blks_read || 0);
var tot = hit + read;
return tot > 0 ? (Math.round(10000 * hit / tot) / 100) : 100;
"""

JS_SVC_DISCOVERY = """
var d = JSON.parse(value);
var svcs = d.services || {};
var out = [];
Object.keys(svcs).sort().forEach(function (name) {
  var s = svcs[name] || {};
  out.push({
    '{#ZBXPG.SVC}': name,
    '{#ZBXPG.SVC.CRITICAL}': String(s.critical ? 1 : 0)
  });
});
return JSON.stringify(out);
"""

JS_TCP_DISCOVERY = """
var d = JSON.parse(value);
var tcp = d.tcp || {};
var out = [];
Object.keys(tcp).sort().forEach(function (lbl) {
  var g = tcp[lbl] || {};
  out.push({
    '{#ZBXPG.TCP}': lbl,
    '{#ZBXPG.TCP.PORTS}': String(g.ports || '')
  });
});
return JSON.stringify(out);
"""


def build_template() -> dict:
    # Master items
    i_master = {
        "uuid": uid("item/master"),
        "name": "Zabbix server extra exporter: Get raw JSON",
        "key": MASTER_KEY,
        "delay": "{$ZBXPG.INTERVAL.FAST}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Reads the atomic JSON state written by zabbix-server-extra-exporter via vfs.file.contents (0 forks/s).",
        "tags": tags(("component", "raw")),
    }
    i_mtime = {
        "uuid": uid("item/mtime"),
        "name": "Zabbix server extra exporter: Output file mtime",
        "key": MTIME_KEY,
        "delay": "{$ZBXPG.INTERVAL.SLOW}",
        "history": "{$ZBXPG.HISTORY.SLOW}",
        "trends": "{$ZBXPG.TRENDS}",
        "units": "unixtime",
        "description": "Last modification timestamp of the exporter JSON file; used to detect a stopped or frozen collector.",
        "tags": tags(("component", "health")),
    }

    # nodata() needs an item that keeps its history: on a master item (history 0), Zabbix 8.0 never evaluates it.
    tr_nodata = {
        "uuid": uid("trigger/nodata"),
        "expression": f"nodata({ref('zbxpg.exporter.seq')},{{$ZBXPG.NODATA.TIME}})=1",
        "name": "Zabbix server extra exporter: No data from collector",
        "priority": "HIGH",
        "description": "Zabbix agent has not returned the exporter JSON file within {$ZBXPG.NODATA.TIME}. Check zabbix-agent2 and file permissions.",
        "tags": tags(("scope", "availability")),
    }
    tr_stale = {
        "uuid": uid("trigger/stale"),
        "expression": f"fuzzytime({ref(MTIME_KEY)},{{$ZBXPG.FILE.MAX_AGE}})=0",
        "name": "Zabbix server extra exporter: Output file is stale",
        "opdata": "Last mtime: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The exporter JSON file has not been updated for more than {$ZBXPG.FILE.MAX_AGE} seconds. Check zabbix-server-extra-exporter.service.",
        "dependencies": [dep(tr_nodata)],
        "tags": tags(("scope", "availability")),
    }
    i_mtime["triggers"] = [tr_stale]
    base_deps = [dep(tr_nodata), dep(tr_stale)]

    def dep_item(seed: str, key: str, name: str, desc: str, pre: list[dict], comp: str,
                 fast: bool = True, vt: str = "UNSIGNED", units: str = "",
                 valuemap: str | None = None, triggers: list[dict] | None = None) -> dict:
        it: dict = {
            "uuid": uid("item/" + seed),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "delay": "0",
            "history": "{$ZBXPG.HISTORY.FAST}" if fast else "{$ZBXPG.HISTORY.SLOW}",
            "trends": "0" if vt in ("CHAR", "TEXT") else "{$ZBXPG.TRENDS}",
            "description": desc,
            "preprocessing": pre,
            "master_item": {"key": MASTER_KEY},
            "tags": tags(("component", comp)),
        }
        if vt != "UNSIGNED":
            it["value_type"] = vt
        if units:
            it["units"] = units
        if valuemap:
            it["valuemap"] = {"name": valuemap}
        if triggers:
            it["triggers"] = triggers
        return it

    # Collector health items
    # The first value alone is both the minimum and the maximum: without the older value, the alert opens at every start of the server.
    # Zabbix 7.0 takes no user macro in a time shift, hence the fixed 30s.
    tr_seq_stalled = {
        "uuid": uid("trigger/seq_stalled"),
        "expression": f"min({ref('zbxpg.exporter.seq')},{{$ZBXPG.NODATA.TIME}})=max({ref('zbxpg.exporter.seq')},{{$ZBXPG.NODATA.TIME}})"
                      f" and last({ref('zbxpg.exporter.seq')})=last({ref('zbxpg.exporter.seq')},#1:now-30s)",
        "name": "Zabbix server extra exporter: Collector sequence stalled",
        "opdata": "Seq: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The exporter sequence number did not increment over {$ZBXPG.NODATA.TIME} (30 seconds at least): the collector loop is frozen.",
        "dependencies": base_deps,
        "tags": tags(("scope", "availability")),
    }
    i_seq = dep_item(
        "seq", "zbxpg.exporter.seq", "Zabbix server extra exporter: Sequence",
        "Monotonic counter incremented at each collector tick.",
        [jsonpath("$.seq")], "health", fast=True, triggers=[tr_seq_stalled, tr_nodata],
    )
    i_ver = dep_item(
        "version", "zbxpg.exporter.version", "Zabbix server extra exporter: Version",
        "Version of the running zabbix-server-extra-exporter daemon.",
        [jsonpath("$.exporter_version"), heartbeat("{$ZBXPG.LLD.HEARTBEAT}")],
        "inventory", fast=False, vt="CHAR",
    )

    tr_pg_err = {
        "uuid": uid("trigger/pg_err"),
        "expression": f"last({ref('zbxpg.pg.ok')})=0 and length(last({ref('zbxpg.pg.error')}))>=0",
        "name": "PostgreSQL collector connection failed",
        "opdata": "Error: {ITEM.LASTVALUE2}",
        "priority": "HIGH",
        "description": "The persistent exporter cannot query PostgreSQL. Dependent database metrics are suspended until connectivity recovers.",
        "dependencies": base_deps + [dep(tr_seq_stalled)],
        "tags": tags(("scope", "availability")),
    }
    tr_pg_slow_err = {
        "uuid": uid("trigger/pg_slow_err"),
        "expression": f"last({ref('zbxpg.pg_slow.ok')})=0",
        "name": "PostgreSQL slow stats query failed",
        "priority": "WARNING",
        "description": "The periodic (30s) database size / TimescaleDB query failed. Check permissions on timescaledb_information.chunks.",
        "dependencies": base_deps + [dep(tr_pg_err)],
        "tags": tags(("scope", "availability")),
    }
    i_pg_ok = dep_item(
        "pg_ok", "zbxpg.pg.ok", "PostgreSQL: Collector query status",
        "1 when the fast PostgreSQL poll succeeded, 0 on database error.",
        [jsonpath("$.pg.ok"), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "health", fast=False, valuemap="ZBXPG collector status",
    )
    i_pg_err = dep_item(
        "pg_err", "zbxpg.pg.error", "PostgreSQL: Collector last error",
        "Last PostgreSQL error reported by the collector (empty when healthy).",
        [jsonpath("$.pg.error"), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "health", fast=False, vt="CHAR",
    )
    i_pg_rt = dep_item(
        "pg_rt", "zbxpg.pg.response_time", "PostgreSQL: Collector query time",
        "Execution duration of the fast PostgreSQL stats query.",
        [jsonpath("$.pg.response_time")], "performance", fast=True, vt="FLOAT", units="s",
    )
    i_pg_slow_ok = dep_item(
        "pg_slow_ok", "zbxpg.pg_slow.ok", "PostgreSQL: Slow stats query status",
        "1 when the 30s database size / TimescaleDB poll succeeded, 0 on error.",
        [jsonpath("$.pg_slow.ok"), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "health", fast=False, valuemap="ZBXPG collector status", triggers=[tr_pg_slow_err],
    )

    pg_deps = base_deps + [dep(tr_seq_stalled), dep(tr_pg_err)]

    # Fast PostgreSQL metrics (1s)
    tr_conns = {
        "uuid": uid("trigger/pg_conns_high"),
        "expression": f"min({ref('zbxpg.pg.conns.total')},5m)>{{$ZBXPG.PG.CONNS.MAX.WARN}}",
        "name": "PostgreSQL: Total connections high (over {$ZBXPG.PG.CONNS.MAX.WARN} for 5m)",
        "opdata": "Connections: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Total PostgreSQL connections to the monitored database stayed above {$ZBXPG.PG.CONNS.MAX.WARN} for 5 minutes.",
        "dependencies": pg_deps,
        "tags": tags(("scope", "capacity")),
    }
    i_conns_tot = dep_item(
        "pg_conns_total", "zbxpg.pg.conns.total", "PostgreSQL: Total connections",
        "Total backend connections in pg_stat_activity for the monitored database.",
        [jsonpath("$.pg.conns_total", True)], "database", fast=True, triggers=[tr_conns],
    )
    i_conns_act = dep_item(
        "pg_conns_active", "zbxpg.pg.conns.active", "PostgreSQL: Active queries",
        "Number of backends currently executing a query (state = 'active').",
        [jsonpath("$.pg.conns_active", True)], "database", fast=True,
    )
    i_xcom = dep_item(
        "pg_xact_commit", "zbxpg.pg.xact.commit.rate", "PostgreSQL: Transactions committed/s",
        "Rate of committed transactions per second from pg_stat_database.xact_commit.",
        [jsonpath("$.pg.xact_commit", True), cps()], "database", fast=True, vt="FLOAT", units="tx/s",
    )
    i_xrb = dep_item(
        "pg_xact_rollback", "zbxpg.pg.xact.rollback.rate", "PostgreSQL: Transactions rolled back/s",
        "Rate of rolled-back transactions per second from pg_stat_database.xact_rollback.",
        [jsonpath("$.pg.xact_rollback", True), cps()], "database", fast=True, vt="FLOAT", units="tx/s",
    )
    i_tins = dep_item(
        "pg_tup_inserted", "zbxpg.pg.tup.inserted.rate", "PostgreSQL: Tuples inserted/s",
        "Rate of rows inserted per second from pg_stat_database.tup_inserted.",
        [jsonpath("$.pg.tup_inserted", True), cps()], "database", fast=True, vt="FLOAT", units="rows/s",
    )
    i_tfet = dep_item(
        "pg_tup_fetched", "zbxpg.pg.tup.fetched.rate", "PostgreSQL: Tuples fetched/s",
        "Rate of rows fetched per second from pg_stat_database.tup_fetched.",
        [jsonpath("$.pg.tup_fetched", True), cps()], "database", fast=True, vt="FLOAT", units="rows/s",
    )
    i_tupd = dep_item(
        "pg_tup_updated", "zbxpg.pg.tup.updated.rate", "PostgreSQL: Tuples updated/s",
        "Rate of rows updated per second from pg_stat_database.tup_updated.",
        [jsonpath("$.pg.tup_updated", True), cps()], "database", fast=True, vt="FLOAT", units="rows/s",
    )
    i_tdel = dep_item(
        "pg_tup_deleted", "zbxpg.pg.tup.deleted.rate", "PostgreSQL: Tuples deleted/s",
        "Rate of rows deleted per second from pg_stat_database.tup_deleted.",
        [jsonpath("$.pg.tup_deleted", True), cps()], "database", fast=True, vt="FLOAT", units="rows/s",
    )
    i_bhit = dep_item(
        "pg_blks_hit", "zbxpg.pg.blks.hit.rate", "PostgreSQL: Buffer cache hits/s",
        "Rate of shared buffer cache hits per second from pg_stat_database.blks_hit.",
        [jsonpath("$.pg.blks_hit", True), cps()], "database", fast=True, vt="FLOAT", units="blocks/s",
    )
    i_bread = dep_item(
        "pg_blks_read", "zbxpg.pg.blks.read.rate", "PostgreSQL: Disk blocks read/s",
        "Rate of disk blocks read per second from pg_stat_database.blks_read.",
        [jsonpath("$.pg.blks_read", True), cps()], "database", fast=True, vt="FLOAT", units="blocks/s",
    )
    tr_cache_hit = {
        "uuid": uid("trigger/pg_cache_hit_low"),
        "expression": f"max({ref('zbxpg.pg.cache.hit_ratio')},15m)<{{$ZBXPG.PG.CACHE_HIT.MIN.WARN}}",
        "name": "PostgreSQL: Buffer cache hit ratio low (under {$ZBXPG.PG.CACHE_HIT.MIN.WARN}% for 15m)",
        "opdata": "Hit ratio: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Cumulative PostgreSQL buffer cache hit ratio is below {$ZBXPG.PG.CACHE_HIT.MIN.WARN}%. Consider increasing shared_buffers.",
        "dependencies": pg_deps,
        "tags": tags(("scope", "performance")),
    }
    i_hit_ratio = dep_item(
        "pg_cache_hit_ratio", "zbxpg.pg.cache.hit_ratio", "PostgreSQL: Buffer cache hit ratio",
        "Cumulative buffer cache hit ratio (%) computed from blks_hit / (blks_hit + blks_read).",
        [*js_or_discard(JS_CACHE_HIT), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "database", fast=False, vt="FLOAT", units="%", triggers=[tr_cache_hit],
    )
    i_dlocks = dep_item(
        "pg_deadlocks", "zbxpg.pg.deadlocks.rate", "PostgreSQL: Deadlocks/s",
        "Rate of detected deadlocks per second from pg_stat_database.deadlocks.",
        [jsonpath("$.pg.deadlocks", True), cps()], "database", fast=True, vt="FLOAT",
    )

    # Slow PostgreSQL / TimescaleDB metrics (30s in collector, heartbeat in Zabbix)
    i_dbsize = dep_item(
        "pg_db_size", "zbxpg.pg.db_size", "PostgreSQL: Database size",
        "On-disk size of the monitored database from pg_database_size().",
        [jsonpath("$.pg_slow.db_size_b", True), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "storage", fast=False, units="B",
    )
    i_tsdb_av = dep_item(
        "tsdb_avail", "zbxpg.tsdb.available", "TimescaleDB: Extension installed",
        "1 if the timescaledb extension is installed in the monitored database, 0 otherwise.",
        [jsonpath("$.pg_slow.tsdb_available", True), heartbeat("{$ZBXPG.LLD.HEARTBEAT}")],
        "inventory", fast=False, valuemap="ZBXPG collector status",
    )
    i_tsdb_tot = dep_item(
        "tsdb_chunks_total", "zbxpg.tsdb.chunks.total", "TimescaleDB: Total chunks",
        "Total number of TimescaleDB hypertable chunks (discarded when TimescaleDB is absent).",
        [jsonpath("$.pg_slow.tsdb_chunks_total", True), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "storage", fast=False,
    )
    i_tsdb_comp = dep_item(
        "tsdb_chunks_compressed", "zbxpg.tsdb.chunks.compressed", "TimescaleDB: Compressed chunks",
        "Number of compressed TimescaleDB hypertable chunks (discarded when TimescaleDB is absent).",
        [jsonpath("$.pg_slow.tsdb_chunks_compressed", True), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "storage", fast=False,
    )

    # LLD 1: systemd services
    svc_macro = "{#ZBXPG.SVC}"
    tr_svc_down = {
        "uuid": uid("svc_trigger/down"),
        "expression": f'last({ref(f"zbxpg.svc.active[\"{svc_macro}\"]")})=0 and length(last({ref(f"zbxpg.svc.state[\"{svc_macro}\"]")}))>=0',
        "name": f"Service {svc_macro} is down",
        "opdata": "State: {ITEM.LASTVALUE2}",
        "priority": "WARNING",
        "description": "The monitored systemd unit is no longer active. Critical units (marked with '!' in exporter config) are elevated to HIGH via LLD override.",
        "dependencies": base_deps + [dep(tr_seq_stalled)],
        "tags": tags(("scope", "availability")),
    }
    p_svc_act = {
        "uuid": uid("svc_proto/active"),
        "name": f"Service {svc_macro}: Active",
        "type": "DEPENDENT",
        "key": f'zbxpg.svc.active["{svc_macro}"]',
        "delay": "0",
        "history": "{$ZBXPG.HISTORY.SLOW}",
        "trends": "{$ZBXPG.TRENDS}",
        "description": "1 if systemd reports this unit as active, 0 otherwise.",
        "valuemap": {"name": "ZBXPG service state"},
        "preprocessing": [jsonpath(f"$.services['{svc_macro}'].active", True), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": tags(("component", "health"), ("service", svc_macro)),
    }
    p_svc_st = {
        "uuid": uid("svc_proto/state"),
        "name": f"Service {svc_macro}: Systemd state",
        "type": "DEPENDENT",
        "key": f'zbxpg.svc.state["{svc_macro}"]',
        "delay": "0",
        "history": "{$ZBXPG.HISTORY.SLOW}",
        "trends": "0",
        "value_type": "CHAR",
        "description": "Raw systemd is-active state string (active, inactive, failed, etc.).",
        "preprocessing": [jsonpath(f"$.services['{svc_macro}'].state", True), heartbeat("{$ZBXPG.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": tags(("component", "health"), ("service", svc_macro)),
    }
    rule_svc = {
        "uuid": uid("discovery/services"),
        "name": "Systemd services discovery",
        "type": "DEPENDENT",
        "key": "zbxpg.service.discovery",
        "delay": "0",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": svc_macro, "value": "{$ZBXPG.SVC.FILTER.MATCHES}", "formulaid": "A"},
                {"macro": svc_macro, "value": "{$ZBXPG.SVC.FILTER.NOT_MATCHES}",
                 "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            ],
        },
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers systemd units configured in zabbix-server-extra-exporter.conf.",
        "item_prototypes": sorted([p_svc_act, p_svc_st], key=lambda x: x["key"]),
        "trigger_prototypes": [tr_svc_down],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_SVC_DISCOVERY), heartbeat("{$ZBXPG.LLD.HEARTBEAT}")],
        "overrides": [{
            "name": "Critical service severity",
            "step": "1",
            "filter": {"conditions": [{"macro": "{#ZBXPG.SVC.CRITICAL}", "value": "^1$", "formulaid": "A"}]},
            "operations": [{
                "operationobject": "TRIGGER_PROTOTYPE",
                "operator": "REGEXP",
                "value": r"^Service .+ is down$",
                "severity": "HIGH",
            }],
        }],
    }

    # LLD 2: TCP port groups
    tcp_macro = "{#ZBXPG.TCP}"
    p_tcp_conns = {
        "uuid": uid("tcp_proto/conns"),
        "name": f"TCP [{tcp_macro}] ({{#ZBXPG.TCP.PORTS}}): Active connections",
        "type": "DEPENDENT",
        "key": f'zbxpg.tcp.conns["{tcp_macro}"]',
        "delay": "0",
        "history": "{$ZBXPG.HISTORY.FAST}",
        "trends": "{$ZBXPG.TRENDS}",
        "description": "Count of ESTABLISHED TCP sockets (IPv4 + IPv6) on local ports {#ZBXPG.TCP.PORTS} read from /proc/net/tcp*.",
        "preprocessing": [jsonpath(f"$.tcp['{tcp_macro}'].conns", True)],
        "master_item": {"key": MASTER_KEY},
        "tags": tags(("component", "network"), ("tcp-group", tcp_macro)),
    }
    g_tcp = {
        "uuid": uid("tcp_graph/conns"),
        "name": f"TCP [{tcp_macro}]: Active connections",
        "graph_items": [{"color": "1A7C11", "item": {"host": T, "key": p_tcp_conns["key"]}}],
    }
    rule_tcp = {
        "uuid": uid("discovery/tcp"),
        "name": "TCP port groups discovery",
        "type": "DEPENDENT",
        "key": "zbxpg.tcp.discovery",
        "delay": "0",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": tcp_macro, "value": "{$ZBXPG.TCP.FILTER.MATCHES}", "formulaid": "A"},
                {"macro": tcp_macro, "value": "{$ZBXPG.TCP.FILTER.NOT_MATCHES}",
                 "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            ],
        },
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers TCP port groups configured in zabbix-server-extra-exporter.conf.",
        "item_prototypes": [p_tcp_conns],
        "graph_prototypes": [g_tcp],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_TCP_DISCOVERY), heartbeat("{$ZBXPG.LLD.HEARTBEAT}")],
    }

    # Template graphs
    graphs = [
        {
            "uuid": uid("graph/pg_xact"),
            "name": "PostgreSQL: Transactions/s",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": T, "key": i_xcom["key"]}},
                {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": i_xrb["key"]}},
            ],
        },
        {
            "uuid": uid("graph/pg_tuples"),
            "name": "PostgreSQL: Tuple activity/s",
            "graph_items": [
                {"color": "2774A4", "item": {"host": T, "key": i_tfet["key"]}},
                {"sortorder": "1", "color": "1A7C11", "item": {"host": T, "key": i_tins["key"]}},
                {"sortorder": "2", "color": "A54F10", "item": {"host": T, "key": i_tupd["key"]}},
                {"sortorder": "3", "color": "F63100", "item": {"host": T, "key": i_tdel["key"]}},
            ],
        },
        {
            "uuid": uid("graph/pg_conns"),
            "name": "PostgreSQL: Connections",
            "graph_items": [
                {"color": "2774A4", "item": {"host": T, "key": i_conns_tot["key"]}},
                {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": i_conns_act["key"]}},
            ],
        },
        {
            "uuid": uid("graph/pg_storage"),
            "name": "PostgreSQL / TimescaleDB: Database size",
            "graph_items": [
                {"color": "6C59DC", "item": {"host": T, "key": i_dbsize["key"]}},
            ],
        },
    ]

    dashboard = {
        "uuid": uid("dashboard/overview"),
        "name": "PostgreSQL and Web overview",
        "pages": [{
            "name": "Overview",
            "widgets": [
                {
                    "type": "graph", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[0]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "PGWAA"},
                    ],
                },
                {
                    "type": "graph", "x": "36", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[1]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "PGWAB"},
                    ],
                },
                {
                    "type": "graph", "y": "5", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[2]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "PGWAC"},
                    ],
                },
                {
                    "type": "graphprototype", "x": "36", "y": "5", "width": "36", "height": "5",
                    "fields": [
                        {"type": "INTEGER", "name": "columns", "value": "1"},
                        {"type": "GRAPH_PROTOTYPE", "name": "graphid.0", "value": {"host": T, "name": g_tcp["name"]}},
                        {"type": "STRING", "name": "reference", "value": "PGWAD"},
                    ],
                },
            ],
        }],
    }

    all_items = sorted([
        i_master, i_mtime, i_seq, i_ver, i_pg_ok, i_pg_err, i_pg_rt, i_pg_slow_ok,
        i_conns_tot, i_conns_act, i_xcom, i_xrb, i_tins, i_tfet, i_tupd, i_tdel,
        i_bhit, i_bread, i_hit_ratio, i_dlocks, i_dbsize, i_tsdb_av, i_tsdb_tot, i_tsdb_comp,
    ], key=lambda x: x["key"])

    description = f"""Monitors PostgreSQL, TimescaleDB, configured TCP port groups and systemd services on a Zabbix Server host.
The companion daemon zabbix-server-extra-exporter (files/ in the template repository) maintains a persistent PostgreSQL connection, reads /proc/net/tcp* in pure Python at 1s intervals (0 forks/s), checks database size, TimescaleDB chunks and systemd units every 30s, and writes an atomic JSON file read by Zabbix agent via vfs.file.contents.
Setup: install the exporter (files/install.sh), configure SERVICES and TCP_PORTS in /etc/zabbix-server-extra-exporter.conf, link the template.

Author: {AUTHOR}
Source: {REPO_URL}
License: MIT
Template version: {TEMPLATE_VERSION}"""

    tpl = {
        "uuid": uid("template"),
        "template": T,
        "name": T,
        "description": description,
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": all_items,
        "discovery_rules": [rule_svc, rule_tcp],
        "tags": tags(("class", "software"), ("target", "postgresql"), ("target", "zabbix-server")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "dashboards": [dashboard],
        "valuemaps": [
            {
                "uuid": uid("valuemap/collector_status"),
                "name": "ZBXPG collector status",
                "mappings": [{"value": "0", "newvalue": "Error"}, {"value": "1", "newvalue": "OK"}],
            },
            {
                "uuid": uid("valuemap/service_state"),
                "name": "ZBXPG service state",
                "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Active"}],
            },
        ],
    }

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid("group/" + GROUP), "name": GROUP}],
            "templates": [tpl],
            "triggers": [tr_pg_err],
            "graphs": graphs,
        }
    }


class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str)


def render() -> str:
    return yaml.dump(build_template(), Dumper=_Dumper, sort_keys=False, allow_unicode=True,
                     width=4096, default_flow_style=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--output", type=Path, default=OUTPUT)
    args = ap.parse_args()
    text = render()
    if args.check:
        cur = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
        if cur != text:
            print(f"{args.output} is stale: run tools/generate_template.py", file=sys.stderr)
            return 1
        print(f"{args.output} is up to date")
        return 0
    args.output.write_text(text, encoding="utf-8")
    print(f"written {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
