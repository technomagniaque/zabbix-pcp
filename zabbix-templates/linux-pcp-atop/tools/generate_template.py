#!/usr/bin/env python3
"""Deterministic generator for Linux atop-style Performance by PCP and Zabbix agent 2."""
from __future__ import annotations

import argparse
import pathlib
import sys
import uuid
import yaml

NS = uuid.UUID("9c2e1f44-6b7a-48c3-9a11-5e4d3c2b1a09")
EXPORT_VERSION = "7.0"
TEMPLATE_NAME = "Linux atop-style Performance by PCP and Zabbix agent 2"
TEMPLATE_HOST_ACTIVE = f"{TEMPLATE_NAME} active"
TEMPLATE_NAME_ACTIVE = f"{TEMPLATE_NAME} (active)"
GROUP_NAME = "Templates/Operating systems"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "template_linux_pcp_atop_agent2.yaml"
OUT_PATH_ACTIVE = ROOT / "template_linux_pcp_atop_agent2_active.yaml"

FAST_MASTER = "pcp.fetch[atop-fast]"
SLOW_MASTER = "pcp.fetch[atop-slow]"

JS_CPU_TOTAL = """
var d = JSON.parse(value);
var idle = (d.metrics || {})['kernel.cpu.util.idle'];
if (idle === undefined) throw 'missing cpu idle';
return Math.round(Math.max(0, 100 - idle) * 100) / 100;
"""

JS_MEM_AVAIL_PCT = """
var d = JSON.parse(value);
var m = d.metrics || {};
var avail = m['mem.util.available'];
var total = m['mem.physmem'];
if (avail === undefined || !total || total <= 0) throw 'missing mem';
return Math.round((avail / total) * 10000) / 100;
"""

JS_TOP_CPU = """
var d = JSON.parse(value);
var m = (d.metrics || {})['proc.hog.cpu'] || {};
var rows = Object.keys(m).map(function (k) { return [k, Number(m[k])]; })
  .filter(function (e) { return e[1] > 0; })
  .sort(function (a, b) { return b[1] - a[1]; });
if (!rows.length) return 'none';
return rows.slice(0, 5).map(function (e, i) {
  return (i + 1) + '. ' + e[1].toFixed(2) + '% ' + e[0];
}).join('\\n');
"""

JS_TOP_MEM = """
var d = JSON.parse(value);
var m = (d.metrics || {})['proc.hog.mem'] || {};
var rows = Object.keys(m).map(function (k) { return [k, Number(m[k])]; })
  .filter(function (e) { return e[1] > 0; })
  .sort(function (a, b) { return b[1] - a[1]; });
if (!rows.length) return 'none';
return rows.slice(0, 5).map(function (e, i) {
  return (i + 1) + '. ' + Math.round(e[1] / 1024) + ' MiB ' + e[0];
}).join('\\n');
"""


def uid(seed: str, *, active: bool = False) -> str:
    actual = f"active:{seed}" if active else seed
    raw = bytearray(uuid.uuid5(NS, actual).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


def ref(key: str, template_name: str = TEMPLATE_NAME) -> str:
    return f"/{template_name}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jp(path: str, discard: bool = True) -> dict:
    s: dict = {"type": "JSONPATH", "parameters": [path]}
    if discard:
        s["error_handler"] = "DISCARD_VALUE"
    return s


def js_or_discard(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"}]


def mult(factor: str) -> dict:
    return {"type": "MULTIPLIER", "parameters": [factor]}


def heartbeat(period: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}


def dep_ref(tr: dict) -> dict:
    return {"name": tr["name"], "expression": tr["expression"]}


def dep_item(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$ATOP.HISTORY.FAST}",
    trends: str = "{$ATOP.TRENDS}",
    comp: str = "system",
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
        "tags": tags(("component", comp), ("collector", "pcp")),
    }
    if units:
        it["units"] = units
    if triggers:
        it["triggers"] = triggers
    return it


def proto(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$ATOP.HISTORY.FAST}",
    comp: str = "system",
    triggers: list[dict] | None = None,
    active: bool = False,
) -> dict:
    p: dict = {
        "uuid": uid(f"proto:{key}", active=active),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "value_type": value_type,
        "history": history,
        "trends": "0" if value_type in ("TEXT", "CHAR") else "{$ATOP.TRENDS}",
        "description": description,
        "master_item": {"key": master_key},
        "preprocessing": pre,
        "tags": tags(("component", comp), ("collector", "pcp")),
    }
    if units:
        p["units"] = units
    if triggers:
        p["trigger_prototypes"] = triggers
    return p


