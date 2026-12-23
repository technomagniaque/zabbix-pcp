#!/usr/bin/env python3
"""Generate template_linux_pcp_pcp2zabbix.yaml (Zabbix 7.0+ export).

Generic Linux PCP telemetry template pushed by pcp2zabbix (1s fast + 30s slow)
and discovered via pcp-lld-publisher (NUMA nodes, NVMe SMART, jbd2 journals):
  - Export version 7.0 (compatible with Zabbix 7.0, 7.4 and 8.0)
  - 0 lab-specific names (no hostnames, no hardcoded partitions/disks/nodes)
  - History retention controlled by macros (60d fast/slow, 1095d trends)
  - Fixes hex NVMe SMART critical_warning ("0x00" -> 0) via JS preprocessing
  - Collector health items & triggers (pmcd, pcp2zabbix@fast, pcp2zabbix@slow, nodata)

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
OUTPUT = ROOT / "template_linux_pcp_pcp2zabbix.yaml"

NS = uuid.UUID("3d19a6e0-8b42-4e71-9f24-c71b5208a9d3")
EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-1"
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-linux-pcp"
T = "Linux PCP Telemetry by pcp2zabbix"
GROUP = "Templates/Operating systems"


def uid(seed: str) -> str:
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def ref(key: str) -> str:
    return f"/{T}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def dep(tr: dict) -> dict:
    return {"name": tr["name"], "expression": tr["expression"]}


MACROS = [
    ("{$PCP.HISTORY.FAST}", "60d", "History retention period for fast (1s) PCP trapper items."),
    ("{$PCP.HISTORY.SLOW}", "60d", "History retention period for slow (30s) PCP trapper items."),
    ("{$PCP.TRENDS}", "1095d", "Trends retention period (default 3 years)."),
    ("{$PCP.NODATA.FAST}", "60s", "Window without fast PCP metrics before raising a collector-down alert."),
    ("{$PCP.NODATA.SLOW}", "5m", "Window without exporter health heartbeat before alerting."),
    ("{$PCP.NVME.WEAR.MAX.WARN}", "90", "Warning threshold (%) for NVMe SMART percentage used."),
    ("{$PCP.NVME.SPARE.MIN.WARN}", "15", "Warning threshold (%) for NVMe SMART available spare."),
    ("{$PCP.NVME.TEMP.MAX.WARN}", "65", "Warning threshold (°C) for NVMe SMART composite temperature."),
    ("{$PCP.SOFTNET.DROPS.MAX.WARN}", "1", "Warning threshold (/s) for kernel softnet packet drops."),
    ("{$PCP.TCP.LISTENDROPS.MAX.WARN}", "1", "Warning threshold (/s) for TCP listen drops."),
]

JS_HEX_TO_INT = """
var s = String(value).trim();
var n = parseInt(s, 16);
if (isNaN(n)) n = parseInt(s, 10);
if (isNaN(n)) throw 'invalid hex/int: ' + s;
return n;
"""


def build_template() -> dict:
    def trap_item(seed: str, key: str, name: str, desc: str, comp: str,
                  fast: bool = True, vt: str = "FLOAT", units: str = "",
                  pre: list[dict] | None = None, valuemap: str | None = None,
                  triggers: list[dict] | None = None) -> dict:
        it: dict = {
            "uuid": uid("item/" + seed),
            "name": name,
            "type": "TRAP",
            "key": key,
            "delay": "0",
            "history": "{$PCP.HISTORY.FAST}" if fast else "{$PCP.HISTORY.SLOW}",
            "trends": "0" if vt in ("CHAR", "TEXT") else "{$PCP.TRENDS}",
            "allowed_hosts": "{HOST.IP},127.0.0.1,::1",
            "description": desc,
            "tags": tags(("component", comp)),
        }
        if vt != "UNSIGNED":
            it["value_type"] = vt
        if units:
            it["units"] = units
        if pre:
            it["preprocessing"] = pre
        if valuemap:
            it["valuemap"] = {"name": valuemap}
        if triggers:
            it["triggers"] = triggers
        return it

    def trap_proto(seed: str, key: str, name: str, desc: str, comp: str,
                   extra_tags: tuple[tuple[str, str], ...], fast: bool = True,
                   vt: str = "FLOAT", units: str = "", pre: list[dict] | None = None,
                   triggers: list[dict] | None = None) -> dict:
        p: dict = {
            "uuid": uid("proto/" + seed),
            "name": name,
            "type": "TRAP",
            "key": key,
            "delay": "0",
            "history": "{$PCP.HISTORY.FAST}" if fast else "{$PCP.HISTORY.SLOW}",
            "trends": "0" if vt in ("CHAR", "TEXT") else "{$PCP.TRENDS}",
            "allowed_hosts": "{HOST.IP},127.0.0.1,::1",
            "description": desc,
            "tags": tags(("component", comp), *extra_tags),
        }
        if vt != "UNSIGNED":
            p["value_type"] = vt
        if units:
            p["units"] = units
        if pre:
            p["preprocessing"] = pre
        if triggers:
            p["trigger_prototypes"] = triggers
        return p

    # Collector health triggers
    tr_nodata_fast = {
        "uuid": uid("tr/nodata_fast"),
        "expression": f"nodata({ref('pcp.kernel.all.pswitch')},{{$PCP.NODATA.FAST}})=1",
        "name": "PCP fast telemetry (1s) stopped arriving",
        "priority": "HIGH",
        "description": "No pcp2zabbix@fast trapper metric received for {$PCP.NODATA.FAST}. Check pmcd and pcp2zabbix@fast.service.",
        "tags": tags(("scope", "availability")),
    }
    tr_pmcd = {
        "uuid": uid("tr/pmcd_down"),
        "expression": f"last({ref('pcp.exporter.pmcd.active')})=0 or nodata({ref('pcp.exporter.pmcd.active')},{{$PCP.NODATA.SLOW}})=1",
        "name": "PCP pmcd service is down or publisher silent",
        "priority": "HIGH",
        "description": "pmcd.service is inactive or pcp-lld-publisher stopped sending health heartbeats.",
        "tags": tags(("scope", "availability")),
    }
    tr_fast_svc = {
        "uuid": uid("tr/fast_down"),
        "expression": f"last({ref('pcp.exporter.fast.active')})=0",
        "name": "PCP pcp2zabbix@fast service is down",
        "priority": "HIGH",
        "description": "pcp2zabbix@fast.service is reported inactive by pcp-lld-publisher.",
        "dependencies": [dep(tr_pmcd)],
        "tags": tags(("scope", "availability")),
    }
    tr_slow_svc = {
        "uuid": uid("tr/slow_down"),
        "expression": f"last({ref('pcp.exporter.slow.active')})=0",
        "name": "PCP pcp2zabbix@slow service is down",
        "priority": "WARNING",
        "description": "pcp2zabbix@slow.service is reported inactive by pcp-lld-publisher.",
        "dependencies": [dep(tr_pmcd)],
        "tags": tags(("scope", "availability")),
    }
    tr_hw_corrupt = {
        "uuid": uid("tr/hw_corrupt"),
        "expression": f"last({ref('pcp.linux.pcp.mem.corrupthardware_bytes')})>0",
        "name": "Hardware memory corruption detected",
        "opdata": "Corrupted: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "Kernel reported HardwareCorrupted pages > 0 (ECC uncorrectable memory error).",
        "tags": tags(("scope", "availability")),
    }
    tr_oom = {
        "uuid": uid("tr/oom_kill"),
        "expression": f"change({ref('pcp.linux.pcp.oom_kill_total')})>0",
        "name": "Kernel OOM kill detected",
        "opdata": "Total OOM kills: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "Linux OOM killer terminated a process (mem.vmstat.oom_kill incremented).",
        "tags": tags(("scope", "availability")),
    }
    tr_softnet = {
        "uuid": uid("tr/softnet_drops"),
        "expression": f"min({ref('pcp.network.softnet.dropped')},1m)>{{$PCP.SOFTNET.DROPS.MAX.WARN}}",
        "name": "Kernel softnet packet drops detected",
        "opdata": "Drops: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Softnet packet drops/s stayed above {$PCP.SOFTNET.DROPS.MAX.WARN} for 1 minute (consider tuning net.core.netdev_max_backlog).",
        "tags": tags(("scope", "performance")),
    }
    tr_listendrops = {
        "uuid": uid("tr/tcp_listendrops"),
        "expression": f"min({ref('pcp.network.tcp.listendrops')},1m)>{{$PCP.TCP.LISTENDROPS.MAX.WARN}}",
        "name": "TCP listen queue drops detected",
        "opdata": "Drops: {ITEM.LASTVALUE1}",
        "priority": "AVERAGE",
        "description": "TCP listen queue drops/s stayed above {$PCP.TCP.LISTENDROPS.MAX.WARN} for 1 minute.",
        "tags": tags(("scope", "performance")),
    }

    items = [
        # Collector health
        trap_item("exp_pmcd", "pcp.exporter.pmcd.active", "PCP: Service pmcd active",
                  "1 when pmcd.service is active (pushed by pcp-lld-publisher every 30s).",
                  "health", False, "UNSIGNED", valuemap="PCP service state", triggers=[tr_pmcd]),
        trap_item("exp_fast", "pcp.exporter.fast.active", "PCP: Service pcp2zabbix@fast active",
                  "1 when pcp2zabbix@fast.service is active.",
                  "health", False, "UNSIGNED", valuemap="PCP service state", triggers=[tr_fast_svc]),
        trap_item("exp_slow", "pcp.exporter.slow.active", "PCP: Service pcp2zabbix@slow active",
                  "1 when pcp2zabbix@slow.service is active.",
                  "health", False, "UNSIGNED", valuemap="PCP service state", triggers=[tr_slow_svc]),
        trap_item("exp_ver", "pcp.exporter.publisher.version", "PCP: LLD publisher version",
                  "Version of pcp-lld-publisher.", "inventory", False, "CHAR"),

        # Fast kernel & scheduler (1s)
        trap_item("k_blocked", "pcp.kernel.all.blocked", "PCP (1s): Kernel blocked tasks",
                  "Number of processes blocked waiting for I/O.", "cpu", True),
        trap_item("k_runnable", "pcp.kernel.all.runnable", "PCP (1s): Kernel runnable tasks",
                  "Number of runnable processes on run queues.", "cpu", True),
        trap_item("k_pswitch", "pcp.kernel.all.pswitch", "PCP (1s): Context switches/s",
                  "Kernel context switches per second.", "cpu", True, units="/s", triggers=[tr_nodata_fast]),
        trap_item("k_sysfork", "pcp.kernel.all.sysfork", "PCP (1s): Process forks/s",
                  "Kernel process creations (forks) per second.", "cpu", True, units="/s"),

        # Fast memory writeback / dirty (1s)
        trap_item("m_dirty", "pcp.linux.pcp.mem.dirty_bytes", "PCP (1s): Dirty memory pages",
                  "Memory waiting to be written back to disk (bytes).", "memory", True, units="B"),
        trap_item("m_wb", "pcp.linux.pcp.mem.writeback_bytes", "PCP (1s): Writeback memory pages",
                  "Memory actively being written back to disk (bytes).", "memory", True, units="B"),

        # Fast network & TCP (1s)
        trap_item("n_sdrop", "pcp.network.softnet.dropped", "PCP (1s): Softnet packet drops/s",
                  "Softnet RX packets dropped due to backlog overflow.", "network", True, units="/s", triggers=[tr_softnet]),
        trap_item("n_ssqz", "pcp.network.softnet.time_squeeze", "PCP (1s): Softnet time_squeeze/s",
                  "Softnet NAPI budget exhaustion events per second.", "network", True, units="/s"),
        trap_item("n_ldrop", "pcp.network.tcp.listendrops", "PCP (1s): TCP listen drops/s",
                  "TCP listen queue drops per second.", "network", True, units="/s", triggers=[tr_listendrops]),
        trap_item("n_lovf", "pcp.network.tcp.listenoverflows", "PCP (1s): TCP listen overflows/s",
                  "TCP listen queue overflows per second.", "network", True, units="/s"),
        trap_item("n_estab", "pcp.network.tcpconn.established", "PCP (1s): TCP established connections",
                  "Count of ESTABLISHED TCP sockets.", "network", True),
        trap_item("n_tw", "pcp.network.tcpconn.time_wait", "PCP (1s): TCP TIME_WAIT connections",
                  "Count of TIME_WAIT TCP sockets.", "network", True),
        trap_item("n_cw", "pcp.network.tcpconn.close_wait", "PCP (1s): TCP CLOSE_WAIT connections",
                  "Count of CLOSE_WAIT TCP sockets.", "network", True),

        # Slow memory / VM / VFS / zswap (30s)
        trap_item("m_anon", "pcp.linux.pcp.mem.anon_bytes", "PCP (30s): Anonymous memory pages",
                  "Anonymous memory pages (bytes).", "memory", False, units="B"),
        trap_item("m_corrupt", "pcp.linux.pcp.mem.corrupthardware_bytes", "PCP (30s): Hardware corrupted memory",
                  "Memory pages poisoned due to hardware ECC errors (bytes).", "memory", False, units="B", triggers=[tr_hw_corrupt]),
        trap_item("m_pt", "pcp.linux.pcp.mem.pagetables_bytes", "PCP (30s): Kernel PageTables",
                  "Memory consumed by page tables (bytes).", "memory", False, units="B"),
        trap_item("m_shmem", "pcp.linux.pcp.mem.shmem_bytes", "PCP (30s): Shared memory (shmem)",
                  "Shared memory / tmpfs usage (bytes).", "memory", False, units="B"),
        trap_item("m_slab", "pcp.linux.pcp.mem.slab_bytes", "PCP (30s): Kernel slab memory",
                  "Total kernel slab allocator memory (bytes).", "memory", False, units="B"),
        trap_item("m_slab_pct", "pcp.linux.pcp.mem.slab_pct", "PCP (30s): Kernel slab share of RAM",
                  "Percentage of total physical RAM occupied by kernel slab.", "memory", False, units="%"),
        trap_item("m_slab_r", "pcp.linux.pcp.mem.slab_reclaimable_bytes", "PCP (30s): Kernel slab reclaimable",
                  "Reclaimable kernel slab memory (bytes).", "memory", False, units="B"),
        trap_item("m_slab_u", "pcp.linux.pcp.mem.slab_unreclaimable_bytes", "PCP (30s): Kernel slab unreclaimable",
                  "Unreclaimable kernel slab memory (bytes).", "memory", False, units="B"),
        trap_item("m_oom", "pcp.linux.pcp.oom_kill_total", "PCP (30s): Kernel OOM kills (total)",
                  "Cumulative kernel OOM kill count since boot.", "memory", False, triggers=[tr_oom]),
        trap_item("v_stall", "pcp.mem.vmstat.allocstall_normal", "PCP (30s): Direct alloc stalls/s",
                  "Direct memory reclaim allocation stalls per second.", "memory", False, units="/s"),
        trap_item("v_scan", "pcp.mem.vmstat.pgscan_kswapd", "PCP (30s): kswapd pgscan/s",
                  "Pages scanned by kswapd per second.", "memory", False, units="/s"),
        trap_item("v_steal", "pcp.mem.vmstat.pgsteal_kswapd", "PCP (30s): kswapd pgsteal/s",
                  "Pages reclaimed by kswapd per second.", "memory", False, units="/s"),
        trap_item("vfs_den", "pcp.vfs.dentry.count", "PCP (30s): VFS dentry cache",
                  "Active VFS directory entry cache objects.", "os", False),
        trap_item("vfs_ino", "pcp.vfs.inodes.count", "PCP (30s): VFS open inodes",
                  "Active VFS inode cache objects.", "os", False),
        trap_item("zs_lim", "pcp.zswap.pool_limit_hit", "PCP Zswap (30s): Pool limit hits/s",
                  "Zswap pool limit hit events per second.", "memory", False, units="/s"),
        trap_item("zs_sz", "pcp.zswap.pool_total_size", "PCP Zswap (30s): Pool total size",
                  "Total compressed zswap pool size in memory (converted from Kbyte to B).",
                  "memory", False, units="B", pre=[{"type": "MULTIPLIER", "parameters": ["1024"]}]),
        trap_item("zs_afail", "pcp.zswap.reject_alloc_fail", "PCP Zswap (30s): Reject alloc fail/s",
                  "Zswap rejections due to allocation failure per second.", "memory", False, units="/s"),
        trap_item("zs_rfail", "pcp.zswap.reject_reclaim_fail", "PCP Zswap (30s): Reject reclaim fail/s",
                  "Zswap rejections due to reclaim failure per second.", "memory", False, units="/s"),
        trap_item("zs_pages", "pcp.zswap.stored_pages", "PCP Zswap (30s): Stored pages rate/s",
                  "Zswap stored pages rate.", "memory", False, units="/s"),
    ]

    # LLD 1: NUMA nodes
    nu = "{#PCP.NUMA}"
    rule_numa = {
        "uuid": uid("discovery/numa"),
        "name": "PCP NUMA nodes discovery",
        "type": "TRAP",
        "key": "pcp.numa.discovery",
        "delay": "0",
        "allowed_hosts": "{HOST.IP},127.0.0.1,::1",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers NUMA nodes pushed by pcp-lld-publisher.",
        "item_prototypes": [
            trap_proto("numa_sys", f"pcp.kernel.pernode.cpu.sys[{nu}]", f"PCP NUMA (1s): CPU sys ms/s ({nu})",
                       "Per-NUMA-node kernel CPU time (ms/s).", "cpu", (("numa-node", nu),), True, units="ms/s"),
            trap_proto("numa_user", f"pcp.kernel.pernode.cpu.user[{nu}]", f"PCP NUMA (1s): CPU user ms/s ({nu})",
                       "Per-NUMA-node user CPU time (ms/s).", "cpu", (("numa-node", nu),), True, units="ms/s"),
        ],
    }

    # LLD 2: NVMe SMART attributes (with hex critical_warning fix!)
    nv = "{#PCP.NVME}"
    nvt = (("nvme", nv),)
    tr_nv_cw = {
        "uuid": uid("nv_tr/cw"),
        "expression": f"last({ref(f'pcp.smart.nvme_attributes.critical_warning[{nv}]')})>0",
        "name": f"NVMe SMART critical warning ({nv})",
        "opdata": "Flags: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "NVMe SMART critical_warning bitmask is non-zero.",
        "tags": tags(("scope", "availability")),
    }
    tr_nv_err = {
        "uuid": uid("nv_tr/media_err"),
        "expression": f"last({ref(f'pcp.smart.nvme_attributes.media_and_data_integrity_errors[{nv}]')})>0",
        "name": f"NVMe SMART media integrity errors ({nv})",
        "opdata": "Errors: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "NVMe controller reported non-zero media and data integrity errors.",
        "tags": tags(("scope", "availability")),
    }
    tr_nv_wear = {
        "uuid": uid("nv_tr/wear"),
        "expression": f"last({ref(f'pcp.smart.nvme_attributes.percentage_used[{nv}]')})>={{$PCP.NVME.WEAR.MAX.WARN}}",
        "name": f"NVMe wear >= {{$PCP.NVME.WEAR.MAX.WARN}}% ({nv})",
        "opdata": "Used: {ITEM.LASTVALUE1}",
        "priority": "AVERAGE",
        "description": "NVMe SMART percentage_used reached {$PCP.NVME.WEAR.MAX.WARN}%.",
        "tags": tags(("scope", "capacity")),
    }
    tr_nv_spare = {
        "uuid": uid("nv_tr/spare"),
        "expression": f"last({ref(f'pcp.smart.nvme_attributes.available_spare[{nv}]')})<{{$PCP.NVME.SPARE.MIN.WARN}}",
        "name": f"NVMe available spare low (< {{$PCP.NVME.SPARE.MIN.WARN}}%) ({nv})",
        "opdata": "Spare: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "NVMe SMART available spare blocks fell below {$PCP.NVME.SPARE.MIN.WARN}%.",
        "tags": tags(("scope", "capacity")),
    }
    tr_nv_temp = {
        "uuid": uid("nv_tr/temp"),
        "expression": f"min({ref(f'pcp.smart.nvme_attributes.composite_temperature[{nv}]')},2m)>{{$PCP.NVME.TEMP.MAX.WARN}}",
        "name": f"NVMe SMART temperature high (> {{$PCP.NVME.TEMP.MAX.WARN}} °C) ({nv})",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "NVMe SMART composite temperature stayed above {$PCP.NVME.TEMP.MAX.WARN} °C for 2 minutes.",
        "tags": tags(("scope", "performance")),
    }
    rule_nvme = {
        "uuid": uid("discovery/nvme"),
        "name": "PCP NVMe SMART discovery",
        "type": "TRAP",
        "key": "pcp.nvme.discovery",
        "delay": "0",
        "allowed_hosts": "{HOST.IP},127.0.0.1,::1",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers NVMe devices exposed by PCP pmdasmart (pushed by pcp-lld-publisher).",
        "item_prototypes": sorted([
            trap_proto("nv_spare", f"pcp.smart.nvme_attributes.available_spare[{nv}]", f"PCP SMART (30s): NVMe available spare ({nv})",
                       "NVMe SMART available spare percentage.", "storage", nvt, False, units="%", triggers=[tr_nv_spare]),
            trap_proto("nv_temp", f"pcp.smart.nvme_attributes.composite_temperature[{nv}]", f"PCP SMART (30s): NVMe composite temperature ({nv})",
                       "NVMe SMART composite temperature (°C).", "temperature", nvt, False, units="°C", triggers=[tr_nv_temp]),
            trap_proto("nv_cw", f"pcp.smart.nvme_attributes.critical_warning[{nv}]", f"PCP SMART (30s): NVMe critical warning ({nv})",
                       "NVMe SMART critical_warning bitmask (hex string decoded to integer).", "health", nvt, False, "UNSIGNED",
                       pre=[{"type": "JAVASCRIPT", "parameters": [JS_HEX_TO_INT.strip()]}], triggers=[tr_nv_cw]),
            trap_proto("nv_merr", f"pcp.smart.nvme_attributes.media_and_data_integrity_errors[{nv}]", f"PCP SMART (30s): NVMe media integrity errors ({nv})",
                       "NVMe SMART media and data integrity error counter.", "storage", nvt, False, triggers=[tr_nv_err]),
            trap_proto("nv_wear", f"pcp.smart.nvme_attributes.percentage_used[{nv}]", f"PCP SMART (30s): NVMe percentage used ({nv})",
                       "NVMe SMART estimated endurance percentage used.", "storage", nvt, False, units="%", triggers=[tr_nv_wear]),
            trap_proto("nv_poh", f"pcp.smart.nvme_attributes.power_on_hours[{nv}]", f"PCP SMART (30s): NVMe power-on hours ({nv})",
                       "NVMe SMART cumulative power-on hours.", "storage", nvt, False, units="h"),
            trap_proto("nv_ushut", f"pcp.smart.nvme_attributes.unsafe_shutdowns[{nv}]", f"PCP SMART (30s): NVMe unsafe shutdowns ({nv})",
                       "NVMe SMART unsafe shutdown count.", "storage", nvt, False),
        ], key=lambda x: x["key"]),
    }

    # LLD 3: jbd2 journals
    jb = "{#PCP.JBD2}"
    rule_jbd2 = {
        "uuid": uid("discovery/jbd2"),
        "name": "PCP jbd2 journals discovery",
        "type": "TRAP",
        "key": "pcp.jbd2.discovery",
        "delay": "0",
        "allowed_hosts": "{HOST.IP},127.0.0.1,::1",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers ext4/jbd2 journals exposed by PCP (pushed by pcp-lld-publisher).",
        "item_prototypes": sorted([
            trap_proto("jbd2_avg", f"pcp.jbd2.transaction.average.time.running[{jb}]", f"PCP jbd2 (1s): avg transaction run time ({jb})",
                       "Average jbd2 journal transaction run time (ms).", "storage", (("jbd2", jb),), True, units="ms"),
            trap_proto("jbd2_cnt", f"pcp.jbd2.transaction.count[{jb}]", f"PCP jbd2 (1s): transactions/s ({jb})",
                       "jbd2 journal transactions per second.", "storage", (("jbd2", jb),), True, units="/s"),
        ], key=lambda x: x["key"]),
    }

    description = f"""Monitors high-frequency Linux kernel, scheduler, NUMA, memory/slab/zswap, TCP/softnet, jbd2 and NVMe SMART metrics pushed natively by Performance Co-Pilot (pcp2zabbix@fast at 1s, pcp2zabbix@slow at 30s) with LLD instance discovery and collector health checks via pcp-lld-publisher.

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
        "items": sorted(items, key=lambda x: x["key"]),
        "discovery_rules": [rule_numa, rule_nvme, rule_jbd2],
        "tags": tags(("class", "os"), ("target", "linux"), ("target", "pcp")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "valuemaps": [{
            "uuid": uid("valuemap/svc"),
            "name": "PCP service state",
            "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Active"}],
        }],
    }

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid("group/" + GROUP), "name": GROUP}],
            "templates": [tpl],
        }
    }


