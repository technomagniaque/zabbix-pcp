#!/usr/bin/env python3
"""Deterministic generator for template_linux_zfs_pcp_agent2.yaml (Zabbix 7.0/7.4/8.0).

Uses the generic native Go Zabbix Agent 2 PCP plugin (zabbix-agent2-plugin-pcp):
  - pcp.fetch[zfs-fast]  (1s master item, single atomic pmFetchHighRes via Unix socket)
  - pcp.fetch[zfs-slow]  (30s master item)
  - pcp.discovery[...]   (LLD for NUMA nodes, ZFS pools, SMART disks)
  - pcp.pmda.list        (LLD for all active/future PCP PMDAs)
Zero Trapper, zero Python pcp2zabbix, zero custom /etc/pcp/derived files.
"""
from __future__ import annotations

import argparse
import re
import pathlib
import sys
import uuid
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "template_linux_zfs_pcp_agent2.yaml"
NS = uuid.UUID("8f5c41d0-9b34-4a2e-9c12-77a9e61b3402")

TEMPLATE_NAME = "Linux ZFS and Storage PCP Telemetry by Zabbix agent 2"
GROUP_NAME = "Templates/Operating systems"
FAST_MASTER_KEY = "pcp.fetch[zfs-fast]"
SLOW_MASTER_KEY = "pcp.fetch[zfs-slow]"


def make_uuid(seed: str) -> str:
    if seed == "group:" + GROUP_NAME:
        return "dc579cd7a1a34222933f24f52a68bcd8"
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40  # version 4
    b[8] = (b[8] & 0x3F) | 0x80  # variant RFC 4122
    return bytes(b).hex()


def jsonpath_step(path: str, discard_missing: bool = True) -> dict:
    step: dict = {"type": "JSONPATH", "parameters": [path]}
    if discard_missing:
        step["error_handler"] = "DISCARD_VALUE"
    return step


def js_step(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code.strip()]}


def mult_step(factor: str) -> dict:
    return {"type": "MULTIPLIER", "parameters": [factor]}


def dep_item(
    key: str,
    name: str,
    master_key: str,
    preproc: list[dict],
    *,
    value_type: str = "FLOAT",
    units: str = "",
    history: str = "{$PCPZFS.HISTORY.FAST}",
    trends: str = "{$PCPZFS.TRENDS}",
    tags: list[tuple[str, str]] | None = None,
    description: str = "",
    triggers: list[dict] | None = None,
) -> dict:
    item: dict = {
        "uuid": make_uuid(f"item:{key}"),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "delay": "0",
        "history": history,
        "trends": trends if value_type in ("FLOAT", "UNSIGNED") else "0",
        "value_type": value_type,
        "master_item": {"key": master_key},
        "preprocessing": preproc,
    }
    if units:
        item["units"] = units
    if description:
        item["description"] = description
    if tags:
        item["tags"] = [{"tag": k, "value": v} for k, v in tags]
    if triggers:
        item["triggers"] = triggers
    return item


def item_trigger(
    seed: str,
    name: str,
    expression: str,
    priority: str,
    description: str,
    *,
    recovery_expression: str = "",
    opdata: str = "",
    manual_close: bool = False,
) -> dict:
    tr: dict = {
        "uuid": make_uuid(f"trigger:{seed}"),
        "expression": expression,
        "name": name,
        "priority": priority,
        "description": description,
    }
    if recovery_expression:
        tr["recovery_mode"] = "RECOVERY_EXPRESSION"
        tr["recovery_expression"] = recovery_expression
    if opdata:
        tr["opdata"] = opdata
    if manual_close:
        tr["manual_close"] = "YES"
    return tr