def trig(
    seed: str,
    name: str,
    expr: str,
    prio: str,
    desc: str,
    *,
    opdata: str = "{ITEM.LASTVALUE1}",
    scope: str = "performance",
    deps: list[dict] | None = None,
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
    if deps:
        t["dependencies"] = deps
    return t


def build(*, active: bool = False) -> dict:
    thost = TEMPLATE_HOST_ACTIVE if active else TEMPLATE_NAME
    tname = TEMPLATE_NAME_ACTIVE if active else TEMPLATE_NAME
    master_type = "ZABBIX_ACTIVE" if active else "ZABBIX_PASSIVE"

    def u(seed: str) -> str:
        return uid(seed, active=active)

    def r(key: str) -> str:
        return ref(key, thost)

    def mk_trig(
        seed: str,
        name: str,
        expr: str,
        prio: str,
        desc: str,
        *,
        opdata: str = "{ITEM.LASTVALUE1}",
        scope: str = "performance",
        deps: list[dict] | None = None,
    ) -> dict:
        return trig(seed, name, expr, prio, desc, opdata=opdata, scope=scope, deps=deps, active=active)

    def mk_dep(
        key: str,
        name: str,
        master_key: str,
        pre: list[dict],
        description: str,
        *,
        units: str = "",
        value_type: str = "FLOAT",
        history: str = "{$ATOP.HISTORY.FAST}",
        trends: str = "{$ATOP.TRENDS}",
        comp: str = "system",
        triggers: list[dict] | None = None,
    ) -> dict:
        return dep_item(
            key, name, master_key, pre, description,
            units=units, value_type=value_type, history=history, trends=trends,
            comp=comp, triggers=triggers, active=active,
        )

    def mk_proto(
        key: str,
        name: str,
        master_key: str,
        pre: list[dict],
        description: str,
        *,
        units: str = "",
        value_type: str = "FLOAT",
        history: str = "{$ATOP.HISTORY.FAST}",
        comp: str = "system",
        triggers: list[dict] | None = None,
    ) -> dict:
        return proto(
            key, name, master_key, pre, description,
            units=units, value_type=value_type, history=history,
            comp=comp, triggers=triggers, active=active,
        )

    tr_pmcd = mk_trig(
        "pmcd_down",
        "PCP atop: pmcd unreachable by Agent 2 plugin",
        f"max({r('pcp.atop.collector.pmcd.ok')},30s)=0",
        "HIGH",
        "zabbix-agent2-plugin-pcp cannot fetch from local pmcd.",
        opdata="pmcd_ok={ITEM.LASTVALUE1}",
        scope="availability",
    )
    deps_pmcd = [dep_ref(tr_pmcd)]

    tr_cpu_high = mk_trig(
        "cpu_high",
        "PCP atop: CPU utilization high (>{$ATOP.CPU.WARN}%)",
        f"min({r('pcp.atop.cpu.util.total')},3m)>{{$ATOP.CPU.WARN}}",
        "WARNING",
        "Total CPU utilization stayed above {$ATOP.CPU.WARN}% for 3 minutes.",
        opdata="{ITEM.LASTVALUE1}%",
        deps=deps_pmcd,
    )
    tr_iowait_high = mk_trig(
        "iowait_high",
        "PCP atop: CPU I/O wait high (>{$ATOP.IOWAIT.WARN}%)",
        f"min({r('pcp.atop.cpu.util.wait')},3m)>{{$ATOP.IOWAIT.WARN}}",
        "WARNING",
        "CPU time spent waiting on block I/O stayed above {$ATOP.IOWAIT.WARN}% for 3 minutes.",
        opdata="{ITEM.LASTVALUE1}%",
        deps=deps_pmcd,
    )
    tr_load_high = mk_trig(
        "load_high",
        "PCP atop: Load average high per CPU",
        f"min({r('pcp.atop.load.1m')},5m)>(last({r('pcp.atop.hinv.ncpu')})*{{$ATOP.LOAD.PER_CPU.WARN}})",
        "WARNING",
        "1-minute load average exceeded {$ATOP.LOAD.PER_CPU.WARN} * CPU cores for 5 minutes.",
        opdata="load={ITEM.LASTVALUE1}, ncpu={ITEM.LASTVALUE2}",
        deps=deps_pmcd,
    )
    tr_mem_low = mk_trig(
        "mem_avail_low",
        "PCP atop: Available memory critically low (<{$ATOP.MEM.AVAIL.PCT.CRIT}%)",
        f"max({r('pcp.atop.mem.available.pct')},3m)<{{$ATOP.MEM.AVAIL.PCT.CRIT}}",
        "HIGH",
        "Available Linux memory stayed below {$ATOP.MEM.AVAIL.PCT.CRIT}% of physical RAM for 3 minutes.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=deps_pmcd,
    )
    tr_swap_active = mk_trig(
        "swap_out_active",
        "PCP atop: Active swap page-out activity",
        f"min({r('pcp.atop.swap.pagesout')},3m)>{{$ATOP.SWAP.OUT.WARN}}",
        "WARNING",
        "Sustained swap page-out rate exceeded {$ATOP.SWAP.OUT.WARN}/s for 3 minutes.",
        opdata="{ITEM.LASTVALUE1} pages/s",
        scope="capacity",
        deps=deps_pmcd,
    )
    tr_psi_cpu = mk_trig(
        "psi_cpu_high",
        "PCP atop: CPU PSI pressure elevated",
        f"min({r('pcp.atop.psi.cpu.some.10s')},3m)>{{$ATOP.PSI.CPU.WARN}}",
        "WARNING",
        "Linux PSI cpu some avg10 exceeded {$ATOP.PSI.CPU.WARN}% for 3 minutes.",
        opdata="cpu.some.avg10={ITEM.LASTVALUE1}%",
        deps=deps_pmcd,
    )
    tr_psi_mem = mk_trig(
        "psi_mem_full",
        "PCP atop: Memory PSI full stall critical",
        f"min({r('pcp.atop.psi.memory.full.10s')},1m)>{{$ATOP.PSI.MEM.CRIT}}",
        "HIGH",
        "Linux PSI memory full avg10 exceeded {$ATOP.PSI.MEM.CRIT}% for 1 minute (thrashing).",
        opdata="mem.full.avg10={ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=deps_pmcd,
    )
    tr_psi_io = mk_trig(
        "psi_io_full",
        "PCP atop: I/O PSI full stall critical",
        f"min({r('pcp.atop.psi.io.full.10s')},1m)>{{$ATOP.PSI.IO.CRIT}}",
        "HIGH",
        "Linux PSI io full avg10 exceeded {$ATOP.PSI.IO.CRIT}% for 1 minute.",
        opdata="io.full.avg10={ITEM.LASTVALUE1}%",
        deps=deps_pmcd,
    )
    tr_proc_blocked = mk_trig(
        "proc_blocked",
        "PCP atop: Uninterruptible (D-state) processes elevated",
        f"min({r('pcp.atop.proc.blocked')},3m)>{{$ATOP.PROC.BLOCKED.WARN}}",
        "WARNING",
        "Number of processes blocked in uninterruptible I/O wait exceeded {$ATOP.PROC.BLOCKED.WARN} for 3 minutes.",
        opdata="blocked={ITEM.LASTVALUE1}",
        deps=deps_pmcd,
    )
    tr_proc_defunct = mk_trig(
        "proc_defunct",
        "PCP atop: Zombie processes accumulated",
        f"min({r('pcp.atop.proc.defunct')},5m)>{{$ATOP.PROC.ZOMBIE.WARN}}",
        "INFO",
        "Number of zombie (defunct) processes exceeded {$ATOP.PROC.ZOMBIE.WARN} for 5 minutes.",
        opdata="zombies={ITEM.LASTVALUE1}",
        scope="availability",
        deps=deps_pmcd,
    )

    items: list[dict] = [
        {
            "uuid": u(f"item:{FAST_MASTER}"),
            "name": "PCP atop (1s): Fast metrics JSON",
            "type": master_type,
            "key": FAST_MASTER,
            "delay": "{$ATOP.FAST.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling atop-fast PCP profile over local libpcp Unix socket (0 forks/s).",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        {
            "uuid": u(f"item:{SLOW_MASTER}"),
            "name": "PCP atop (30s): Slow metrics JSON",
            "type": master_type,
            "key": SLOW_MASTER,
            "delay": "{$ATOP.SLOW.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling atop-slow PCP profile (hardware inventory, NIC link speed, top process hogs).",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        mk_dep(
            "pcp.atop.collector.pmcd.ok",
            "PCP atop: pmcd connection OK",
            FAST_MASTER,
            [jp("$.pmcd_ok", discard=False)],
            "1 when zabbix-agent2-plugin-pcp fetches successfully from local pmcd, 0 otherwise.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_pmcd],
        ),
        mk_dep(
            "pcp.atop.collector.fetch_ms",
            "PCP atop (1s): Fetch duration",
            FAST_MASTER,
            [jp("$.fetch_ms")],
            "Round-trip duration of the atomic pmFetchHighRes call in milliseconds.",
            units="ms",
            comp="health",
        ),
        mk_dep(
            "pcp.atop.cpu.util.total",
            "PCP atop (1s): CPU utilization total",
            FAST_MASTER,
            js_or_discard(JS_CPU_TOTAL),
            "Total non-idle CPU percentage across all cores (100 - kernel.cpu.util.idle).",
            units="%",
            comp="cpu",
            triggers=[tr_cpu_high],
        ),
        mk_dep(
            "pcp.atop.mem.available.pct",
            "PCP atop (1s): Memory available %",
            FAST_MASTER,
            js_or_discard(JS_MEM_AVAIL_PCT),
            "Percentage of physical memory available without swapping.",
            units="%",
            comp="memory",
            triggers=[tr_mem_low],
        ),
        mk_dep(
            "pcp.atop.hinv.ncpu",
            "PCP atop (30s): Logical CPU count",
            SLOW_MASTER,
            [jp("$.metrics['hinv.ncpu']"), heartbeat("{$ATOP.LLD.HEARTBEAT}")],
            "Number of logical CPUs reported by PCP.",
            value_type="UNSIGNED",
            history="{$ATOP.HISTORY.SLOW}",
            comp="inventory",
        ),
        mk_dep(
            "pcp.atop.hinv.ndisk",
            "PCP atop (30s): Block disk count",
            SLOW_MASTER,
            [jp("$.metrics['hinv.ndisk']"), heartbeat("{$ATOP.LLD.HEARTBEAT}")],
            "Number of block disk devices reported by PCP.",
            value_type="UNSIGNED",
            history="{$ATOP.HISTORY.SLOW}",
            comp="inventory",
        ),
        mk_dep(
            "pcp.atop.hinv.ninterface",
            "PCP atop (30s): Network interface count",
            SLOW_MASTER,
            [jp("$.metrics['hinv.ninterface']"), heartbeat("{$ATOP.LLD.HEARTBEAT}")],
            "Number of network interfaces reported by PCP.",
            value_type="UNSIGNED",
            history="{$ATOP.HISTORY.SLOW}",
            comp="inventory",
        ),
        mk_dep(
            "pcp.atop.kernel.uptime",
            "PCP atop (30s): System uptime",
            SLOW_MASTER,
            [jp("$.metrics['kernel.all.uptime']")],
            "Kernel uptime in seconds.",
            units="uptime",
            value_type="UNSIGNED",
            history="{$ATOP.HISTORY.SLOW}",
            comp="system",
        ),
        mk_dep(
            "pcp.atop.proc.top_cpu",
            "PCP atop (30s): Top 5 CPU consumers",
            SLOW_MASTER,
            js_or_discard(JS_TOP_CPU),
            "Top 5 processes ranked by proc.hog.cpu (% average CPU since process start, 0 forks).",
            value_type="TEXT",
            history="{$ATOP.HISTORY.SLOW}",
            comp="process",
        ),
        mk_dep(
            "pcp.atop.proc.top_mem",
            "PCP atop (30s): Top 5 memory consumers",
            SLOW_MASTER,
            js_or_discard(JS_TOP_MEM),
            "Top 5 processes ranked by proc.hog.mem (RSS + swap in MiB, 0 forks).",
            value_type="TEXT",
            history="{$ATOP.HISTORY.SLOW}",
            comp="process",
        ),
    ]

    fast_scalars = [
        ("pcp.atop.cpu.util.user", "PCP atop (1s): CPU user", "kernel.cpu.util.user", "%", "FLOAT", "cpu", 1, "User-space CPU utilization %."),
        ("pcp.atop.cpu.util.nice", "PCP atop (1s): CPU nice", "kernel.cpu.util.nice", "%", "FLOAT", "cpu", 1, "Niced user-space CPU utilization %."),
        ("pcp.atop.cpu.util.sys", "PCP atop (1s): CPU system", "kernel.cpu.util.sys", "%", "FLOAT", "cpu", 1, "Kernel system CPU utilization %."),
        ("pcp.atop.cpu.util.idle", "PCP atop (1s): CPU idle", "kernel.cpu.util.idle", "%", "FLOAT", "cpu", 1, "Idle CPU utilization %."),
        ("pcp.atop.cpu.util.wait", "PCP atop (1s): CPU I/O wait", "kernel.cpu.util.wait", "%", "FLOAT", "cpu", 1, "I/O wait CPU utilization %."),
        ("pcp.atop.cpu.util.intr", "PCP atop (1s): CPU IRQ/softirq", "kernel.cpu.util.intr", "%", "FLOAT", "cpu", 1, "Hardware and software interrupt CPU utilization %."),
        ("pcp.atop.cpu.util.steal", "PCP atop (1s): CPU steal", "kernel.cpu.util.steal", "%", "FLOAT", "cpu", 1, "Hypervisor CPU steal utilization %."),
        ("pcp.atop.kernel.intr", "PCP atop (1s): Hardware interrupts/s", "kernel.all.intr", "/s", "FLOAT", "cpu", 1, "System-wide hardware interrupts per second."),
        ("pcp.atop.mem.total", "PCP atop (1s): Memory total", "mem.physmem", "B", "UNSIGNED", "memory", 1024, "Total physical memory in bytes."),
        ("pcp.atop.mem.used", "PCP atop (1s): Memory used", "mem.util.used", "B", "UNSIGNED", "memory", 1024, "Used physical memory in bytes."),
        ("pcp.atop.mem.free", "PCP atop (1s): Memory free", "mem.util.free", "B", "UNSIGNED", "memory", 1024, "Completely unused physical memory in bytes."),
        ("pcp.atop.mem.cached", "PCP atop (1s): Page cache", "mem.util.cached", "B", "UNSIGNED", "memory", 1024, "Filesystem page cache memory in bytes."),
        ("pcp.atop.mem.buffers", "PCP atop (1s): Buffers", "mem.util.bufmem", "B", "UNSIGNED", "memory", 1024, "Kernel block buffer memory in bytes."),
        ("pcp.atop.mem.available", "PCP atop (1s): Memory available", "mem.util.available", "B", "UNSIGNED", "memory", 1024, "Estimate of memory available for starting new applications."),
        ("pcp.atop.mem.committed", "PCP atop (1s): Committed_AS", "mem.util.committed_AS", "B", "UNSIGNED", "memory", 1024, "Total virtual memory committed by processes."),
        ("pcp.atop.mem.commit_limit", "PCP atop (1s): CommitLimit", "mem.util.commitLimit", "B", "UNSIGNED", "memory", 1024, "Kernel overcommit memory limit."),
        ("pcp.atop.mem.pgpgin", "PCP atop (1s): Pages paged in/s", "mem.vmstat.pgpgin", "/s", "FLOAT", "memory", 1, "VM blocks paged in per second."),
        ("pcp.atop.mem.pgpgout", "PCP atop (1s): Pages paged out/s", "mem.vmstat.pgpgout", "/s", "FLOAT", "memory", 1, "VM blocks paged out per second."),
        ("pcp.atop.swap.total", "PCP atop (1s): Swap total", "swap.length", "B", "UNSIGNED", "memory", 1, "Total swap space in bytes."),
        ("pcp.atop.swap.free", "PCP atop (1s): Swap free", "swap.free", "B", "UNSIGNED", "memory", 1, "Free swap space in bytes."),
        ("pcp.atop.swap.pagesin", "PCP atop (1s): Swap pages in/s", "swap.pagesin", "/s", "FLOAT", "memory", 1, "Pages swapped in per second."),
        ("pcp.atop.swap.pagesout", "PCP atop (1s): Swap pages out/s", "swap.pagesout", "/s", "FLOAT", "memory", 1, "Pages swapped out per second."),
        ("pcp.atop.proc.total", "PCP atop (1s): Processes total", "proc.nprocs", "", "UNSIGNED", "process", 1, "Total number of processes."),
        ("pcp.atop.proc.runnable", "PCP atop (1s): Processes runnable (R)", "proc.runq.runnable", "", "UNSIGNED", "process", 1, "Runnable processes."),
        ("pcp.atop.proc.blocked", "PCP atop (1s): Processes uninterruptible (D)", "proc.runq.blocked", "", "UNSIGNED", "process", 1, "Processes blocked in uninterruptible sleep."),
        ("pcp.atop.proc.sleeping", "PCP atop (1s): Processes sleeping (S)", "proc.runq.sleeping", "", "UNSIGNED", "process", 1, "Interruptible sleeping processes."),
        ("pcp.atop.proc.stopped", "PCP atop (1s): Processes stopped (T)", "proc.runq.stopped", "", "UNSIGNED", "process", 1, "Stopped/traced processes."),
        ("pcp.atop.proc.swapped", "PCP atop (1s): Processes idle/swapped (I)", "proc.runq.swapped", "", "UNSIGNED", "process", 1, "Idle kernel threads / swapped processes."),
        ("pcp.atop.proc.defunct", "PCP atop (1s): Processes zombie (Z)", "proc.runq.defunct", "", "UNSIGNED", "process", 1, "Zombie (defunct) processes."),
        ("pcp.atop.rpc.client.ops", "PCP atop (1s): RPC client calls/s", "rpc.client.rpccnt", "/s", "FLOAT", "nfs", 1, "NFS/RPC client calls per second."),
        ("pcp.atop.rpc.client.retrans", "PCP atop (1s): RPC client retransmits/s", "rpc.client.rpcretrans", "/s", "FLOAT", "nfs", 1, "NFS/RPC client retransmissions per second."),
        ("pcp.atop.rpc.server.ops", "PCP atop (1s): RPC server calls/s", "rpc.server.rpccnt", "/s", "FLOAT", "nfs", 1, "NFS/RPC server calls per second."),
        ("pcp.atop.rpc.server.errors", "PCP atop (1s): RPC server errors/s", "rpc.server.rpcerr", "/s", "FLOAT", "nfs", 1, "NFS/RPC server errors per second."),
        ("pcp.atop.rpc.server.read", "PCP atop (1s): NFS server read bytes/s", "rpc.server.io_read", "B/s", "FLOAT", "nfs", 1, "NFS/RPC server read throughput."),
        ("pcp.atop.rpc.server.write", "PCP atop (1s): NFS server write bytes/s", "rpc.server.io_write", "B/s", "FLOAT", "nfs", 1, "NFS/RPC server write throughput."),
    ]
    trig_map = {
        "pcp.atop.cpu.util.wait": [tr_iowait_high],
        "pcp.atop.swap.pagesout": [tr_swap_active],
        "pcp.atop.proc.blocked": [tr_proc_blocked],
        "pcp.atop.proc.defunct": [tr_proc_defunct],
    }
    for key, name, metric, units, vt, comp, scale, desc in fast_scalars:
        pre = [jp(f"$.metrics['{metric}']")]
        if scale != 1:
            pre.append(mult(str(scale)))
        items.append(mk_dep(key, name, FAST_MASTER, pre, desc, units=units, value_type=vt, comp=comp, triggers=trig_map.get(key)))

    indom_scalars = [
        ("pcp.atop.load.1m", "PCP atop (1s): Load average 1m", "kernel.all.load", "1 minute", "", "cpu", [tr_load_high], "1-minute system load average."),
        ("pcp.atop.load.5m", "PCP atop (1s): Load average 5m", "kernel.all.load", "5 minute", "", "cpu", None, "5-minute system load average."),
        ("pcp.atop.load.15m", "PCP atop (1s): Load average 15m", "kernel.all.load", "15 minute", "", "cpu", None, "15-minute system load average."),
        ("pcp.atop.psi.cpu.some.10s", "PCP atop (1s): PSI CPU some (10s)", "kernel.all.pressure.cpu.some.avg", "10 second", "%", "psi", [tr_psi_cpu], "PSI CPU some 10s average."),
        ("pcp.atop.psi.cpu.some.60s", "PCP atop (1s): PSI CPU some (60s)", "kernel.all.pressure.cpu.some.avg", "1 minute", "%", "psi", None, "PSI CPU some 1m average."),
        ("pcp.atop.psi.memory.some.10s", "PCP atop (1s): PSI Memory some (10s)", "kernel.all.pressure.memory.some.avg", "10 second", "%", "psi", None, "PSI memory some 10s average."),
        ("pcp.atop.psi.memory.full.10s", "PCP atop (1s): PSI Memory full (10s)", "kernel.all.pressure.memory.full.avg", "10 second", "%", "psi", [tr_psi_mem], "PSI memory full 10s average."),
        ("pcp.atop.psi.io.some.10s", "PCP atop (1s): PSI I/O some (10s)", "kernel.all.pressure.io.some.avg", "10 second", "%", "psi", None, "PSI I/O some 10s average."),
        ("pcp.atop.psi.io.full.10s", "PCP atop (1s): PSI I/O full (10s)", "kernel.all.pressure.io.full.avg", "10 second", "%", "psi", [tr_psi_io], "PSI I/O full 10s average."),
    ]
    for key, name, metric, inst, units, comp, trs, desc in indom_scalars:
        items.append(mk_dep(key, name, FAST_MASTER, [jp(f"$.metrics['{metric}']['{inst}']")], desc, units=units, comp=comp, triggers=trs))

    inst = "{#PCP.INST}"

    # Trigger prototypes
    tr_disk_util = mk_trig(
        "disk_util_high",
        f"PCP atop Disk [{inst}]: Utilization high (>{{$ATOP.DISK.UTIL.WARN}}%)",
        f"min({r(f'pcp.atop.disk.util[{inst}]')},3m)>{{$ATOP.DISK.UTIL.WARN}}",
        "WARNING",
        "Disk busy percentage exceeded {$ATOP.DISK.UTIL.WARN}% for 3 minutes.",
        opdata="{ITEM.LASTVALUE1}%",
        deps=deps_pmcd,
    )
    tr_disk_await = mk_trig(
        "disk_await_high",
        f"PCP atop Disk [{inst}]: Latency await high (>{{$ATOP.DISK.AWAIT.WARN}} ms)",
        f"min({r(f'pcp.atop.disk.await[{inst}]')},3m)>{{$ATOP.DISK.AWAIT.WARN}}",
        "WARNING",
        "Average block device I/O await latency exceeded {$ATOP.DISK.AWAIT.WARN} ms for 3 minutes.",
        opdata="{ITEM.LASTVALUE1} ms",
        deps=deps_pmcd,
    )
    tr_net_err = mk_trig(
        "net_errors",
        f"PCP atop NIC [{inst}]: Interface errors detected",
        f"min({r(f'pcp.atop.net.in.errors[{inst}]')},1m)>0 or min({r(f'pcp.atop.net.out.errors[{inst}]')},1m)>0",
        "WARNING",
        "Network interface sustained RX or TX hardware/driver errors over 1 minute.",
        opdata="rx={ITEM.LASTVALUE1}/s tx={ITEM.LASTVALUE2}/s",
        scope="availability",
        deps=deps_pmcd,
    )
    tr_net_drop = mk_trig(
        "net_drops",
        f"PCP atop NIC [{inst}]: Packet drops detected",
        f"min({r(f'pcp.atop.net.in.drops[{inst}]')},1m)>{{$ATOP.NET.DROPS.WARN}} or min({r(f'pcp.atop.net.out.drops[{inst}]')},1m)>{{$ATOP.NET.DROPS.WARN}}",
        "WARNING",
        "Network interface packet drops exceeded {$ATOP.NET.DROPS.WARN}/s over 1 minute.",
        opdata="rx={ITEM.LASTVALUE1}/s tx={ITEM.LASTVALUE2}/s",
        deps=deps_pmcd,
    )

    discovery_rules = [
        {
            "uuid": u("lld:percpu"),
            "name": "PCP atop per-CPU core discovery",
            "type": master_type,
            "key": "pcp.discovery[kernel.percpu.cpu.user]",
            "delay": "{$ATOP.LLD.INTERVAL}",
            "lifetime": "{$ATOP.LLD.LIFETIME}",
            "description": "Discovers logical CPU cores from kernel.percpu metrics.",
            "item_prototypes": [
                mk_proto(f"pcp.atop.percpu.user[{inst}]", f"PCP atop CPU [{inst}] (1s): User", FAST_MASTER,
                         [jp(f"$.metrics['kernel.percpu.cpu.user']['{inst}']"), mult("0.1")],
                         "Per-core user CPU utilization %.", units="%", comp="cpu"),
                mk_proto(f"pcp.atop.percpu.sys[{inst}]", f"PCP atop CPU [{inst}] (1s): System", FAST_MASTER,
                         [jp(f"$.metrics['kernel.percpu.cpu.sys']['{inst}']"), mult("0.1")],
                         "Per-core kernel system CPU utilization %.", units="%", comp="cpu"),
                mk_proto(f"pcp.atop.percpu.wait[{inst}]", f"PCP atop CPU [{inst}] (1s): I/O wait", FAST_MASTER,
                         [jp(f"$.metrics['kernel.percpu.cpu.wait.total']['{inst}']"), mult("0.1")],
                         "Per-core I/O wait CPU utilization %.", units="%", comp="cpu"),
                mk_proto(f"pcp.atop.percpu.idle[{inst}]", f"PCP atop CPU [{inst}] (1s): Idle", FAST_MASTER,
                         [jp(f"$.metrics['kernel.percpu.cpu.idle']['{inst}']"), mult("0.1")],
                         "Per-core idle CPU utilization %.", units="%", comp="cpu"),
            ],
        },
        {
            "uuid": u("lld:disk_dev"),
            "name": "PCP atop physical/NVMe disk discovery",
            "type": master_type,
            "key": "pcp.discovery[disk.dev.read]",
            "delay": "{$ATOP.LLD.INTERVAL}",
            "lifetime": "{$ATOP.LLD.LIFETIME}",
            "filter": {
                "evaltype": "AND",
                "conditions": [
                    {"macro": inst, "value": "{$ATOP.DISK.FILTER.MATCHES}", "formulaid": "A"},
                    {"macro": inst, "value": "{$ATOP.DISK.FILTER.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
                ],
            },
            "description": "Discovers physical block / NVMe devices from disk.dev.read.",
            "item_prototypes": [
                mk_proto(f"pcp.atop.disk.read_iops[{inst}]", f"PCP atop Disk [{inst}] (1s): Read IOPS", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.read']['{inst}']")], "Read operations per second.", units="/s", comp="storage"),
                mk_proto(f"pcp.atop.disk.write_iops[{inst}]", f"PCP atop Disk [{inst}] (1s): Write IOPS", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.write']['{inst}']")], "Write operations per second.", units="/s", comp="storage"),
                mk_proto(f"pcp.atop.disk.read_bps[{inst}]", f"PCP atop Disk [{inst}] (1s): Read throughput", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.read_bytes']['{inst}']"), mult("1024")], "Read bytes per second.", units="B/s", comp="storage"),
                mk_proto(f"pcp.atop.disk.write_bps[{inst}]", f"PCP atop Disk [{inst}] (1s): Write throughput", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.write_bytes']['{inst}']"), mult("1024")], "Write bytes per second.", units="B/s", comp="storage"),
                mk_proto(f"pcp.atop.disk.await[{inst}]", f"PCP atop Disk [{inst}] (1s): Average await", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.await']['{inst}']")], "Average I/O wait+service time in ms.",
                         units="ms", comp="storage", triggers=[tr_disk_await]),
                mk_proto(f"pcp.atop.disk.r_await[{inst}]", f"PCP atop Disk [{inst}] (1s): Read await", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.r_await']['{inst}']")], "Average read latency in ms.", units="ms", comp="storage"),
                mk_proto(f"pcp.atop.disk.w_await[{inst}]", f"PCP atop Disk [{inst}] (1s): Write await", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.w_await']['{inst}']")], "Average write latency in ms.", units="ms", comp="storage"),
                mk_proto(f"pcp.atop.disk.util[{inst}]", f"PCP atop Disk [{inst}] (1s): Busy %", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.util']['{inst}']")], "Percentage of time device was busy.",
                         units="%", comp="storage", triggers=[tr_disk_util]),
                mk_proto(f"pcp.atop.disk.avg_qlen[{inst}]", f"PCP atop Disk [{inst}] (1s): Avg queue length", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.avg_qlen']['{inst}']")], "Average request queue depth.", comp="storage"),
                mk_proto(f"pcp.atop.disk.inflight[{inst}]", f"PCP atop Disk [{inst}] (1s): Inflight I/Os", FAST_MASTER,
                         [jp(f"$.metrics['disk.dev.inflight']['{inst}']")], "Currently active I/O requests.", value_type="UNSIGNED", comp="storage"),
            ],
            "graph_prototypes": [
                {
                    "uuid": u("graph:disk_tp"),
                    "name": f"PCP atop Disk [{inst}]: Throughput & Utilization",
                    "graph_items": [
                        {"color": "1A7C11", "item": {"host": thost, "key": f"pcp.atop.disk.read_bps[{inst}]"}},
                        {"sortorder": "1", "color": "2774A4", "item": {"host": thost, "key": f"pcp.atop.disk.write_bps[{inst}]"}},
                        {"sortorder": "2", "color": "F63100", "item": {"host": thost, "key": f"pcp.atop.disk.util[{inst}]"}},
                    ],
                },
            ],
        },
        {
            "uuid": u("lld:disk_dm"),
            "name": "PCP atop LVM / Device Mapper discovery",
            "type": master_type,
            "key": "pcp.discovery[disk.dm.read]",
            "delay": "{$ATOP.LLD.INTERVAL}",
            "lifetime": "{$ATOP.LLD.LIFETIME}",
            "description": "Discovers device-mapper / LVM logical volumes when present (empty with 0 errors otherwise).",
            "item_prototypes": [
                mk_proto(f"pcp.atop.dm.read_iops[{inst}]", f"PCP atop DM [{inst}] (1s): Read IOPS", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.read']['{inst}']")], "DM read IOPS.", units="/s", comp="storage"),
                mk_proto(f"pcp.atop.dm.write_iops[{inst}]", f"PCP atop DM [{inst}] (1s): Write IOPS", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.write']['{inst}']")], "DM write IOPS.", units="/s", comp="storage"),
                mk_proto(f"pcp.atop.dm.read_bps[{inst}]", f"PCP atop DM [{inst}] (1s): Read throughput", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.read_bytes']['{inst}']"), mult("1024")], "DM read bytes/s.", units="B/s", comp="storage"),
                mk_proto(f"pcp.atop.dm.write_bps[{inst}]", f"PCP atop DM [{inst}] (1s): Write throughput", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.write_bytes']['{inst}']"), mult("1024")], "DM write bytes/s.", units="B/s", comp="storage"),
                mk_proto(f"pcp.atop.dm.await[{inst}]", f"PCP atop DM [{inst}] (1s): Average await", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.await']['{inst}']")], "DM average await latency in ms.", units="ms", comp="storage"),
                mk_proto(f"pcp.atop.dm.util[{inst}]", f"PCP atop DM [{inst}] (1s): Busy %", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.util']['{inst}']")], "DM busy percentage.", units="%", comp="storage"),
                mk_proto(f"pcp.atop.dm.avg_qlen[{inst}]", f"PCP atop DM [{inst}] (1s): Avg queue length", FAST_MASTER,
                         [jp(f"$.metrics['disk.dm.avg_qlen']['{inst}']")], "DM average queue length.", comp="storage"),
            ],
        },
        {
            "uuid": u("lld:net_if"),
            "name": "PCP atop network interface discovery",
            "type": master_type,
            "key": "pcp.discovery[network.interface.in.bytes]",
            "delay": "{$ATOP.LLD.INTERVAL}",
            "lifetime": "{$ATOP.LLD.LIFETIME}",
            "filter": {
                "evaltype": "AND",
                "conditions": [
                    {"macro": inst, "value": "{$ATOP.NET.FILTER.MATCHES}", "formulaid": "A"},
                    {"macro": inst, "value": "{$ATOP.NET.FILTER.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
                ],
            },
            "description": "Discovers network interfaces from network.interface metrics.",
            "item_prototypes": [
                mk_proto(f"pcp.atop.net.in.bps[{inst}]", f"PCP atop NIC [{inst}] (1s): Bits received/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.in.bytes']['{inst}']"), mult("8")], "Inbound traffic rate in bps.", units="bps", comp="network"),
                mk_proto(f"pcp.atop.net.out.bps[{inst}]", f"PCP atop NIC [{inst}] (1s): Bits sent/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.out.bytes']['{inst}']"), mult("8")], "Outbound traffic rate in bps.", units="bps", comp="network"),
                mk_proto(f"pcp.atop.net.in.pps[{inst}]", f"PCP atop NIC [{inst}] (1s): Packets received/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.in.packets']['{inst}']")], "Inbound packet rate.", units="pps", comp="network"),
                mk_proto(f"pcp.atop.net.out.pps[{inst}]", f"PCP atop NIC [{inst}] (1s): Packets sent/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.out.packets']['{inst}']")], "Outbound packet rate.", units="pps", comp="network"),
                mk_proto(f"pcp.atop.net.in.errors[{inst}]", f"PCP atop NIC [{inst}] (1s): RX errors/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.in.errors']['{inst}']")], "Inbound errors/s.", units="/s", comp="network", triggers=[tr_net_err]),
                mk_proto(f"pcp.atop.net.out.errors[{inst}]", f"PCP atop NIC [{inst}] (1s): TX errors/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.out.errors']['{inst}']")], "Outbound errors/s.", units="/s", comp="network"),
                mk_proto(f"pcp.atop.net.in.drops[{inst}]", f"PCP atop NIC [{inst}] (1s): RX drops/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.in.drops']['{inst}']")], "Inbound drops/s.", units="/s", comp="network", triggers=[tr_net_drop]),
                mk_proto(f"pcp.atop.net.out.drops[{inst}]", f"PCP atop NIC [{inst}] (1s): TX drops/s", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.out.drops']['{inst}']")], "Outbound drops/s.", units="/s", comp="network"),
                mk_proto(f"pcp.atop.net.up[{inst}]", f"PCP atop NIC [{inst}] (1s): Link up (IFF_UP)", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.up']['{inst}']")], "Administrative UP flag.", value_type="UNSIGNED", comp="network"),
                mk_proto(f"pcp.atop.net.running[{inst}]", f"PCP atop NIC [{inst}] (1s): Carrier running", FAST_MASTER,
                         [jp(f"$.metrics['network.interface.running']['{inst}']")], "Operational carrier running flag.", value_type="UNSIGNED", comp="network"),
                mk_proto(f"pcp.atop.net.speed[{inst}]", f"PCP atop NIC [{inst}] (30s): Link speed", SLOW_MASTER,
                         [jp(f"$.metrics['network.interface.baudrate']['{inst}']"), mult("8")], "Interface link speed in bps.",
                         units="bps", value_type="UNSIGNED", history="{$ATOP.HISTORY.SLOW}", comp="network"),
            ],
            "graph_prototypes": [
                {
                    "uuid": u("graph:net_tp"),
                    "name": f"PCP atop NIC [{inst}]: Traffic",
                    "graph_items": [
                        {"color": "1A7C11", "item": {"host": thost, "key": f"pcp.atop.net.in.bps[{inst}]"}},
                        {"sortorder": "1", "color": "2774A4", "item": {"host": thost, "key": f"pcp.atop.net.out.bps[{inst}]"}},
                    ],
                },
            ],
        },
        {
            "uuid": u("lld:nfs_mount"),
            "name": "PCP atop NFS client mount discovery",
            "type": master_type,
            "key": "pcp.discovery[nfsclient.bytes.read.server]",
            "delay": "{$ATOP.LLD.INTERVAL}",
            "lifetime": "{$ATOP.LLD.LIFETIME}",
            "description": "Discovers active NFS client mounts when nfsclient PMDA is enabled (empty with 0 errors otherwise).",
            "item_prototypes": [
                mk_proto(f"pcp.atop.nfs.read_bps[{inst}]", f"PCP atop NFS [{inst}] (1s): Read throughput", FAST_MASTER,
                         [jp(f"$.metrics['nfsclient.bytes.read.server']['{inst}']")], "NFS server read bytes/s.", units="B/s", comp="nfs"),
                mk_proto(f"pcp.atop.nfs.write_bps[{inst}]", f"PCP atop NFS [{inst}] (1s): Write throughput", FAST_MASTER,
                         [jp(f"$.metrics['nfsclient.bytes.write.server']['{inst}']")], "NFS server write bytes/s.", units="B/s", comp="nfs"),
            ],
        },
    ]

    macros = [
        {"macro": "{$ATOP.FAST.INTERVAL}", "value": "1s", "description": "Polling interval for fast atop-style telemetry."},
        {"macro": "{$ATOP.SLOW.INTERVAL}", "value": "30s", "description": "Polling interval for slow inventory and top consumers."},
        {"macro": "{$ATOP.LLD.INTERVAL}", "value": "1m", "description": "Low-level discovery interval for CPUs, disks, NICs, and mounts."},
        {"macro": "{$ATOP.LLD.LIFETIME}", "value": "7d", "description": "Retention period for lost discovered resources."},
        {"macro": "{$ATOP.LLD.HEARTBEAT}", "value": "1h", "description": "Discard-unchanged heartbeat for static hardware inventory."},
        {"macro": "{$ATOP.HISTORY.FAST}", "value": "60d", "description": "History retention for fast (1s) metrics."},
        {"macro": "{$ATOP.HISTORY.SLOW}", "value": "60d", "description": "History retention for slow (30s) metrics."},
        {"macro": "{$ATOP.TRENDS}", "value": "1095d", "description": "Trends retention period (3 years)."},
        {"macro": "{$ATOP.CPU.WARN}", "value": "90", "description": "Warning threshold (%) for total CPU utilization over 3m."},
        {"macro": "{$ATOP.IOWAIT.WARN}", "value": "25", "description": "Warning threshold (%) for CPU I/O wait over 3m."},
        {"macro": "{$ATOP.LOAD.PER_CPU.WARN}", "value": "1.5", "description": "Warning load1 / logical CPU multiplier over 5m."},
        {"macro": "{$ATOP.MEM.AVAIL.PCT.CRIT}", "value": "10", "description": "Critical threshold (%) for minimum available physical memory."},
        {"macro": "{$ATOP.SWAP.OUT.WARN}", "value": "50", "description": "Warning threshold (pages/s) for swap page-out activity."},
        {"macro": "{$ATOP.PSI.CPU.WARN}", "value": "25", "description": "Warning threshold (%) for PSI cpu.some.avg10."},
        {"macro": "{$ATOP.PSI.MEM.CRIT}", "value": "10", "description": "Critical threshold (%) for PSI memory.full.avg10."},
        {"macro": "{$ATOP.PSI.IO.CRIT}", "value": "25", "description": "Critical threshold (%) for PSI io.full.avg10."},
        {"macro": "{$ATOP.PROC.BLOCKED.WARN}", "value": "8", "description": "Warning threshold for uninterruptible D-state processes."},
        {"macro": "{$ATOP.PROC.ZOMBIE.WARN}", "value": "20", "description": "Info threshold for zombie (defunct) processes."},
        {"macro": "{$ATOP.DISK.UTIL.WARN}", "value": "90", "description": "Warning threshold (%) for disk busy utilization over 3m."},
        {"macro": "{$ATOP.DISK.AWAIT.WARN}", "value": "40", "description": "Warning threshold (ms) for disk average await latency over 3m."},
        {"macro": "{$ATOP.NET.DROPS.WARN}", "value": "10", "description": "Warning threshold (pkt/s) for NIC RX/TX drops."},
        {"macro": "{$ATOP.DISK.FILTER.MATCHES}", "value": ".*", "description": "Regex of physical block devices to discover."},
        {"macro": "{$ATOP.DISK.FILTER.NOT_MATCHES}", "value": "^(loop|ram|zram|sr)[0-9]*$", "description": "Regex of pseudo block devices to exclude."},
        {"macro": "{$ATOP.NET.FILTER.MATCHES}", "value": ".*", "description": "Regex of network interfaces to discover."},
        {"macro": "{$ATOP.NET.FILTER.NOT_MATCHES}", "value": "^lo$", "description": "Regex of network interfaces to exclude."},
    ]

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid(f"group:{GROUP_NAME}"), "name": GROUP_NAME}],
            "templates": [
                {
                    "uuid": u(f"template:{TEMPLATE_NAME}"),
                    "template": thost,
                    "name": tname,
                    "description": (
                        "atop-style Linux performance telemetry via zabbix-agent2-plugin-pcp (0 forks/s): "
                        "global and per-core CPU, load, memory/swap, PSI pressure, physical/NVMe and LVM/DM "
                        "disks, NICs, process state counters, top 5 CPU/RAM process consumers, and RPC/NFS."
                    ),
                    "vendor": {"name": "technomagniaque", "version": "7.0-1"},
                    "groups": [{"name": GROUP_NAME}],
                    "items": items,
                    "discovery_rules": discovery_rules,
                    "macros": macros,
                    "tags": [
                        {"tag": "class", "value": "os"},
                        {"tag": "target", "value": "linux-pcp-atop"},
                        {"tag": "collector", "value": "zabbix-agent2-plugin-pcp"},
                    ],
                }
            ],
        }
    }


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
        rendered = yaml.safe_dump(build(active=is_active), sort_keys=False, allow_unicode=True, width=1000)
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
