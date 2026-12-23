#!/usr/bin/env python3
"""Deterministic generator for Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2."""
from __future__ import annotations

import argparse
import pathlib
import sys
import uuid
import yaml

NS = uuid.UUID("c4b7f1e2-8b3d-4c19-9f2a-7e6d5c4b3a21")
TEMPLATE_NAME = "Linux Workstation PCP and NFS Client Telemetry by Zabbix agent 2"
TEMPLATE_HOST_ACTIVE = f"{TEMPLATE_NAME} active"
TEMPLATE_NAME_ACTIVE = f"{TEMPLATE_NAME} (active)"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "template_linux_workstation_pcp_agent2.yaml"
OUT_PATH_ACTIVE = ROOT / "template_linux_workstation_pcp_agent2_active.yaml"


def uid(seed: str, *, active: bool = False) -> str:
    actual = f"active:{seed}" if active else seed
    raw = bytearray(uuid.uuid5(NS, actual).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


def jp(path: str, discard: bool = True) -> dict:
    s: dict = {"type": "JSONPATH", "parameters": [path]}
    if discard:
        s["error_handler"] = "DISCARD_VALUE"
    return s


def mult(factor: str) -> dict:
    return {"type": "MULTIPLIER", "parameters": [factor]}


def dep_item(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$PCPWS.HISTORY.FAST}",
    trends: str = "{$PCPWS.TRENDS}",
    tags: list[tuple[str, str]] | None = None,
    triggers: list[dict] | None = None,
    active: bool = False,
) -> dict:
    it: dict = {
        "uuid": uid(f"item:{key}", active=active),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "value_type": value_type,
        "history": history,
        "trends": "0" if value_type in ("TEXT", "CHAR") else trends,
        "description": description,
        "master_item": {"key": master_key},
        "preprocessing": pre,
    }
    if units:
        it["units"] = units
    if tags:
        it["tags"] = [{"tag": k, "value": v} for k, v in tags]
    if triggers:
        it["triggers"] = triggers
    return it


def trig(
    seed: str,
    name: str,
    expr: str,
    prio: str,
    desc: str,
    *,
    opdata: str = "{ITEM.LASTVALUE1}",
    scope: str = "availability",
    manual_close: bool = False,
    active: bool = False,
) -> dict:
    t: dict = {
        "uuid": uid(f"trigger:{seed}", active=active),
        "expression": expr,
        "name": name,
        "opdata": opdata,
        "priority": prio,
        "description": desc,
        "tags": [{"tag": "scope", "value": scope}],
    }
    if manual_close:
        t["manual_close"] = "YES"
    return t