def build_template() -> dict:
    fast_master = {
        "uuid": make_uuid(f"item:{FAST_MASTER_KEY}"),
        "name": "PCP: Get fast metrics snapshot",
        "type": "ZABBIX_PASSIVE",
        "key": FAST_MASTER_KEY,
        "delay": "{$PCPZFS.INTERVAL.FAST}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Master item polling zabbix-agent2-plugin-pcp (profile zfs-fast) in a single atomic pmFetchHighRes call.",
        "tags": [{"tag": "component", "value": "raw"}, {"tag": "collector", "value": "pcp"}],
    }
    slow_master = {
        "uuid": make_uuid(f"item:{SLOW_MASTER_KEY}"),
        "name": "PCP: Get slow metrics snapshot",
        "type": "ZABBIX_PASSIVE",
        "key": SLOW_MASTER_KEY,
        "delay": "{$PCPZFS.INTERVAL.SLOW}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Master item polling zabbix-agent2-plugin-pcp (profile zfs-slow) for ZFS ARC/dbuf, slab, zswap, SMART, and PMDA status.",
        "tags": [{"tag": "component", "value": "raw"}, {"tag": "collector", "value": "pcp"}],
    }

    items: list[dict] = [fast_master, slow_master]

    # Collector health items
    items.append(dep_item(
        "pcp.collector.pmcd.ok",
        "PCP: pmcd connection status",
        FAST_MASTER_KEY,
        [jsonpath_step("$.pmcd_ok", discard_missing=False)],
        value_type="UNSIGNED",
        history="{$PCPZFS.HISTORY.FAST}",
        tags=[("component", "collector"), ("collector", "pcp")],
        description="1 when zabbix-agent2-plugin-pcp successfully fetched metrics from pmcd, 0 otherwise.",
        triggers=[
            item_trigger(
                "pmcd_down",
                "PCP collector cannot reach pmcd",
                f"max(/{TEMPLATE_NAME}/pcp.collector.pmcd.ok,{{$PCPZFS.NODATA.FAST}})=0",
                "HIGH",
                "The native Zabbix Agent 2 PCP plugin failed to fetch metrics from pmcd.",
                opdata="Status: {ITEM.LASTVALUE1}",
            ),
            item_trigger(
                "pmcd_nodata",
                "PCP fast collector: no data received",
                f"nodata(/{TEMPLATE_NAME}/pcp.collector.pmcd.ok,{{$PCPZFS.NODATA.FAST}})=1",
                "HIGH",
                "No PCP telemetry received from zabbix-agent2-plugin-pcp within {$PCPZFS.NODATA.FAST}.",
            ),
        ],
    ))
    items.append(dep_item(
        "pcp.collector.pmcd.error",
        "PCP: pmcd last error message",
        FAST_MASTER_KEY,
        [jsonpath_step("$.pmcd_error", discard_missing=False), {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["1h"]}],
        value_type="CHAR",
        history="{$PCPZFS.HISTORY.SLOW}",
        trends="0",
        tags=[("component", "collector"), ("collector", "pcp")],
        description="Last libpcp error reported by zabbix-agent2-plugin-pcp (empty when healthy).",
    ))
    items.append(dep_item(
        "pcp.collector.fetch_ms",
        "PCP: Fast pmFetch duration",
        FAST_MASTER_KEY,
        [jsonpath_step("$.fetch_ms", discard_missing=False)],
        value_type="FLOAT",
        units="ms",
        history="{$PCPZFS.HISTORY.FAST}",
        tags=[("component", "collector"), ("collector", "pcp")],
        description="End-to-end duration of a single atomic pmFetchHighRes call.",
    ))

    # Fast kernel / TCP / ZFS / NFS / RPC metrics (1s)
    fast_specs = [
        ("pcp.kernel.all.runnable", "PCP (1s): Kernel runnable tasks", "kernel.all.runnable", "", "cpu", 1),
        ("pcp.kernel.all.blocked", "PCP (1s): Kernel blocked tasks", "kernel.all.blocked", "", "cpu", 1),
        ("pcp.kernel.all.pswitch", "PCP (1s): Context switches/s", "kernel.all.pswitch", "/s", "cpu", 1),
        ("pcp.kernel.all.sysfork", "PCP (1s): Process forks/s", "kernel.all.sysfork", "/s", "cpu", 1),
        ("pcp.linux.pcp.mem.dirty_bytes", "PCP (1s): Dirty memory pages", "mem.util.dirty", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.writeback_bytes", "PCP (1s): Writeback memory pages", "mem.util.writeback", "B", "memory", 1024),
        ("pcp.network.tcp.listenoverflows", "PCP (1s): TCP listen overflows/s", "network.tcp.listenoverflows", "/s", "network", 1),
        ("pcp.network.tcp.listendrops", "PCP (1s): TCP listen drops/s", "network.tcp.listendrops", "/s", "network", 1),
        ("pcp.network.tcpconn.established", "PCP (1s): TCP established connections", "network.tcpconn.established", "", "network", 1),
        ("pcp.network.tcpconn.time_wait", "PCP (1s): TCP TIME_WAIT connections", "network.tcpconn.time_wait", "", "network", 1),
        ("pcp.network.tcpconn.close_wait", "PCP (1s): TCP CLOSE_WAIT connections", "network.tcpconn.close_wait", "", "network", 1),
        ("pcp.zfs.zil.commit.count", "PCP ZFS (1s): ZIL commits/s", "zfs.zil.commit.count", "/s", "zfs", 1),
        ("pcp.zfs.zil.itx.copied_bytes", "PCP ZFS (1s): ZIL itx copied bytes", "zfs.zil.itx.copied_bytes", "B", "zfs", 1),
        ("pcp.zfs.zfetch.hits", "PCP ZFS (1s): zfetch hits/s", "zfs.zfetch.hits", "/s", "zfs", 1),
        ("pcp.zfs.zfetch.misses", "PCP ZFS (1s): zfetch misses/s", "zfs.zfetch.misses", "/s", "zfs", 1),
        ("pcp.zfs.arc.memory.throttle_count", "PCP ZFS (1s): ARC memory throttle/s", "zfs.arc.memory.throttle_count", "/s", "zfs", 1),
        ("pcp.zfs.arc.deleted", "PCP ZFS (1s): ARC deleted/s", "zfs.arc.deleted", "/s", "zfs", 1),
        ("pcp.nfs4.server.calls", "PCP NFS (1s): NFSv4 server calls/s", "nfs4.server.calls", "/s", "nfs", 1),
        ("pcp.rpc.server.rpccnt", "PCP RPC (1s): Server RPC calls/s", "rpc.server.rpccnt", "/s", "nfs", 1),
        ("pcp.rpc.server.rpcerr", "PCP RPC (1s): Server RPC errors/s", "rpc.server.rpcerr", "/s", "nfs", 1),
        ("pcp.rpc.server.io_read", "PCP NFS (1s): Server read throughput", "rpc.server.io_read", "B/s", "nfs", 1),
        ("pcp.rpc.server.io_write", "PCP NFS (1s): Server write throughput", "rpc.server.io_write", "B/s", "nfs", 1),
        ("pcp.rpc.server.th_fullcnt", "PCP NFS (1s): Server threads all busy/s", "rpc.server.th_fullcnt", "/s", "nfs", 1),
        ("pcp.rpc.server.fh_stale", "PCP NFS (1s): Stale file handles/s", "rpc.server.fh_stale", "/s", "nfs", 1),
        ("pcp.rpc.server.rchits", "PCP RPC (1s): Reply cache hits/s", "rpc.server.rchits", "/s", "nfs", 1),
        ("pcp.rpc.server.rcmisses", "PCP RPC (1s): Reply cache misses/s", "rpc.server.rcmisses", "/s", "nfs", 1),
    ]
    for key, name, metric, units, comp, mult in fast_specs:
        pre = [jsonpath_step(f"$.metrics['{metric}']")]
        if mult != 1:
            pre.append(mult_step(str(mult)))
        triggers = None
        if key == "pcp.network.tcp.listendrops":
            triggers = [item_trigger(
                "tcp_listendrops",
                "PCP: TCP listen drops detected",
                f"min(/{TEMPLATE_NAME}/{key},30s)>{{$PCPZFS.TCP.LISTENDROPS.MAX.WARN}}",
                "WARNING",
                "TCP listen queue drops sustained for 30s.",
                opdata="Drops/s: {ITEM.LASTVALUE1}",
            )]
        elif key == "pcp.zfs.arc.memory.throttle_count":
            triggers = [item_trigger(
                "zfs_arc_throttle",
                "PCP ZFS: ARC memory throttling active",
                f"min(/{TEMPLATE_NAME}/{key},30s)>{{$PCPZFS.ZFS.THROTTLE.MAX.WARN}}",
                "WARNING",
                "ZFS ARC memory allocator is throttling allocations due to memory pressure.",
                opdata="Throttle/s: {ITEM.LASTVALUE1}",
            )]
        elif key == "pcp.rpc.server.th_fullcnt":
            triggers = [item_trigger(
                "nfs_threads_full",
                "PCP NFS: All NFS server threads busy",
                f"min(/{TEMPLATE_NAME}/{key},30s)>0",
                "WARNING",
                "All nfsd server threads were saturated for 30s; increase nfsd thread count.",
                opdata="Full events/s: {ITEM.LASTVALUE1}",
            )]
        items.append(dep_item(
            key, name, FAST_MASTER_KEY, pre,
            units=units, history="{$PCPZFS.HISTORY.FAST}",
            tags=[("component", comp), ("collector", "pcp")],
            triggers=triggers,
        ))

    # Key NFSv4 per-operation rates from nfs4.server.reqs instance map
    for op, label in (
        ("read", "READ"),
        ("write", "WRITE"),
        ("commit", "COMMIT"),
        ("getattr", "GETATTR"),
        ("lookup", "LOOKUP"),
        ("open", "OPEN"),
    ):
        items.append(dep_item(
            f"pcp.nfs4.server.reqs.{op}",
            f"PCP NFS (1s): NFSv4 {label} ops/s",
            FAST_MASTER_KEY,
            [jsonpath_step(f"$.metrics['nfs4.server.reqs']['{op}']")],
            units="/s",
            history="{$PCPZFS.HISTORY.FAST}",
            tags=[("component", "nfs"), ("collector", "pcp")],
        ))

    # Fast derived ratio in JS: zfetch_hit_pct
    items.append(dep_item(
        "pcp.zfs.pcp.zfetch_hit_pct",
        "PCP ZFS (1s): Prefetch hit ratio",
        FAST_MASTER_KEY,
        [js_step(
            "var m = JSON.parse(value).metrics || {};"
            "var h = Number(m['zfs.zfetch.hits'] || 0);"
            "var ms = Number(m['zfs.zfetch.misses'] || 0);"
            "return (h + ms) > 0 ? Math.round((100.0 * h / (h + ms)) * 1000) / 1000 : 0;"
        )],
        units="%",
        history="{$PCPZFS.HISTORY.FAST}",
        tags=[("component", "zfs"), ("collector", "pcp")],
    ))

    # Slow memory / VFS / ZFS / Zswap metrics (30s)
    slow_specs = [
        ("pcp.linux.pcp.mem.slab_bytes", "PCP (30s): Kernel slab memory", "mem.util.slab", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.slab_reclaimable_bytes", "PCP (30s): Kernel slab reclaimable", "mem.util.slabReclaimable", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.slab_unreclaimable_bytes", "PCP (30s): Kernel slab unreclaimable", "mem.util.slabUnreclaimable", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.pagetables_bytes", "PCP (30s): Kernel PageTables", "mem.util.pageTables", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.anon_bytes", "PCP (30s): Anonymous memory pages", "mem.util.anonpages", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.shmem_bytes", "PCP (30s): Shared memory (shmem)", "mem.util.shmem", "B", "memory", 1024),
        ("pcp.linux.pcp.mem.corrupthardware_bytes", "PCP (30s): Hardware corrupted memory", "mem.util.corrupthardware", "B", "memory", 1024),
        ("pcp.linux.pcp.oom_kill_total", "PCP (30s): Kernel OOM kills (total)", "mem.vmstat.oom_kill", "", "memory", 1),
        ("pcp.mem.vmstat.allocstall_normal", "PCP (30s): Direct alloc stalls/s", "mem.vmstat.allocstall_normal", "/s", "memory", 1),
        ("pcp.mem.vmstat.pgscan_kswapd", "PCP (30s): kswapd pgscan/s", "mem.vmstat.pgscan_kswapd", "/s", "memory", 1),
        ("pcp.mem.vmstat.pgsteal_kswapd", "PCP (30s): kswapd pgsteal/s", "mem.vmstat.pgsteal_kswapd", "/s", "memory", 1),
        ("pcp.vfs.inodes.count", "PCP (30s): VFS open inodes", "vfs.inodes.count", "", "vfs", 1),
        ("pcp.vfs.dentry.count", "PCP (30s): VFS dentry cache", "vfs.dentry.count", "", "vfs", 1),
        ("pcp.zfs.arc.c", "PCP ZFS (30s): ARC target c", "zfs.arc.c", "B", "zfs", 1),
        ("pcp.zfs.arc.p", "PCP ZFS (30s): ARC MRU target p", "zfs.arc.p", "B", "zfs", 1),
        ("pcp.zfs.arc.overhead_size", "PCP ZFS (30s): ARC overhead size", "zfs.arc.overhead_size", "B", "zfs", 1),
        ("pcp.zfs.pcp.dbuf.cache_count", "PCP ZFS (30s): dbuf cache entries", "zfs.dbuf.cache.count", "", "zfs", 1),
        ("pcp.zfs.dbuf.cache.size_bytes", "PCP ZFS (30s): dbuf cache size", "zfs.dbuf.cache.size_bytes", "B", "zfs", 1),
        ("pcp.zfs.abd.scatter.data_size", "PCP ZFS (30s): ABD scatter data size", "zfs.abd.scatter.data_size", "B", "zfs", 1),
        ("pcp.zswap.stored_pages", "PCP Zswap (30s): Stored pages rate/s", "zswap.stored_pages", "/s", "zswap", 1),
        ("pcp.zswap.pool_total_size", "PCP Zswap (30s): Pool total size", "zswap.pool_total_size", "B", "zswap", 1),
        ("pcp.zswap.pool_limit_hit", "PCP Zswap (30s): Pool limit hits/s", "zswap.pool_limit_hit", "/s", "zswap", 1),
        ("pcp.zswap.reject_reclaim_fail", "PCP Zswap (30s): Reject reclaim fail/s", "zswap.reject_reclaim_fail", "/s", "zswap", 1),
        ("pcp.zswap.reject_alloc_fail", "PCP Zswap (30s): Reject alloc fail/s", "zswap.reject_alloc_fail", "/s", "zswap", 1),
        ("pcp.rpc.server.th_cnt", "PCP NFS (30s): Server threads configured", "rpc.server.th_cnt", "", "nfs", 1),
        ("pcp.rpc.server.rpcbadfmt", "PCP RPC (30s): Server bad format errors/s", "rpc.server.rpcbadfmt", "/s", "nfs", 1),
        ("pcp.rpc.server.rpcbadauth", "PCP RPC (30s): Server bad auth errors/s", "rpc.server.rpcbadauth", "/s", "nfs", 1),
        ("pcp.rpc.server.rpcbadclnt", "PCP RPC (30s): Server bad client errors/s", "rpc.server.rpcbadclnt", "/s", "nfs", 1),
    ]
    for key, name, metric, units, comp, mult in slow_specs:
        pre = [jsonpath_step(f"$.metrics['{metric}']")]
        if mult != 1:
            pre.append(mult_step(str(mult)))
        triggers = None
        if key == "pcp.linux.pcp.mem.corrupthardware_bytes":
            triggers = [item_trigger(
                "hw_corrupt_mem",
                "PCP: Hardware corrupted memory detected (ECC uncorrectable)",
                f"last(/{TEMPLATE_NAME}/{key})>0",
                "DISASTER",
                "Kernel reported hardware-corrupted RAM pages (HardwareCorrupted > 0).",
                opdata="Corrupted: {ITEM.LASTVALUE1}",
                manual_close=True,
            )]
        elif key == "pcp.linux.pcp.oom_kill_total":
            triggers = [item_trigger(
                "oom_kill_increase",
                "PCP: Kernel OOM killer triggered",
                f"change(/{TEMPLATE_NAME}/{key})>0",
                "HIGH",
                "The Linux OOM killer terminated one or more processes.",
                opdata="Total OOM kills: {ITEM.LASTVALUE1}",
                manual_close=True,
            )]
        items.append(dep_item(
            key, name, SLOW_MASTER_KEY, pre,
            units=units, history="{$PCPZFS.HISTORY.SLOW}",
            tags=[("component", comp), ("collector", "pcp")],
            triggers=triggers,
        ))

    # Slow derived ratios in JS: slab_pct, arc_mru_pct, arc_mfu_pct
    items.append(dep_item(
        "pcp.linux.pcp.mem.slab_pct",
        "PCP (30s): Kernel slab share of RAM",
        SLOW_MASTER_KEY,
        [js_step(
            "var m = JSON.parse(value).metrics || {};"
            "var slab = Number(m['mem.util.slab'] || 0);"
            "var phys = Number(m['hinv.physmem'] || 0);"
            "return phys > 0 ? Math.round((100.0 * (slab / 1024.0) / phys) * 1000) / 1000 : 0;"
        )],
        units="%",
        history="{$PCPZFS.HISTORY.SLOW}",
        tags=[("component", "memory"), ("collector", "pcp")],
    ))
    items.append(dep_item(
        "pcp.zfs.pcp.arc_mru_pct",
        "PCP ZFS (30s): ARC MRU share",
        SLOW_MASTER_KEY,
        [js_step(
            "var m = JSON.parse(value).metrics || {};"
            "var sz = Number(m['zfs.arc.size'] || 0);"
            "var mru = Number(m['zfs.arc.mru.size'] || 0);"
            "return sz > 0 ? Math.round((100.0 * mru / sz) * 1000) / 1000 : 0;"
        )],
        units="%",
        history="{$PCPZFS.HISTORY.SLOW}",
        tags=[("component", "zfs"), ("collector", "pcp")],
    ))
    items.append(dep_item(
        "pcp.zfs.pcp.arc_mfu_pct",
        "PCP ZFS (30s): ARC MFU share",
        SLOW_MASTER_KEY,
        [js_step(
            "var m = JSON.parse(value).metrics || {};"
            "var sz = Number(m['zfs.arc.size'] || 0);"
            "var mfu = Number(m['zfs.arc.mfu.size'] || 0);"
            "return sz > 0 ? Math.round((100.0 * mfu / sz) * 1000) / 1000 : 0;"
        )],
        units="%",
        history="{$PCPZFS.HISTORY.SLOW}",
        tags=[("component", "zfs"), ("collector", "pcp")],
    ))

    # --- Discovery rules (all native Zabbix Agent 2 plugin keys) ---
    lld_numa = {
        "uuid": make_uuid("lld:numa"),
        "name": "PCP NUMA nodes discovery",
        "type": "ZABBIX_PASSIVE",
        "key": "pcp.discovery[kernel.pernode.cpu.user]",
        "delay": "{$PCPZFS.LLD.INTERVAL}",
        "lifetime": "7d",
        "description": "Discovers NUMA nodes exposed by PCP pmdalinux.",
        "item_prototypes": [
            {
                "uuid": make_uuid("proto:numa.cpu.user"),
                "name": "PCP NUMA (1s): CPU user ms/s ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.kernel.pernode.cpu.user[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "ms/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['kernel.pernode.cpu.user']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "numa"}, {"tag": "numa_node", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:numa.cpu.sys"),
                "name": "PCP NUMA (1s): CPU sys ms/s ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.kernel.pernode.cpu.sys[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "ms/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['kernel.pernode.cpu.sys']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "numa"}, {"tag": "numa_node", "value": "{#PCP.INST}"}],
            },
        ],
    }

    lld_pools = {
        "uuid": make_uuid("lld:pools"),
        "name": "PCP ZFS pools discovery",
        "type": "ZABBIX_PASSIVE",
        "key": "pcp.discovery[zfs.pool.state]",
        "delay": "{$PCPZFS.LLD.INTERVAL}",
        "lifetime": "7d",
        "description": "Discovers ZFS pools exposed by PCP pmdazfs.",
        "item_prototypes": [
            {
                "uuid": make_uuid("proto:pool.rcnt"),
                "name": "PCP ZFS (1s): Pool read IOPS ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pool.rcnt[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['zfs.pool.rcnt']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.wcnt"),
                "name": "PCP ZFS (1s): Pool write IOPS ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pool.wcnt[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['zfs.pool.wcnt']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.nread"),
                "name": "PCP ZFS (1s): Pool read throughput ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pool.nread[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "B/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['zfs.pool.nread']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.nwritten"),
                "name": "PCP ZFS (1s): Pool write throughput ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pool.nwritten[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "B/s",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['zfs.pool.nwritten']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.read_await_ms"),
                "name": "PCP ZFS (1s): Pool read await ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pcp.pool.read_await_ms[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "ms",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [js_step(
                    "var m = JSON.parse(value).metrics || {};"
                    "var p = '{#PCP.INST}';"
                    "var c = Number((m['zfs.pool.rcnt'] || {})[p] || 0);"
                    "var t = Number((m['zfs.pool.rtime'] || {})[p] || 0);"
                    "return c > 0 ? Math.round(((t / 1000000.0) / c) * 1000) / 1000 : 0;"
                )],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.write_await_ms"),
                "name": "PCP ZFS (1s): Pool write await ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pcp.pool.write_await_ms[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.FAST}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "FLOAT",
                "units": "ms",
                "master_item": {"key": FAST_MASTER_KEY},
                "preprocessing": [js_step(
                    "var m = JSON.parse(value).metrics || {};"
                    "var p = '{#PCP.INST}';"
                    "var c = Number((m['zfs.pool.wcnt'] || {})[p] || 0);"
                    "var t = Number((m['zfs.pool.wtime'] || {})[p] || 0);"
                    "return c > 0 ? Math.round(((t / 1000000.0) / c) * 1000) / 1000 : 0;"
                )],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
            },
            {
                "uuid": make_uuid("proto:pool.state"),
                "name": "PCP ZFS (30s): Pool state ({#PCP.INST})",
                "type": "DEPENDENT",
                "key": "pcp.zfs.pool.state[{#PCP.INST}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.SLOW}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "UNSIGNED",
                "master_item": {"key": SLOW_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['zfs.pool.state']['{#PCP.INST}']")],
                "tags": [{"tag": "component", "value": "zfs"}, {"tag": "zfs_pool", "value": "{#PCP.INST}"}],
                "trigger_prototypes": [
                    {
                        "uuid": make_uuid("trigproto:pool.state"),
                        "expression": f"last(/{TEMPLATE_NAME}/pcp.zfs.pool.state[{{#PCP.INST}}])<>{{$PCPZFS.ZFS.POOL.STATE.OK}}",
                        "name": "PCP ZFS: Pool {#PCP.INST} is not ONLINE",
                        "priority": "HIGH",
                        "description": "ZFS pool {#PCP.INST} state differs from expected ONLINE code ({$PCPZFS.ZFS.POOL.STATE.OK}).",
                        "opdata": "State: {ITEM.LASTVALUE1}",
                    }
                ],
            },
        ],
    }

    smart_protos = [
        ("temperature_celsius.raw", "Temperature", "°C", "FLOAT", [
            {
                "uuid": make_uuid("trigproto:smart.temp"),
                "expression": f"min(/{TEMPLATE_NAME}/pcp.smart.attributes.temperature_celsius.raw[{{#PCP.INST}}],5m)>{{$PCPZFS.SMART.TEMP.MAX.WARN}}",
                "name": "PCP SMART: High disk temperature on {#PCP.INST}",
                "priority": "WARNING",
                "description": "SMART disk {#PCP.INST} temperature exceeded {$PCPZFS.SMART.TEMP.MAX.WARN} C for 5 minutes.",
                "opdata": "Temp: {ITEM.LASTVALUE1}",
            }
        ]),
        ("reallocated_sector_count.raw", "Reallocated sectors", "", "UNSIGNED", [
            {
                "uuid": make_uuid("trigproto:smart.realloc"),
                "expression": f"last(/{TEMPLATE_NAME}/pcp.smart.attributes.reallocated_sector_count.raw[{{#PCP.INST}}])>{{$PCPZFS.SMART.REALLOC.MAX.CRIT}}",
                "name": "PCP SMART: Reallocated sectors on {#PCP.INST}",
                "priority": "HIGH",
                "description": "SMART disk {#PCP.INST} reports reallocated sectors.",
                "opdata": "Sectors: {ITEM.LASTVALUE1}",
            }
        ]),
        ("current_pending_sector.raw", "Current pending sectors", "", "UNSIGNED", [
            {
                "uuid": make_uuid("trigproto:smart.pending"),
                "expression": f"last(/{TEMPLATE_NAME}/pcp.smart.attributes.current_pending_sector.raw[{{#PCP.INST}}])>{{$PCPZFS.SMART.PENDING.MAX.CRIT}}",
                "name": "PCP SMART: Pending sectors on {#PCP.INST}",
                "priority": "HIGH",
                "description": "SMART disk {#PCP.INST} reports unstable pending sectors.",
                "opdata": "Pending: {ITEM.LASTVALUE1}",
            }
        ]),
        ("offline_uncorrectable.raw", "Offline uncorrectable", "", "UNSIGNED", [
            {
                "uuid": make_uuid("trigproto:smart.offline"),
                "expression": f"last(/{TEMPLATE_NAME}/pcp.smart.attributes.offline_uncorrectable.raw[{{#PCP.INST}}])>{{$PCPZFS.SMART.OFFLINE.MAX.CRIT}}",
                "name": "PCP SMART: Offline uncorrectable sectors on {#PCP.INST}",
                "priority": "DISASTER",
                "description": "SMART disk {#PCP.INST} reports offline uncorrectable sectors.",
                "opdata": "Uncorrectable: {ITEM.LASTVALUE1}",
            }
        ]),
        ("udma_crc_error_count.raw", "UDMA CRC errors", "", "UNSIGNED", [
            {
                "uuid": make_uuid("trigproto:smart.crc"),
                "expression": f"change(/{TEMPLATE_NAME}/pcp.smart.attributes.udma_crc_error_count.raw[{{#PCP.INST}}])>{{$PCPZFS.SMART.CRC.MAX.WARN}}",
                "name": "PCP SMART: UDMA CRC errors increasing on {#PCP.INST}",
                "priority": "WARNING",
                "description": "SMART UDMA CRC error count increased on {#PCP.INST} (check SATA/SAS cable or backplane).",
                "opdata": "CRC errors: {ITEM.LASTVALUE1}",
                "manual_close": "YES",
            }
        ]),
        ("power_on_hours.raw", "Power-on hours", "h", "UNSIGNED", None),
        ("power_cycle_count.raw", "Power cycle count", "", "UNSIGNED", None),
    ]
    lld_smart = {
        "uuid": make_uuid("lld:smart"),
        "name": "PCP SATA/SAS SMART disks discovery",
        "type": "ZABBIX_PASSIVE",
        "key": "pcp.discovery[smart.attributes.temperature_celsius.raw]",
        "delay": "{$PCPZFS.LLD.INTERVAL}",
        "lifetime": "7d",
        "description": "Discovers SATA/SAS disks exposed by PCP pmdasmart.",
        "item_prototypes": [],
    }
    for attr, label, units, vtype, tprotos in smart_protos:
        proto: dict = {
            "uuid": make_uuid(f"proto:smart.{attr}"),
            "name": f"PCP SMART (30s): {label} ({{#PCP.INST}})",
            "type": "DEPENDENT",
            "key": f"pcp.smart.attributes.{attr}[{{#PCP.INST}}]",
            "delay": "0",
            "history": "{$PCPZFS.HISTORY.SLOW}",
            "trends": "{$PCPZFS.TRENDS}",
            "value_type": vtype,
            "master_item": {"key": SLOW_MASTER_KEY},
            "preprocessing": [jsonpath_step(f"$.metrics['smart.attributes.{attr}']['{{#PCP.INST}}']")],
            "tags": [{"tag": "component", "value": "smart"}, {"tag": "disk", "value": "{#PCP.INST}"}],
        }
        if units:
            proto["units"] = units
        if tprotos:
            proto["trigger_prototypes"] = tprotos
        lld_smart["item_prototypes"].append(proto)

    # Generic PMDA health LLD (present and future PMDAs!)
    lld_pmdas = {
        "uuid": make_uuid("lld:pmdas"),
        "name": "PCP PMDAs discovery",
        "type": "ZABBIX_PASSIVE",
        "key": "pcp.pmda.list",
        "delay": "{$PCPZFS.LLD.INTERVAL}",
        "lifetime": "7d",
        "description": "Discovers all active PCP PMDAs (present and future) from pmcd.agent.status.",
        "item_prototypes": [
            {
                "uuid": make_uuid("proto:pmda.status"),
                "name": "PCP PMDA (30s): Agent status ({#PMDA.NAME})",
                "type": "DEPENDENT",
                "key": "pcp.pmda.status[{#PMDA.NAME}]",
                "delay": "0",
                "history": "{$PCPZFS.HISTORY.SLOW}",
                "trends": "{$PCPZFS.TRENDS}",
                "value_type": "UNSIGNED",
                "master_item": {"key": SLOW_MASTER_KEY},
                "preprocessing": [jsonpath_step("$.metrics['pmcd.agent.status']['{#PMDA.NAME}']")],
                "tags": [{"tag": "component", "value": "pmda"}, {"tag": "pmda", "value": "{#PMDA.NAME}"}],
                "trigger_prototypes": [
                    {
                        "uuid": make_uuid("trigproto:pmda.status"),
                        "expression": f"last(/{TEMPLATE_NAME}/pcp.pmda.status[{{#PMDA.NAME}}])<>0",
                        "name": "PCP PMDA {#PMDA.NAME} is not healthy",
                        "priority": "WARNING",
                        "description": "PCP PMDA {#PMDA.NAME} reported non-zero pmcd.agent.status.",
                        "opdata": "Status: {ITEM.LASTVALUE1}",
                    }
                ],
            }
        ],
    }

    macros = [
        ("{$PCPZFS.INTERVAL.FAST}", "1s", "Polling interval for fast PCP metrics."),
        ("{$PCPZFS.INTERVAL.SLOW}", "30s", "Polling interval for slow PCP metrics."),
        ("{$PCPZFS.LLD.INTERVAL}", "1h", "Discovery interval for NUMA, ZFS pools, SMART disks and PMDAs."),
        ("{$PCPZFS.HISTORY.FAST}", "60d", "History retention for fast (1s) items."),
        ("{$PCPZFS.HISTORY.SLOW}", "60d", "History retention for slow (30s) items."),
        ("{$PCPZFS.TRENDS}", "1095d", "Trends retention (3 years)."),
        ("{$PCPZFS.NODATA.FAST}", "60s", "Nodata/failure window for pmcd fast collector."),
        ("{$PCPZFS.TCP.LISTENDROPS.MAX.WARN}", "1", "Warning threshold for TCP listen drops/s."),
        ("{$PCPZFS.ZFS.THROTTLE.MAX.WARN}", "0", "Warning threshold for ZFS ARC memory throttle/s."),
        ("{$PCPZFS.ZFS.POOL.STATE.OK}", "1", "Expected pmdazfs zfs.pool.state code for ONLINE (1 on Linux ZFS)."),
        ("{$PCPZFS.SMART.TEMP.MAX.WARN}", "50", "Warning threshold for SATA/SAS disk temperature (C)."),
        ("{$PCPZFS.SMART.PENDING.MAX.CRIT}", "0", "High threshold for SMART current pending sectors."),
        ("{$PCPZFS.SMART.OFFLINE.MAX.CRIT}", "0", "Disaster threshold for SMART offline uncorrectable sectors."),
        ("{$PCPZFS.SMART.REALLOC.MAX.CRIT}", "0", "High threshold for SMART reallocated sectors."),
        ("{$PCPZFS.SMART.CRC.MAX.WARN}", "0", "Warning threshold for SMART UDMA CRC error increase."),
    ]

    doc = {
        "zabbix_export": {
            "version": "7.0",
            "template_groups": [{"uuid": make_uuid("group:" + GROUP_NAME), "name": GROUP_NAME}],
            "templates": [
                {
                    "uuid": make_uuid("template:" + TEMPLATE_NAME),
                    "template": TEMPLATE_NAME,
                    "name": TEMPLATE_NAME,
                    "description": (
                        "Native Zabbix Agent 2 PCP telemetry template for Linux ZFS storage servers.\n"
                        "Uses the generic Go Zabbix Agent 2 PCP plugin (zabbix-agent2-plugin-pcp) connected "
                        "persistently to pmcd over libpcp Unix socket (0 forks/s, no Python pcp2zabbix, no Trapper).\n"
                        "Supports any present and future PCP PMDA via profiles or PMNS prefixes."
                    ),
                    "vendor": {"name": "technomagniaque", "version": "7.0-1"},
                    "groups": [{"name": GROUP_NAME}],
                    "items": items,
                    "discovery_rules": [lld_numa, lld_pools, lld_smart, lld_pmdas],
                    "macros": [{"macro": k, "value": v, "description": d} for k, v, d in macros],
                    "tags": [
                        {"tag": "class", "value": "os"},
                        {"tag": "target", "value": "linux-zfs-pcp"},
                        {"tag": "collector", "value": "zabbix-agent2-plugin-pcp"},
                    ],
                }
            ],
        }
    }
    return doc


