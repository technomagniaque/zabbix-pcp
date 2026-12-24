#!/usr/bin/env python3
"""Generate template_linux_zfs_nas_zabbix_agent.yaml (Zabbix 7.0+ export).

Deterministic UUIDv4 generation, Zabbix template guidelines compliant:
  - Export version 7.0 (importable on Zabbix 7.0, 7.4 and 8.0)
  - Zero new daemon on the NAS (uses 2 existing UserParameter master items)
  - 0 lab-specific names (generic ZFS pool, RDMA link, SMB/NFS/application metrics)
  - 1s fast / 30s slow collection with DISCARD_UNCHANGED_HEARTBEAT on slow items
  - Macro-controlled history (60d) and trends (1095d) retention
  - Clean triggers with nodata dependencies (max priority HIGH)

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTPUT = ROOT / "template_linux_zfs_nas_zabbix_agent.yaml"

NS = uuid.UUID("3d8e4a12-9b61-4f5c-a723-8c1e5b0f94d2")
EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-2"
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-linux-zfs-nas"
T = "Linux ZFS Storage and File Services by Zabbix agent"
GROUP = "Templates/Operating systems"
MASTER_FAST = "nas.telemetry[fast]"
MASTER_SLOW = "nas.telemetry[slow]"
# nodata() needs an item that keeps its history: on a master item (history 0), Zabbix 8.0 never evaluates it.
ALIVE_FAST = "zfs.arc.size"
ALIVE_SLOW = "zfs.pool.size"


def uid(seed: str) -> str:
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def ref(key: str) -> str:
    return f"/{T}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jsonpath(expr: str) -> dict:
    return {"type": "JSONPATH", "parameters": [expr]}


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
    ("{$LZFS.INTERVAL.FAST}", "1s",
     "Polling interval for fast ZFS ARC, pool I/O and active connection counters."),
    ("{$LZFS.INTERVAL.SLOW}", "30s",
     "Polling interval for slow ZFS pool capacity/health, RDMA link and service states."),
    ("{$LZFS.HISTORY.FAST}", "60d",
     "History retention period for fast (1s) items."),
    ("{$LZFS.HISTORY.SLOW}", "60d",
     "History retention period for slow (30s) items."),
    ("{$LZFS.TRENDS}", "1095d",
     "Trends retention period (default 3 years)."),
    ("{$LZFS.HEARTBEAT}", "1m",
     "Discard-unchanged heartbeat period for slow (30s) items."),
    ("{$LZFS.NODATA.FAST}", "30s",
     "Period without fast telemetry before raising a nodata trigger."),
    ("{$LZFS.NODATA.SLOW}", "3m",
     "Period without slow telemetry before raising a nodata trigger."),
    ("{$LZFS.POOL.CAP.WARN}", "80",
     "Warning threshold (%) for ZFS pool capacity used."),
    ("{$LZFS.POOL.CAP.CRIT}", "90",
     "High threshold (%) for ZFS pool capacity used."),
    ("{$LZFS.ARC.HIT.MIN.WARN}", "80",
     "Warning threshold (%) for ZFS ARC hit ratio over 15 minutes."),
]


def build_template() -> dict:
    # Master items (UserParameter nas.telemetry[fast] and nas.telemetry[slow])
    tr_nodata_fast = {
        "uuid": uid("trigger/nodata_fast"),
        "expression": f"nodata({ref(ALIVE_FAST)},{{$LZFS.NODATA.FAST}})=1",
        "name": "ZFS NAS telemetry: No fast data from agent",
        "priority": "HIGH",
        "description": "Zabbix agent has not returned fast ZFS/file-service telemetry within {$LZFS.NODATA.FAST}. Check zabbix-agent2 and /usr/local/bin/nas-telemetry.sh.",
        "tags": tags(("scope", "availability")),
    }
    tr_nodata_slow = {
        "uuid": uid("trigger/nodata_slow"),
        "expression": f"nodata({ref(ALIVE_SLOW)},{{$LZFS.NODATA.SLOW}})=1",
        "name": "ZFS NAS telemetry: No slow data from agent",
        "priority": "WARNING",
        "description": "Zabbix agent has not returned slow ZFS pool/service telemetry within {$LZFS.NODATA.SLOW}. Check zabbix-agent2, zpool permissions and /usr/local/bin/nas-telemetry.sh.",
        "tags": tags(("scope", "availability")),
    }

    i_master_fast = {
        "uuid": uid("item/master_fast"),
        "name": "ZFS NAS telemetry: Get fast JSON",
        "key": MASTER_FAST,
        "delay": "{$LZFS.INTERVAL.FAST}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Collects fast (1s) ZFS ARC/L2ARC stats, pool I/O counters and active SMB/NFS-RDMA/WebUI connections via UserParameter nas.telemetry[fast].",
        "tags": tags(("component", "raw")),
    }
    i_master_slow = {
        "uuid": uid("item/master_slow"),
        "name": "ZFS NAS telemetry: Get slow JSON",
        "key": MASTER_SLOW,
        "delay": "{$LZFS.INTERVAL.SLOW}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Collects slow (30s) ZFS pool capacity/health, RDMA link state and systemd service states via UserParameter nas.telemetry[slow].",
        "tags": tags(("component", "raw")),
    }

    def dep_item(
        seed: str,
        key: str,
        name: str,
        desc: str,
        pre: list[dict],
        comp: str,
        fast: bool = True,
        vt: str = "UNSIGNED",
        units: str = "",
        valuemap: str | None = None,
        triggers: list[dict] | None = None,
    ) -> dict:
        steps = list(pre)
        if not fast:
            steps.append(heartbeat("{$LZFS.HEARTBEAT}"))
        it: dict = {
            "uuid": uid("item/" + seed),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "delay": "0",
            "history": "{$LZFS.HISTORY.FAST}" if fast else "{$LZFS.HISTORY.SLOW}",
            "trends": "{$LZFS.TRENDS}",
            "description": desc,
            "preprocessing": steps,
            "master_item": {"key": MASTER_FAST if fast else MASTER_SLOW},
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

    # --- Fast dependent items (16) ---
    # ZFS ARC & L2ARC (7)
    i_arc_size = dep_item(
        "arc_size", "zfs.arc.size", "ZFS ARC: Size",
        "Current memory consumed by the ZFS Adaptive Replacement Cache (ARC) from /proc/spl/kstat/zfs/arcstats.",
        [jsonpath("$.arc_size_b")], "memory", fast=True, units="B", triggers=[tr_nodata_fast],
    )
    i_arc_cmax = dep_item(
        "arc_c_max", "zfs.arc.c_max", "ZFS ARC: Target max size",
        "Maximum target size (c_max) of the ZFS ARC from /proc/spl/kstat/zfs/arcstats.",
        [jsonpath("$.arc_c_max_b")], "memory", fast=True, units="B",
    )
    i_arc_hits = dep_item(
        "arc_hits", "zfs.arc.hits.rate", "ZFS ARC: Hits/s",
        "Rate of ZFS ARC cache hits per second.",
        [jsonpath("$.arc_hits"), cps()], "memory", fast=True, vt="FLOAT", units="hits/s",
    )
    i_arc_misses = dep_item(
        "arc_misses", "zfs.arc.misses.rate", "ZFS ARC: Misses/s",
        "Rate of ZFS ARC cache misses per second.",
        [jsonpath("$.arc_misses"), cps()], "memory", fast=True, vt="FLOAT", units="misses/s",
    )
    tr_arc_hit_low = {
        "uuid": uid("trigger/arc_hit_low"),
        "expression": f"max({ref('zfs.arc.hit_pct')},15m)<{{$LZFS.ARC.HIT.MIN.WARN}}",
        "name": "ZFS ARC hit ratio is low (under {$LZFS.ARC.HIT.MIN.WARN}% for 15m)",
        "opdata": "Hit ratio: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Cumulative ZFS ARC hit ratio stayed below {$LZFS.ARC.HIT.MIN.WARN}% for 15 minutes. Check memory pressure or workload cacheability.",
        "dependencies": [dep(tr_nodata_fast)],
        "tags": tags(("scope", "performance")),
    }
    i_arc_hit_pct = dep_item(
        "arc_hit_pct", "zfs.arc.hit_pct", "ZFS ARC: Hit ratio",
        "Cumulative ZFS ARC hit ratio (%) computed from hits / (hits + misses).",
        [jsonpath("$.arc_hit_pct")], "memory", fast=True, vt="FLOAT", units="%",
        triggers=[tr_arc_hit_low],
    )
    i_l2_hits = dep_item(
        "l2_hits", "zfs.l2arc.hits.rate", "ZFS L2ARC: Hits/s",
        "Rate of ZFS L2ARC cache hits per second.",
        [jsonpath("$.l2_hits"), cps()], "memory", fast=True, vt="FLOAT", units="hits/s",
    )
    i_l2_misses = dep_item(
        "l2_misses", "zfs.l2arc.misses.rate", "ZFS L2ARC: Misses/s",
        "Rate of ZFS L2ARC cache misses per second.",
        [jsonpath("$.l2_misses"), cps()], "memory", fast=True, vt="FLOAT", units="misses/s",
    )

    # ZFS pool I/O (6)
    i_pool_arc_r_ops = dep_item(
        "pool_arc_read_ops", "zfs.pool.arc_read_ops.rate", "ZFS pool: ARC read ops/s",
        "Rate of ARC-served read operations per second on the configured ZFS pool.",
        [jsonpath("$.pool_arc_read_ops"), cps()], "storage", fast=True, vt="FLOAT", units="ops/s",
    )
    i_pool_arc_r_bps = dep_item(
        "pool_arc_read_bps", "zfs.pool.arc_read_bps", "ZFS pool: ARC read throughput",
        "ARC-served read throughput in bytes per second on the configured ZFS pool.",
        [jsonpath("$.pool_arc_read_bytes"), cps()], "storage", fast=True, vt="FLOAT", units="Bps",
    )
    i_pool_arc_w_ops = dep_item(
        "pool_arc_write_ops", "zfs.pool.arc_write_ops.rate", "ZFS pool: ARC write ops/s",
        "Rate of ARC-served write operations per second on the configured ZFS pool.",
        [jsonpath("$.pool_arc_write_ops"), cps()], "storage", fast=True, vt="FLOAT", units="ops/s",
    )
    i_pool_arc_w_bps = dep_item(
        "pool_arc_write_bps", "zfs.pool.arc_write_bps", "ZFS pool: ARC write throughput",
        "ARC-served write throughput in bytes per second on the configured ZFS pool.",
        [jsonpath("$.pool_arc_write_bytes"), cps()], "storage", fast=True, vt="FLOAT", units="Bps",
    )
    i_pool_dir_r_bps = dep_item(
        "pool_direct_read_bps", "zfs.pool.direct_read_bps", "ZFS pool: Direct read throughput",
        "Direct (non-ARC) read throughput in bytes per second on the configured ZFS pool.",
        [jsonpath("$.pool_direct_read_bytes"), cps()], "storage", fast=True, vt="FLOAT", units="Bps",
    )
    i_pool_dir_w_bps = dep_item(
        "pool_direct_write_bps", "zfs.pool.direct_write_bps", "ZFS pool: Direct write throughput",
        "Direct (non-ARC) write throughput in bytes per second on the configured ZFS pool.",
        [jsonpath("$.pool_direct_write_bytes"), cps()], "storage", fast=True, vt="FLOAT", units="Bps",
    )

    # Active connections (3)
    i_smb_conns = dep_item(
        "smb_conns", "nas.smb.conns", "NAS SMB: Active TCP connections",
        "Number of established TCP connections on the configured SMB port (default 445).",
        [jsonpath("$.smb_conns")], "network", fast=True,
    )
    i_app_conns = dep_item(
        "app_webui_conns", "nas.app.webui.conns", "NAS application WebUI: Active TCP connections",
        "Number of established TCP connections on the configured application WebUI port (default 8080).",
        [jsonpath("$.app_webui_conns")], "network", fast=True,
    )
    i_nfs_rdma_conns = dep_item(
        "nfs_rdma_conns", "nas.nfs.rdma.conns", "NAS NFS/RDMA: Active connections",
        "Number of connected rpcrdma CM sessions on the configured NFS/RDMA port (default 20049).",
        [jsonpath("$.nfs_rdma_conns")], "network", fast=True,
    )

    # --- Slow dependent items (10, all with DISCARD_UNCHANGED_HEARTBEAT) ---
    i_pool_size = dep_item(
        "pool_size", "zfs.pool.size", "ZFS pool: Total size",
        "Total physical size of the configured ZFS pool reported by zpool list.",
        [jsonpath("$.pool_size_b")], "storage", fast=False, units="B", triggers=[tr_nodata_slow],
    )
    i_pool_alloc = dep_item(
        "pool_alloc", "zfs.pool.alloc", "ZFS pool: Allocated space",
        "Allocated space on the configured ZFS pool reported by zpool list.",
        [jsonpath("$.pool_alloc_b")], "storage", fast=False, units="B",
    )
    i_pool_free = dep_item(
        "pool_free", "zfs.pool.free", "ZFS pool: Free space",
        "Free space remaining on the configured ZFS pool reported by zpool list.",
        [jsonpath("$.pool_free_b")], "storage", fast=False, units="B",
    )
    i_pool_frag = dep_item(
        "pool_frag", "zfs.pool.frag_pct", "ZFS pool: Fragmentation",
        "Free-space fragmentation percentage of the configured ZFS pool.",
        [jsonpath("$.pool_frag_pct")], "storage", fast=False, units="%",
    )

    tr_pool_cap_crit = {
        "uuid": uid("trigger/pool_cap_crit"),
        "expression": f"last({ref('zfs.pool.cap_pct')})>={{$LZFS.POOL.CAP.CRIT}}",
        "name": "ZFS pool capacity is critically high (over {$LZFS.POOL.CAP.CRIT}%)",
        "opdata": "Used: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "ZFS pool space usage reached or exceeded {$LZFS.POOL.CAP.CRIT}%. Free space promptly to prevent severe copy-on-write fragmentation and write stalls.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "capacity")),
    }
    tr_pool_cap_warn = {
        "uuid": uid("trigger/pool_cap_warn"),
        "expression": f"last({ref('zfs.pool.cap_pct')})>={{$LZFS.POOL.CAP.WARN}}",
        "name": "ZFS pool capacity is high (over {$LZFS.POOL.CAP.WARN}%)",
        "opdata": "Used: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "ZFS pool space usage reached or exceeded {$LZFS.POOL.CAP.WARN}%. Plan capacity expansion or snapshot pruning.",
        "dependencies": [dep(tr_nodata_slow), dep(tr_pool_cap_crit)],
        "tags": tags(("scope", "capacity")),
    }
    i_pool_cap = dep_item(
        "pool_cap", "zfs.pool.cap_pct", "ZFS pool: Capacity used",
        "Used capacity percentage of the configured ZFS pool reported by zpool list.",
        [jsonpath("$.pool_cap_pct")], "storage", fast=False, units="%",
        triggers=[tr_pool_cap_crit, tr_pool_cap_warn],
    )

    tr_pool_health = {
        "uuid": uid("trigger/pool_health"),
        "expression": f"last({ref('zfs.pool.healthy')})=0",
        "name": "ZFS pool is not ONLINE",
        "opdata": "Status: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The configured ZFS pool is no longer in ONLINE state (DEGRADED, FAULTED, OFFLINE or missing). Inspect zpool status immediately.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    i_pool_healthy = dep_item(
        "pool_healthy", "zfs.pool.healthy", "ZFS pool: Health status",
        "1 when the configured ZFS pool health is ONLINE, 0 otherwise.",
        [jsonpath("$.pool_healthy")], "storage", fast=False,
        valuemap="LZFS pool health", triggers=[tr_pool_health],
    )

    tr_rdma_down = {
        "uuid": uid("trigger/rdma_down"),
        "expression": f"last({ref('nas.rdma.up')})=0",
        "name": "RDMA port link is down",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The configured RDMA port under /sys/class/infiniband/ is not ACTIVE. Check physical link, transceiver and RDMA kernel modules.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    i_rdma_up = dep_item(
        "rdma_up", "nas.rdma.up", "NAS RDMA: Port active state",
        "1 when the configured InfiniBand/iWARP/RoCE port state is ACTIVE, 0 otherwise.",
        [jsonpath("$.rdma_up")], "network", fast=False,
        valuemap="LZFS link state", triggers=[tr_rdma_down],
    )

    tr_svc_smb = {
        "uuid": uid("trigger/svc_smb"),
        "expression": f"last({ref('nas.svc.smb')})=0",
        "name": "SMB file service is down",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The configured SMB systemd unit (SMB_UNIT in /etc/default/zabbix-telemetry) is not active.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    i_svc_smb = dep_item(
        "svc_smb", "nas.svc.smb", "NAS service: SMB active",
        "1 when the configured SMB systemd unit is active, 0 otherwise.",
        [jsonpath("$.svc_smb")], "health", fast=False,
        valuemap="LZFS service state", triggers=[tr_svc_smb],
    )

    tr_svc_nfs = {
        "uuid": uid("trigger/svc_nfs"),
        "expression": f"last({ref('nas.svc.nfs')})=0",
        "name": "NFS file service is down",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The configured NFS systemd unit (NFS_UNIT in /etc/default/zabbix-telemetry) is not active.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    i_svc_nfs = dep_item(
        "svc_nfs", "nas.svc.nfs", "NAS service: NFS active",
        "1 when the configured NFS systemd unit is active, 0 otherwise.",
        [jsonpath("$.svc_nfs")], "health", fast=False,
        valuemap="LZFS service state", triggers=[tr_svc_nfs],
    )

    tr_svc_app = {
        "uuid": uid("trigger/svc_app"),
        "expression": f"last({ref('nas.svc.app')})=0",
        "name": "File application service is down",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "The configured file application systemd unit (APP_UNIT in /etc/default/zabbix-telemetry) is not active.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    i_svc_app = dep_item(
        "svc_app", "nas.svc.app", "NAS service: Application active",
        "1 when the configured file application systemd unit is active, 0 otherwise.",
        [jsonpath("$.svc_app")], "health", fast=False,
        valuemap="LZFS service state", triggers=[tr_svc_app],
    )

    # Graphs (3)
    graphs = [
        {
            "uuid": uid("graph/arc_size"),
            "name": "ZFS ARC: Size vs target max",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": T, "key": i_arc_size["key"]}},
                {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": i_arc_cmax["key"]}},
            ],
        },
        {
            "uuid": uid("graph/pool_throughput"),
            "name": "ZFS pool: ARC and direct throughput",
            "graph_items": [
                {"color": "2774A4", "item": {"host": T, "key": i_pool_arc_r_bps["key"]}},
                {"sortorder": "1", "color": "1A7C11", "item": {"host": T, "key": i_pool_arc_w_bps["key"]}},
                {"sortorder": "2", "color": "A54F10", "item": {"host": T, "key": i_pool_dir_r_bps["key"]}},
                {"sortorder": "3", "color": "F63100", "item": {"host": T, "key": i_pool_dir_w_bps["key"]}},
            ],
        },
        {
            "uuid": uid("graph/nas_conns"),
            "name": "NAS file services: Active connections",
            "graph_items": [
                {"color": "2774A4", "item": {"host": T, "key": i_smb_conns["key"]}},
                {"sortorder": "1", "color": "1A7C11", "item": {"host": T, "key": i_nfs_rdma_conns["key"]}},
                {"sortorder": "2", "color": "6C59DC", "item": {"host": T, "key": i_app_conns["key"]}},
            ],
        },
    ]

    dashboard = {
        "uuid": uid("dashboard/overview"),
        "name": "ZFS Storage and File Services overview",
        "pages": [{
            "name": "Overview",
            "widgets": [
                {
                    "type": "graph", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[0]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LZFAA"},
                    ],
                },
                {
                    "type": "graph", "x": "36", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[1]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LZFAB"},
                    ],
                },
                {
                    "type": "graph", "y": "5", "width": "72", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": T, "name": graphs[2]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LZFAC"},
                    ],
                },
            ],
        }],
    }

    all_items = sorted([
        i_master_fast, i_master_slow,
        i_arc_size, i_arc_cmax, i_arc_hits, i_arc_misses, i_arc_hit_pct,
        i_l2_hits, i_l2_misses,
        i_pool_arc_r_ops, i_pool_arc_r_bps, i_pool_arc_w_ops, i_pool_arc_w_bps,
        i_pool_dir_r_bps, i_pool_dir_w_bps,
        i_smb_conns, i_app_conns, i_nfs_rdma_conns,
        i_pool_size, i_pool_alloc, i_pool_free, i_pool_frag, i_pool_cap, i_pool_healthy,
        i_rdma_up, i_svc_smb, i_svc_nfs, i_svc_app,
    ], key=lambda x: x["key"])

    description = f"""Monitors Linux ZFS storage (ARC, L2ARC, pool capacity, fragmentation, health and I/O throughput), RDMA link state, active SMB / NFS-RDMA / application WebUI connections and file service systemd units without adding any background daemon on the NAS.