def build(*, active: bool = False) -> dict:
    thost = TEMPLATE_HOST_ACTIVE if active else TEMPLATE_NAME
    tname = TEMPLATE_NAME_ACTIVE if active else TEMPLATE_NAME
    master_type = "ZABBIX_ACTIVE" if active else "ZABBIX_PASSIVE"

    def u(seed: str) -> str:
        return uid(seed, active=active)

    fast_key = "pcp.fetch[workstation-fast]"
    slow_key = "pcp.fetch[workstation-slow]"

    items: list[dict] = [
        {
            "uuid": u(f"item:{fast_key}"),
            "name": "PCP Workstation (1s): Fast metrics JSON",
            "type": master_type,
            "key": fast_key,
            "delay": "{$PCPWS.FAST.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling zabbix-agent2-plugin-pcp (workstation-fast profile) over libpcp Unix socket.",
            "tags": [{"tag": "component", "value": "raw"}, {"tag": "collector", "value": "pcp"}],
        },
        {
            "uuid": u(f"item:{slow_key}"),
            "name": "PCP Workstation (30s): Slow metrics JSON",
            "type": master_type,
            "key": slow_key,
            "delay": "{$PCPWS.SLOW.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling zabbix-agent2-plugin-pcp (workstation-slow profile) for kernel memory, zswap, SMART, and PMDA status.",
            "tags": [{"tag": "component", "value": "raw"}, {"tag": "collector", "value": "pcp"}],
        },
        dep_item(
            "pcp.ws.collector.pmcd.ok",
            "PCP Workstation: pmcd connection OK",
            fast_key,
            [jp("$.pmcd_ok", discard=False)],
            "1 when zabbix-agent2-plugin-pcp successfully fetches from local pmcd, 0 otherwise.",
            value_type="UNSIGNED",
            tags=[("component", "health"), ("collector", "pcp")],
            triggers=[trig(
                "pmcd_down",
                "PCP Workstation: pmcd unreachable by Agent 2 plugin",
                f"max(/{thost}/pcp.ws.collector.pmcd.ok,30s)=0",
                "HIGH",
                "The zabbix-agent2-plugin-pcp plugin cannot fetch from local pmcd.",
                opdata="pmcd_ok={ITEM.LASTVALUE1}",
                scope="availability",
                active=active,
            )],
            active=active,
        ),
        dep_item(
            "pcp.ws.collector.fetch_ms",
            "PCP Workstation (1s): Fast fetch duration",
            fast_key,
            [jp("$.fetch_ms")],
            "Round-trip duration of the pmFetchHighRes call in milliseconds.",
            units="ms",
            tags=[("component", "health"), ("collector", "pcp")],
            active=active,
        ),
    ]

    fast_specs = [
        ("pcp.ws.kernel.runnable", "PCP (1s): Runnable threads", "kernel.all.runnable", "", "cpu", 1, "PCP metric kernel.all.runnable."),
        ("pcp.ws.kernel.blocked", "PCP (1s): Blocked threads", "kernel.all.blocked", "", "cpu", 1, "PCP metric kernel.all.blocked."),
        ("pcp.ws.kernel.pswitch", "PCP (1s): Context switches/s", "kernel.all.pswitch", "/s", "cpu", 1, "PCP metric kernel.all.pswitch rate."),
        ("pcp.ws.kernel.sysfork", "PCP (1s): Process forks/s", "kernel.all.sysfork", "/s", "cpu", 1, "PCP metric kernel.all.sysfork rate."),
        ("pcp.ws.mem.dirty_bytes", "PCP (1s): Dirty memory", "mem.util.dirty", "B", "memory", 1024, "PCP metric mem.util.dirty converted from KiB to bytes."),
        ("pcp.ws.mem.writeback_bytes", "PCP (1s): Writeback memory", "mem.util.writeback", "B", "memory", 1024, "PCP metric mem.util.writeback converted from KiB to bytes."),
        ("pcp.ws.tcp.listenoverflows", "PCP (1s): TCP listen overflows/s", "network.tcp.listenoverflows", "/s", "network", 1, "PCP metric network.tcp.listenoverflows rate."),
        ("pcp.ws.tcp.listendrops", "PCP (1s): TCP listen drops/s", "network.tcp.listendrops", "/s", "network", 1, "PCP metric network.tcp.listendrops rate."),
        ("pcp.ws.tcp.established", "PCP (1s): TCP ESTABLISHED", "network.tcpconn.established", "", "network", 1, "PCP metric network.tcpconn.established."),
        ("pcp.ws.tcp.time_wait", "PCP (1s): TCP TIME_WAIT", "network.tcpconn.time_wait", "", "network", 1, "PCP metric network.tcpconn.time_wait."),
        ("pcp.ws.tcp.close_wait", "PCP (1s): TCP CLOSE_WAIT", "network.tcpconn.close_wait", "", "network", 1, "PCP metric network.tcpconn.close_wait."),
    ]
    for key, name, metric, units, comp, m, desc in fast_specs:
        pre = [jp(f"$.metrics['{metric}']")]
        if m != 1:
            pre.append(mult(str(m)))
        items.append(dep_item(key, name, fast_key, pre, desc, units=units, tags=[("component", comp), ("collector", "pcp")], active=active))

    slow_specs = [
        ("pcp.ws.mem.slab_bytes", "PCP (30s): Kernel slab", "mem.util.slab", "B", "memory", 1024, "PCP metric mem.util.slab converted to bytes."),
        ("pcp.ws.mem.slab_reclaimable_bytes", "PCP (30s): Kernel slab reclaimable", "mem.util.slabReclaimable", "B", "memory", 1024, "PCP metric mem.util.slabReclaimable converted to bytes."),
        ("pcp.ws.mem.slab_unreclaimable_bytes", "PCP (30s): Kernel slab unreclaimable", "mem.util.slabUnreclaimable", "B", "memory", 1024, "PCP metric mem.util.slabUnreclaimable converted to bytes."),
        ("pcp.ws.mem.pagetables_bytes", "PCP (30s): Kernel PageTables", "mem.util.pageTables", "B", "memory", 1024, "PCP metric mem.util.pageTables converted to bytes."),
        ("pcp.ws.mem.anon_bytes", "PCP (30s): Anonymous memory", "mem.util.anonpages", "B", "memory", 1024, "PCP metric mem.util.anonpages converted to bytes."),
        ("pcp.ws.mem.shmem_bytes", "PCP (30s): Shared memory", "mem.util.shmem", "B", "memory", 1024, "PCP metric mem.util.shmem converted to bytes."),
        ("pcp.ws.mem.corrupthardware_bytes", "PCP (30s): Hardware corrupted RAM", "mem.util.corrupthardware", "B", "memory", 1024, "PCP metric mem.util.corrupthardware converted to bytes."),
        ("pcp.ws.oom_kill_total", "PCP (30s): Kernel OOM kills (total)", "mem.vmstat.oom_kill", "", "memory", 1, "Cumulative Linux OOM killer invocations from mem.vmstat.oom_kill."),
        ("pcp.ws.mem.allocstall_normal", "PCP (30s): Direct alloc stalls/s", "mem.vmstat.allocstall_normal", "/s", "memory", 1, "PCP metric mem.vmstat.allocstall_normal rate."),
        ("pcp.ws.mem.pgscan_kswapd", "PCP (30s): kswapd pgscan/s", "mem.vmstat.pgscan_kswapd", "/s", "memory", 1, "PCP metric mem.vmstat.pgscan_kswapd rate."),
        ("pcp.ws.mem.pgsteal_kswapd", "PCP (30s): kswapd pgsteal/s", "mem.vmstat.pgsteal_kswapd", "/s", "memory", 1, "PCP metric mem.vmstat.pgsteal_kswapd rate."),
        ("pcp.ws.vfs.inodes", "PCP (30s): VFS open inodes", "vfs.inodes.count", "", "vfs", 1, "PCP metric vfs.inodes.count."),
        ("pcp.ws.vfs.dentry", "PCP (30s): VFS dentry cache", "vfs.dentry.count", "", "vfs", 1, "PCP metric vfs.dentry.count."),
        ("pcp.ws.zswap.stored_pages", "PCP Zswap (30s): Stored pages/s", "zswap.stored_pages", "/s", "zswap", 1, "PCP metric zswap.stored_pages."),
        ("pcp.ws.zswap.pool_total_size", "PCP Zswap (30s): Pool total size", "zswap.pool_total_size", "B", "zswap", 1, "PCP metric zswap.pool_total_size in bytes."),
        ("pcp.ws.zswap.pool_limit_hit", "PCP Zswap (30s): Pool limit hits/s", "zswap.pool_limit_hit", "/s", "zswap", 1, "PCP metric zswap.pool_limit_hit."),
    ]
    for key, name, metric, units, comp, m, desc in slow_specs:
        pre = [jp(f"$.metrics['{metric}']")]
        if m != 1:
            pre.append(mult(str(m)))
        triggers = None
        if key == "pcp.ws.mem.corrupthardware_bytes":
            triggers = [trig(
                "hw_corrupt",
                "PCP Workstation: ECC uncorrectable RAM error",
                f"last(/{thost}/{key})>0",
                "DISASTER",
                "HardwareCorrupted > 0 indicates uncorrectable memory pages reported by Linux.",
                opdata="corrupt={ITEM.LASTVALUE1}",
                scope="availability",
                manual_close=True,
                active=active,
            )]
        elif key == "pcp.ws.oom_kill_total":
            triggers = [trig(
                "oom_kill",
                "PCP Workstation: OOM killer triggered",
                f"change(/{thost}/{key})>0",
                "HIGH",
                "Linux OOM killer terminated a process due to memory exhaustion.",
                opdata="oom_total={ITEM.LASTVALUE1}",
                scope="capacity",
                manual_close=True,
                active=active,
            )]
        items.append(dep_item(key, name, slow_key, pre, desc, units=units, history="{$PCPWS.HISTORY.SLOW}", tags=[("component", comp), ("collector", "pcp")], triggers=triggers, active=active))

    def proto(
        key: str,
        name: str,
        master_key: str,
        pre: list[dict],
        description: str,
        *,
        units: str = "",
        value_type: str = "FLOAT",
        history: str = "{$PCPWS.HISTORY.FAST}",
        comp: str = "pcp",
    ) -> dict:
        p: dict = {
            "uuid": u(f"proto:{key}"),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "value_type": value_type,
            "history": history,
            "trends": "0" if value_type in ("TEXT", "CHAR") else "{$PCPWS.TRENDS}",
            "description": description,
            "master_item": {"key": master_key},
            "preprocessing": pre,
            "tags": [{"tag": "component", "value": comp}, {"tag": "collector", "value": "pcp"}],
        }
        if units:
            p["units"] = units
        return p

    discovery_rules = [
        {
            "uuid": u("lld:numa"),
            "name": "PCP NUMA node discovery",
            "type": master_type,
            "key": "pcp.discovery[kernel.pernode.cpu.user]",
            "delay": "{$PCPWS.LLD.INTERVAL}",
            "lifetime": "{$PCPWS.LLD.LIFETIME}",
            "description": "Discovers NUMA nodes exposed by pmdalinux kernel.pernode metrics.",
            "item_prototypes": [
                proto("pcp.ws.numa.cpu.user[{#PCP.INST}]", "PCP NUMA {#PCP.INST} (1s): CPU user", fast_key, [jp("$.metrics['kernel.pernode.cpu.user']['{#PCP.INST}']")], "NUMA node user CPU time rate.", units="ms/s", comp="cpu"),
                proto("pcp.ws.numa.cpu.sys[{#PCP.INST}]", "PCP NUMA {#PCP.INST} (1s): CPU sys", fast_key, [jp("$.metrics['kernel.pernode.cpu.sys']['{#PCP.INST}']")], "NUMA node system CPU time rate.", units="ms/s", comp="cpu"),
            ],
        },
        {
            "uuid": u("lld:nfsclient"),
            "name": "PCP NFS client on-demand mount discovery",
            "type": master_type,
            "key": "pcp.discovery[nfsclient.ops.read.ops]",
            "delay": "{$PCPWS.LLD.INTERVAL}",
            "lifetime": "{$PCPWS.LLD.LIFETIME}",
            "description": "Discovers mounted NFSv4/RDMA filesystems automatically when mounted; empty with 0 errors when unmounted.",
            "item_prototypes": [
                proto("pcp.ws.nfs.read.bps[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Read throughput", fast_key, [jp("$.metrics['nfsclient.bytes.read.server']['{#PCP.INST}']")], "NFS client read bytes/s for mount {#PCP.INST}.", units="B/s", comp="nfs"),
                proto("pcp.ws.nfs.write.bps[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Write throughput", fast_key, [jp("$.metrics['nfsclient.bytes.write.server']['{#PCP.INST}']")], "NFS client write bytes/s for mount {#PCP.INST}.", units="B/s", comp="nfs"),
                proto("pcp.ws.nfs.read.ops[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Read ops/s", fast_key, [jp("$.metrics['nfsclient.ops.read.ops']['{#PCP.INST}']")], "NFS client READ RPC operations/s for mount {#PCP.INST}.", units="/s", comp="nfs"),
                proto("pcp.ws.nfs.write.ops[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Write ops/s", fast_key, [jp("$.metrics['nfsclient.ops.write.ops']['{#PCP.INST}']")], "NFS client WRITE RPC operations/s for mount {#PCP.INST}.", units="/s", comp="nfs"),
                proto("pcp.ws.nfs.read.rtt[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Read RTT", fast_key, [jp("$.metrics['nfsclient.ops.read.rtt']['{#PCP.INST}']")], "NFS client READ RPC round-trip latency in ms.", units="ms", comp="nfs"),
                proto("pcp.ws.nfs.write.rtt[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Write RTT", fast_key, [jp("$.metrics['nfsclient.ops.write.rtt']['{#PCP.INST}']")], "NFS client WRITE RPC round-trip latency in ms.", units="ms", comp="nfs"),
                proto("pcp.ws.nfs.read.errors[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Read errors/s", fast_key, [jp("$.metrics['nfsclient.ops.read.errors']['{#PCP.INST}']")], "NFS client READ RPC error rate.", units="/s", comp="nfs"),
                proto("pcp.ws.nfs.write.errors[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): Write errors/s", fast_key, [jp("$.metrics['nfsclient.ops.write.errors']['{#PCP.INST}']")], "NFS client WRITE RPC error rate.", units="/s", comp="nfs"),
                proto("pcp.ws.nfs.getattr.ops[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): GETATTR ops/s", fast_key, [jp("$.metrics['nfsclient.ops.getattr.ops']['{#PCP.INST}']")], "NFS client GETATTR RPC operations/s.", units="/s", comp="nfs"),
                proto("pcp.ws.nfs.commit.ops[{#PCP.INST}]", "PCP NFS [{#PCP.INST}] (1s): COMMIT ops/s", fast_key, [jp("$.metrics['nfsclient.ops.commit.ops']['{#PCP.INST}']")], "NFS client COMMIT RPC operations/s.", units="/s", comp="nfs"),
            ],
        },
        {
            "uuid": u("lld:smart"),
            "name": "PCP SMART disk discovery",
            "type": master_type,
            "key": "pcp.discovery[smart.attributes.temperature_celsius.raw]",
            "delay": "{$PCPWS.LLD.INTERVAL}",
            "lifetime": "{$PCPWS.LLD.LIFETIME}",
            "description": "Discovers SATA/SAS disks monitored by pmdasmart.",
            "item_prototypes": [
                proto("pcp.ws.smart.temp[{#PCP.INST}]", "PCP SMART [{#PCP.INST}] (30s): Temperature", slow_key, [jp("$.metrics['smart.attributes.temperature_celsius.raw']['{#PCP.INST}']")], "SMART drive temperature in Celsius.", units="°C", history="{$PCPWS.HISTORY.SLOW}", comp="storage"),
                proto("pcp.ws.smart.reallocated[{#PCP.INST}]", "PCP SMART [{#PCP.INST}] (30s): Reallocated sectors", slow_key, [jp("$.metrics['smart.attributes.reallocated_sector_count.raw']['{#PCP.INST}']")], "SMART reallocated sector count.", history="{$PCPWS.HISTORY.SLOW}", comp="storage"),
                proto("pcp.ws.smart.pending[{#PCP.INST}]", "PCP SMART [{#PCP.INST}] (30s): Current pending sectors", slow_key, [jp("$.metrics['smart.attributes.current_pending_sector.raw']['{#PCP.INST}']")], "SMART current pending sector count.", history="{$PCPWS.HISTORY.SLOW}", comp="storage"),
            ],
        },
        {
            "uuid": u("lld:pmda"),
            "name": "PCP active PMDA discovery",
            "type": master_type,
            "key": "pcp.pmda.list",
            "delay": "{$PCPWS.LLD.INTERVAL}",
            "lifetime": "{$PCPWS.LLD.LIFETIME}",
            "description": "Discovers active PCP PMDAs from pmcd.agent.status.",
            "item_prototypes": [
                proto("pcp.ws.pmda.status[{#PMDA.NAME}]", "PCP PMDA [{#PMDA.NAME}] (30s): Agent status (0=OK)", slow_key, [jp("$.metrics['pmcd.agent.status']['{#PMDA.NAME}']")], "PMDA exit/status code (0 indicates healthy).", value_type="UNSIGNED", history="{$PCPWS.HISTORY.SLOW}", comp="health"),
            ],
        },
    ]

    macros = [
        {"macro": "{$PCPWS.FAST.INTERVAL}", "value": "1s", "description": "Polling interval for fast PCP workstation metrics."},
        {"macro": "{$PCPWS.SLOW.INTERVAL}", "value": "30s", "description": "Polling interval for slow PCP workstation metrics."},
        {"macro": "{$PCPWS.LLD.INTERVAL}", "value": "1m", "description": "Low-level discovery interval for NUMA, NFS mounts, SMART disks, and PMDAs."},
        {"macro": "{$PCPWS.LLD.LIFETIME}", "value": "7d", "description": "Retention period for lost discovered resources."},
        {"macro": "{$PCPWS.HISTORY.FAST}", "value": "60d", "description": "History retention for fast (1s) metrics."},
        {"macro": "{$PCPWS.HISTORY.SLOW}", "value": "60d", "description": "History retention for slow (30s) metrics."},
        {"macro": "{$PCPWS.TRENDS}", "value": "1095d", "description": "Trends retention period (3 years)."},
    ]

    return {
        "zabbix_export": {
            "version": "7.0",
            "template_groups": [{"uuid": uid("group:Templates/Operating systems"), "name": "Templates/Operating systems"}],
            "templates": [
                {
                    "uuid": u(f"template:{TEMPLATE_NAME}"),
                    "template": thost,
                    "name": tname,
                    "description": (
                        "Linux workstation PCP telemetry via zabbix-agent2-plugin-pcp, including on-demand "
                        "NFSv4/RDMA client mount LLD, NUMA, SMART, Zswap, and PMDA health."
                    ),
                    "vendor": {"name": "technomagniaque", "version": "7.0-0"},
                    "groups": [{"name": "Templates/Operating systems"}],
                    "items": items,
                    "discovery_rules": discovery_rules,
                    "macros": macros,
                    "tags": [
                        {"tag": "class", "value": "os"},
                        {"tag": "target", "value": "linux-workstation-pcp"},
                        {"tag": "collector", "value": "zabbix-agent2-plugin-pcp"},
                    ],
                }
            ],
        }
    }