class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str)


def add_collector_dependencies(doc: dict, root_keys: tuple, root_names: tuple, only: tuple) -> None:
    """Make the service-state triggers named in `only` depend on the pmcd-down
    trigger. Data triggers (SMART, memory, OOM, TCP...) are deliberately NOT
    made dependent: a silent exporter key must never mute a hardware alert."""
    tpl = doc["zabbix_export"]["templates"][0]
    roots = [t for i in tpl["items"] if i["key"] in root_keys for t in i.get("triggers", [])
             if t["name"] in root_names]
    names = {t["name"] for t in roots}
    deps = [{"name": t["name"], "expression": t["expression"]} for t in roots]
    nodes = list(tpl["items"])
    for rule in tpl.get("discovery_rules", []):
        nodes += rule.get("item_prototypes", [])
    for item in nodes:
        for key in ("triggers", "trigger_prototypes"):
            for t in item.get(key, []):
                if t["name"] in only and t["name"] not in names and not t.get("dependencies"):
                    t["dependencies"] = [dict(d) for d in deps]


def render() -> str:
    doc = build_template()
    add_collector_dependencies(doc, ("pcp.exporter.pmcd.active",), ("PCP pmcd service is down or publisher silent",),
                                  ("PCP fast telemetry (1s) stopped arriving",))
    return yaml.dump(doc, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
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