Uses two lightweight UserParameter master items (nas.telemetry[fast] at 1s and nas.telemetry[slow] at 30s) backed by a portable POSIX sh + awk collector configured via /etc/default/zabbix-telemetry.
Setup: install files/nas-telemetry.sh to /usr/local/bin/nas-telemetry.sh, copy files/20-nas-telemetry.conf to /etc/zabbix/zabbix_agent2.d/, configure /etc/default/zabbix-telemetry from files/zabbix-telemetry.default.example, restart zabbix-agent2 and link the template.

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
        "tags": tags(("class", "os"), ("target", "linux"), ("target", "zfs")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "dashboards": [dashboard],
        "valuemaps": [
            {
                "uuid": uid("valuemap/pool_health"),
                "name": "LZFS pool health",
                "mappings": [
                    {"value": "0", "newvalue": "Degraded / Faulted"},
                    {"value": "1", "newvalue": "Online"},
                ],
            },
            {
                "uuid": uid("valuemap/link_state"),
                "name": "LZFS link state",
                "mappings": [
                    {"value": "0", "newvalue": "Down"},
                    {"value": "1", "newvalue": "Active"},
                ],
            },
            {
                "uuid": uid("valuemap/service_state"),
                "name": "LZFS service state",
                "mappings": [
                    {"value": "0", "newvalue": "Down"},
                    {"value": "1", "newvalue": "Active"},
                ],
            },
        ],
    }

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid("group/" + GROUP), "name": GROUP}],
            "templates": [tpl],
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
    return yaml.dump(
        build_template(),
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=4096,
        default_flow_style=False,
    )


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