def add_collector_dependencies(doc: dict) -> None:
    """Every trigger that reads the same source as the collector-health triggers
    (same root item through master_item) depends on them, so a pmcd or plugin
    outage raises one problem instead of leaving stale problems open next to
    it. Triggers fed by another collector (e.g. the slow fetch) are NOT made
    dependent: their data still arrives when only the fast collector stops."""
    tpl = doc["zabbix_export"]["templates"][0]
    nodes = list(tpl["items"])
    for rule in tpl.get("discovery_rules", []):
        nodes += rule.get("item_prototypes", [])
    master = {i["key"]: (i.get("master_item") or {}).get("key") for i in nodes}

    def root(key):
        while master.get(key):
            key = master[key]
        return key

    def sources(expr):
        return {root(k) for k in master if re.search(r"/" + re.escape(k) + r"[,)]", expr)}

    roots = next(i for i in tpl["items"] if i["key"] == "pcp.collector.pmcd.ok")["triggers"]
    root_names = {t["name"] for t in roots}
    for item in nodes:
        for key in ("triggers", "trigger_prototypes"):
            for t in item.get(key, []):
                if t["name"] in root_names or t.get("dependencies"):
                    continue
                mine = sources(t["expression"])
                deps = [{"name": r["name"], "expression": r["expression"]}
                        for r in roots if mine & sources(r["expression"])]
                if deps:
                    t["dependencies"] = deps


def render_yaml(doc: dict) -> str:
    add_collector_dependencies(doc)
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Fail if generated YAML differs from file on disk.")
    args = ap.parse_args()

    rendered = render_yaml(build_template())
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != rendered:
            print(f"FAIL: {OUT.name} is out of date; run generate_template.py", file=sys.stderr)
            return 1
        print(f"OK: {OUT.name} matches generator")
        return 0

    OUT.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUT} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