def add_collector_dependencies(doc: dict, root_keys: tuple, root_names: tuple) -> None:
    """Make every trigger outside the collector-health ones depend on the
    collector-down triggers, so a pmcd or exporter outage raises one problem
    instead of leaving stale problems open next to it."""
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
                if t["name"] not in names and not t.get("dependencies"):
                    t["dependencies"] = [dict(d) for d in deps]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--active", action="store_true", help="Generate/check the active-checks variant")
    ap.add_argument("--all", action="store_true", help="Generate/check both passive and active variants")
    ap.add_argument("--output", type=pathlib.Path, default=None)
    args = ap.parse_args()
    if args.all and (args.active or args.output is not None):
        ap.error("--all cannot be combined with --active or --output")

    targets = (
        [(False, OUT_PATH), (True, OUT_PATH_ACTIVE)]
        if args.all
        else [(args.active, args.output or (OUT_PATH_ACTIVE if args.active else OUT_PATH))]
    )
    for is_active, out_path in targets:
        doc = build(active=is_active)
        add_collector_dependencies(doc, ("pcp.ws.collector.pmcd.ok",), ("PCP Workstation: pmcd unreachable by Agent 2 plugin",))
        rendered = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)
        if args.check:
            if not out_path.is_file() or out_path.read_text(encoding="utf-8") != rendered:
                print(f"DRIFT: {out_path}", file=sys.stderr)
                return 1
            print(f"OK: {out_path.name} matches generator")
        else:
            out_path.write_text(rendered, encoding="utf-8")
            print(f"Wrote {out_path} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
