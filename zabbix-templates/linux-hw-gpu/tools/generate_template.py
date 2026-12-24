#!/usr/bin/env python3
"""Generate template_linux_hw_gpu_zabbix_agent.yaml (Zabbix 7.0+ export).

Generic, lab-independent hardware & AMD GPU telemetry template:
  - Export version 7.0 (compatible with Zabbix 7.0, 7.4 and 8.0)
  - Persistent collector (0 forks/s) read natively via vfs.file.contents / vfs.file.time
  - History retention controlled by macros (60d fast/slow, 1095d trends)
  - LLD for AMD GPUs, CPU cores, NVMe drives, extra hwmon thermal sensors, physical NICs and RDMA ports
  - Collector health items & triggers (nodata, stale file, stalled sequence)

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
OUTPUT = ROOT / "template_linux_hw_gpu_zabbix_agent.yaml"

NS = uuid.UUID("a4b82e10-7c3d-4f19-8b2a-91d4e6f03c5a")
EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-2"
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-linux-hw-gpu"
T = "Linux Workstation Hardware and AMD GPU by Zabbix agent"
GROUP = "Templates/Operating systems"
MASTER_KEY = 'vfs.file.contents["{$LHW.EXPORTER.FILE}"]'
MTIME_KEY = 'vfs.file.time["{$LHW.EXPORTER.FILE}",modify]'
EXISTS_KEY = 'vfs.file.exists["{$LHW.EXPORTER.FILE}"]'
SEQ_KEY = "lhw.exporter.seq"


def uid(seed: str) -> str:
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def ref(key: str) -> str:
    return f"/{T}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jsonpath(expr: str, discard_on_fail: bool = False) -> dict:
    s: dict = {"type": "JSONPATH", "parameters": [expr]}
    if discard_on_fail:
        s["error_handler"] = "DISCARD_VALUE"
    return s


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code.strip()]}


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
    ("{$LHW.EXPORTER.FILE}", "/run/linux-hw-gpu-exporter/state.json",
     "Path to the atomic JSON file written by linux-hw-gpu-exporter."),
    ("{$LHW.INTERVAL.FAST}", "1s",
     "Polling interval for fast hardware, GPU, CPU frequency, VM and NIC metrics."),
    ("{$LHW.INTERVAL.SLOW}", "30s",
     "Polling interval for exporter file freshness checks."),
    ("{$LHW.HISTORY.FAST}", "60d",
     "History retention period for fast (1s) items."),
    ("{$LHW.HISTORY.SLOW}", "60d",
     "History retention period for slow (30s) sensor and state items."),
    ("{$LHW.TRENDS}", "1095d",
     "Trends retention period (default 3 years)."),
    ("{$LHW.HEARTBEAT}", "1m",
     "Discard-unchanged heartbeat for slow sensor and state items."),
    ("{$LHW.LLD.HEARTBEAT}", "1h",
     "Discard-unchanged heartbeat for discovery rules."),
    ("{$LHW.FILE.MAX_AGE}", "15",
     "Maximum age (seconds) of the exporter JSON file before raising a stale-file alert."),
    ("{$LHW.NODATA.TIME}", "30s",
     "Shortest time without sequence increments before alerting, counted from 1m after the start of the collector."),
    ("{$LHW.COLLECTOR.TIME}", "2m",
     "Time without data from the collector while the agent answers. At least 4 times {$LHW.INTERVAL.SLOW}."),
    ("{$LHW.CPU.TEMP.MAX.WARN}", "80", "Warning threshold (°C) for CPU package temperature."),
    ("{$LHW.CPU.TEMP.MAX.CRIT}", "92", "High threshold (°C) for CPU package temperature."),
    ("{$LHW.GPU.TEMP.MAX.WARN}", "85", "Warning threshold (°C) for AMD GPU junction temperature."),
    ("{$LHW.GPU.TEMP.MAX.CRIT}", "98", "High threshold (°C) for AMD GPU junction temperature."),
    ("{$LHW.NVME.TEMP.MAX.WARN}", "65", "Warning threshold (°C) for NVMe composite temperature."),
    ("{$LHW.NVME.TEMP.MAX.CRIT}", "75", "High threshold (°C) for NVMe composite temperature."),
    ("{$LHW.THERMAL.MAX.WARN}", "85", "Warning threshold (°C) for extra hwmon thermal sensors (NIC/chipset)."),
    ("{$LHW.THERMAL.MAX.CRIT}", "95", "High threshold (°C) for extra hwmon thermal sensors."),
    ("{$LHW.NIC.FILTER.MATCHES}", ".*", "Regex of physical NIC names to include in discovery."),
    ("{$LHW.NIC.FILTER.NOT_MATCHES}", "CHANGE_IF_NEEDED", "Regex of physical NIC names to exclude."),
    ("{$LHW.RDMA.FILTER.MATCHES}", ".*", "Regex of RDMA/InfiniBand device:port names to include."),
    ("{$LHW.RDMA.FILTER.NOT_MATCHES}", "CHANGE_IF_NEEDED", "Regex of RDMA/InfiniBand device:port names to exclude (e.g. unplugged ports)."),
]

JS_GPU_DISCOVERY = """
var d = JSON.parse(value);
var g = d.gpus || {};
return JSON.stringify(Object.keys(g).sort().map(function (c) {
  return {'{#LHW.GPU}': c};
}));
"""

JS_CORE_DISCOVERY = """
var d = JSON.parse(value);
var fc = (d.cpu_freq && d.cpu_freq.cores) || {};
var tc = (d.cpu_temp && d.cpu_temp.cores) || {};
var seen = {};
Object.keys(fc).forEach(function (k) { seen[k] = 1; });
Object.keys(tc).forEach(function (k) { seen[k] = 1; });
return JSON.stringify(Object.keys(seen).sort(function (a, b) { return Number(a) - Number(b); }).map(function (k) {
  return {'{#LHW.CORE}': k};
}));
"""

JS_NVME_DISCOVERY = """
var d = JSON.parse(value);
var nv = d.nvme || {};
return JSON.stringify(Object.keys(nv).sort().map(function (k) {
  return {'{#LHW.NVME}': k, '{#LHW.NVME.MODEL}': String((nv[k] && nv[k].model) || k)};
}));
"""

JS_THERMAL_DISCOVERY = """
var d = JSON.parse(value);
var th = d.thermal || {};
return JSON.stringify(Object.keys(th).sort().map(function (k) {
  var o = th[k] || {};
  return {'{#LHW.THERMAL}': k, '{#LHW.THERMAL.LABEL}': String(o.label || k)};
}));
"""

JS_NIC_DISCOVERY = """
var d = JSON.parse(value);
var nics = d.nics || {};
return JSON.stringify(Object.keys(nics).sort().map(function (k) {
  return {'{#LHW.NIC}': k};
}));
"""

JS_RDMA_DISCOVERY = """
var d = JSON.parse(value);
var rdma = d.rdma || {};
return JSON.stringify(Object.keys(rdma).sort().map(function (k) {
  return {'{#LHW.RDMA}': k};
}));
"""


def build_template() -> dict:
    i_master = {
        "uuid": uid("item/master"),
        "name": "Linux hardware exporter: Get raw JSON",
        "key": MASTER_KEY,
        "delay": "{$LHW.INTERVAL.FAST}",
        "history": "0",
        "trends": "0",
        "value_type": "TEXT",
        "description": "Reads the atomic JSON state written by linux-hw-gpu-exporter via vfs.file.contents (0 forks/s).",
        # The file is missing while the collector is stopped, and for a moment at every start. Without this step the error spreads
        # to about 100 items, and those that this computer does not feed (discarded values) stay in error for good.
        "preprocessing": [{"type": "CHECK_NOT_SUPPORTED", "parameters": ["0", "(?i)no such file"], "error_handler": "DISCARD_VALUE"}],
        "tags": tags(("component", "raw")),
    }
    i_mtime = {
        "uuid": uid("item/mtime"),
        "name": "Linux hardware exporter: Output file mtime",
        "key": MTIME_KEY,
        "delay": "{$LHW.INTERVAL.SLOW}",
        "history": "{$LHW.HISTORY.SLOW}",
        "trends": "{$LHW.TRENDS}",
        "units": "unixtime",
        "description": "Last modification timestamp of the exporter JSON file; detects a stopped or frozen collector.",
        "tags": tags(("component", "health")),
    }

    i_exists = {
        "uuid": uid("item/exists"),
        "name": "Linux hardware exporter: Output file exists",
        "key": EXISTS_KEY,
        "delay": "{$LHW.INTERVAL.SLOW}",
        "history": "{$LHW.HISTORY.SLOW}",
        "trends": "{$LHW.TRENDS}",
        "description": "1 when the file of the collector exists. The agent answers this even when the collector is stopped, which tells it "
                       "from a computer that is switched off or asleep.",
        "valuemap": {"name": "LHW yes no"},
        "tags": tags(("component", "health")),
    }

    # nodata() needs an item that keeps its history: on the master item (history 0) Zabbix 8.0 never evaluates it.
    tr_nodata = {
        "uuid": uid("trigger/nodata"),
        "expression": f"nodata({ref(SEQ_KEY)},{{$LHW.COLLECTOR.TIME}})=1 and count({ref(EXISTS_KEY)},{{$LHW.COLLECTOR.TIME}})>=3",
        "name": "Linux hardware exporter: No data from collector",
        "opdata": "File present: {ITEM.LASTVALUE2}",
        "priority": "HIGH",
        "description": "The agent answers but the collector has sent nothing for {$LHW.COLLECTOR.TIME}: no hardware alert can be raised any more. "
                       "Read 'systemctl status linux-hw-gpu-exporter' and its journal. File present: 0 means that the service is stopped, "
                       "or that {$LHW.EXPORTER.FILE} is not the right path.\n"
                       "A computer that is switched off or asleep does not raise this alert.",
        "tags": tags(("scope", "availability")),
    }
    tr_stale = {
        "uuid": uid("trigger/stale"),
        "expression": f"fuzzytime({ref(MTIME_KEY)},{{$LHW.FILE.MAX_AGE}})=0",
        "name": "Linux hardware exporter: Output file is stale",
        "opdata": "Last mtime: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The hardware exporter JSON file has not been updated for more than {$LHW.FILE.MAX_AGE} seconds.",
        "dependencies": [dep(tr_nodata)],
        "tags": tags(("scope", "availability")),
    }
    i_mtime["triggers"] = [tr_stale]
    base_deps = [dep(tr_nodata), dep(tr_stale)]

    def dep_item(seed: str, key: str, name: str, desc: str, pre: list[dict], comp: str,
                 fast: bool = True, vt: str = "UNSIGNED", units: str = "",
                 triggers: list[dict] | None = None) -> dict:
        it: dict = {
            "uuid": uid("item/" + seed),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "delay": "0",
            "history": "{$LHW.HISTORY.FAST}" if fast else "{$LHW.HISTORY.SLOW}",
            "trends": "0" if vt in ("CHAR", "TEXT") else "{$LHW.TRENDS}",
            "description": desc,
            "preprocessing": pre,
            "master_item": {"key": MASTER_KEY},
            "tags": tags(("component", comp)),
        }
        if vt != "UNSIGNED":
            it["value_type"] = vt
        if units:
            it["units"] = units
        if triggers:
            it["triggers"] = triggers
        return it

    # The first value alone is both the minimum and the maximum: without count(), the alert opens at every start of the computer.
    tr_seq = {
        "uuid": uid("trigger/seq_stalled"),
        "expression": f"min({ref(SEQ_KEY)},2m)=max({ref(SEQ_KEY)},2m) and count({ref(SEQ_KEY)},{{$LHW.NODATA.TIME}}:now-1m)>0",
        "name": "Linux hardware exporter: Collector sequence stalled",
        "opdata": "Seq: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The hardware exporter sequence number did not increment for 2 minutes.",
        "dependencies": base_deps,
        "tags": tags(("scope", "availability")),
    }
    cdeps = base_deps + [dep(tr_seq)]

    tr_cpu_crit = {
        "uuid": uid("trigger/cpu_temp_crit"),
        "expression": f"min({ref('lhw.cpu.temp.package')},1m)>{{$LHW.CPU.TEMP.MAX.CRIT}}",
        "name": "CPU package temperature is high (over {$LHW.CPU.TEMP.MAX.CRIT} °C)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "CPU package temperature exceeded {$LHW.CPU.TEMP.MAX.CRIT} °C for 1 minute.",
        "dependencies": cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_cpu_warn = {
        "uuid": uid("trigger/cpu_temp_warn"),
        "expression": f"min({ref('lhw.cpu.temp.package')},1m)>{{$LHW.CPU.TEMP.MAX.WARN}}",
        "name": "CPU package temperature is elevated (over {$LHW.CPU.TEMP.MAX.WARN} °C)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "CPU package temperature exceeded {$LHW.CPU.TEMP.MAX.WARN} °C for 1 minute.",
        "dependencies": [dep(tr_cpu_crit)] + cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_sys_fail = {
        "uuid": uid("trigger/systemd_failed"),
        "expression": f"last({ref('lhw.systemd.failed')})>0",
        "name": "Systemd has failed units",
        "opdata": "Failed units: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "One or more systemd units are in failed state. Run 'systemctl --failed'.",
        "dependencies": cdeps,
        "tags": tags(("scope", "availability")),
    }

    items = [
        i_master,
        i_mtime,
        i_exists,
        dep_item("seq", "lhw.exporter.seq", "Linux hardware exporter: Sequence",
                 "Monotonic counter incremented every collector tick.", [jsonpath("$.seq")], "health", True, triggers=[tr_seq]),
        dep_item("poll_ms", "lhw.exporter.poll_ms", "Linux hardware exporter: Poll duration",
                 "Time taken by the fast sysfs/procfs collection pass.", [jsonpath("$.poll_fast_ms")], "performance", True, "FLOAT", "ms"),
        dep_item("ver", "lhw.exporter.version", "Linux hardware exporter: Version",
                 "Version of linux-hw-gpu-exporter.", [jsonpath("$.exporter_version"), heartbeat("{$LHW.LLD.HEARTBEAT}")], "inventory", False, "CHAR"),
        dep_item("cpu_avg", "lhw.cpu.freq.avg", "CPU frequency average",
                 "Average CPU frequency across all cpufreq policies.", [jsonpath("$.cpu_freq.avg_hz")], "cpu", True, units="Hz"),
        dep_item("cpu_min", "lhw.cpu.freq.min", "CPU frequency minimum",
                 "Minimum CPU frequency across all cpufreq policies.", [jsonpath("$.cpu_freq.min_hz")], "cpu", True, units="Hz"),
        dep_item("cpu_max", "lhw.cpu.freq.max", "CPU frequency maximum",
                 "Maximum CPU frequency across all cpufreq policies.", [jsonpath("$.cpu_freq.max_hz")], "cpu", True, units="Hz"),
        dep_item("cpu_pkg_t", "lhw.cpu.temp.package", "CPU package temperature",
                 "CPU package temperature from coretemp/k10temp hwmon.",
                 [jsonpath("$.cpu_temp.package_c", True), heartbeat("{$LHW.HEARTBEAT}")],
                 "temperature", False, "FLOAT", "°C", [tr_cpu_crit, tr_cpu_warn]),
        dep_item("vm_pswpin", "lhw.vm.pswpin.rate", "VM swap pages in/s",
                 "Pages swapped in per second from /proc/vmstat.", [jsonpath("$.vm.pswpin"), cps()], "memory", True, "FLOAT", "pages/s"),
        dep_item("vm_pswpout", "lhw.vm.pswpout.rate", "VM swap pages out/s",
                 "Pages swapped out per second from /proc/vmstat.", [jsonpath("$.vm.pswpout"), cps()], "memory", True, "FLOAT", "pages/s"),
        dep_item("vm_pgfault", "lhw.vm.pgfault.rate", "VM page faults/s",
                 "Minor + major page faults per second from /proc/vmstat.", [jsonpath("$.vm.pgfault"), cps()], "memory", True, "FLOAT", "faults/s"),
        dep_item("vm_pgmajfault", "lhw.vm.pgmajfault.rate", "VM major page faults/s",
                 "Major page faults per second from /proc/vmstat.", [jsonpath("$.vm.pgmajfault"), cps()], "memory", True, "FLOAT", "faults/s"),
        dep_item("tcp_estab", "lhw.tcp.curr_estab", "TCP connections established",
                 "Current ESTABLISHED TCP connections from /proc/net/snmp.", [jsonpath("$.net_snmp.tcp_curr_estab")], "network", True),
        dep_item("tcp_in", "lhw.tcp.in_segs.rate", "TCP segments in/s",
                 "Incoming TCP segments/s from /proc/net/snmp.", [jsonpath("$.net_snmp.tcp_in_segs"), cps()], "network", True, "FLOAT", "segs/s"),
        dep_item("tcp_out", "lhw.tcp.out_segs.rate", "TCP segments out/s",
                 "Outgoing TCP segments/s from /proc/net/snmp.", [jsonpath("$.net_snmp.tcp_out_segs"), cps()], "network", True, "FLOAT", "segs/s"),
        dep_item("tcp_retx", "lhw.tcp.retrans.rate", "TCP retransmitted segments/s",
                 "Retransmitted TCP segments/s from /proc/net/snmp.", [jsonpath("$.net_snmp.tcp_retrans_segs"), cps()], "network", True, "FLOAT", "segs/s"),
        dep_item("udp_in", "lhw.udp.in_dgrams.rate", "UDP datagrams in/s",
                 "Incoming UDP datagrams/s from /proc/net/snmp.", [jsonpath("$.net_snmp.udp_in_dgrams"), cps()], "network", True, "FLOAT", "dgrams/s"),
        dep_item("udp_out", "lhw.udp.out_dgrams.rate", "UDP datagrams out/s",
                 "Outgoing UDP datagrams/s from /proc/net/snmp.", [jsonpath("$.net_snmp.udp_out_dgrams"), cps()], "network", True, "FLOAT", "dgrams/s"),
        dep_item("udp_err", "lhw.udp.rcvbuf_errs.rate", "UDP receive buffer errors/s",
                 "UDP receive buffer errors/s from /proc/net/snmp.", [jsonpath("$.net_snmp.udp_rcvbuf_errs"), cps()], "network", True, "FLOAT", "errs/s"),
        dep_item("entropy", "lhw.kernel.entropy_avail", "Kernel entropy available",
                 "Available kernel entropy pool bits.", [jsonpath("$.kernel.entropy_avail")], "os", True, units="bits"),
        dep_item("filenr", "lhw.kernel.file_nr_alloc", "Kernel open file descriptors",
                 "Allocated kernel file handles from /proc/sys/fs/file-nr.", [jsonpath("$.kernel.file_nr_alloc")], "os", True),
        dep_item("sys_act", "lhw.systemd.active", "Systemd active units",
                 "Number of active systemd units.", [jsonpath("$.system.systemd_active"), heartbeat("{$LHW.HEARTBEAT}")], "os", False),
        dep_item("sys_fail", "lhw.systemd.failed", "Systemd failed units",
                 "Number of failed systemd units.", [jsonpath("$.system.systemd_failed"), heartbeat("{$LHW.HEARTBEAT}")], "os", False, triggers=[tr_sys_fail]),
        dep_item("libvirt", "lhw.libvirt.running", "Libvirt running VMs",
                 "Number of running libvirt domains (0 when idle or virsh absent).",
                 [jsonpath("$.system.libvirt_running"), heartbeat("{$LHW.HEARTBEAT}")], "application", False),
    ]

    # Helper for LLD item prototypes
    def proto(seed: str, key: str, name: str, desc: str, pre: list[dict], comp: str,
              extra_tags: tuple[tuple[str, str], ...], fast: bool = True, vt: str = "UNSIGNED",
              units: str = "", valuemap: str | None = None, triggers: list[dict] | None = None) -> dict:
        p: dict = {
            "uuid": uid("proto/" + seed),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "delay": "0",
            "history": "{$LHW.HISTORY.FAST}" if fast else "{$LHW.HISTORY.SLOW}",
            "trends": "0" if vt in ("CHAR", "TEXT") else "{$LHW.TRENDS}",
            "description": desc,
            "preprocessing": pre,
            "master_item": {"key": MASTER_KEY},
            "tags": tags(("component", comp), *extra_tags),
        }
        if vt != "UNSIGNED":
            p["value_type"] = vt
        if units:
            p["units"] = units
        if valuemap:
            p["valuemap"] = {"name": valuemap}
        if triggers:
            p["trigger_prototypes"] = triggers
        return p

    # LLD 1: AMD GPUs
    g = "{#LHW.GPU}"
    gt = (("gpu", g),)
    tr_gpu_crit = {
        "uuid": uid("gpu_tr/junc_crit"),
        "expression": f'min({ref(f"lhw.gpu.temp.junction[\"{g}\"]")},1m)>{{$LHW.GPU.TEMP.MAX.CRIT}}',
        "name": f"GPU [{g}]: Junction temperature critical (over {{$LHW.GPU.TEMP.MAX.CRIT}} °C)",
        "opdata": "Junction: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "AMD GPU junction temperature exceeded {$LHW.GPU.TEMP.MAX.CRIT} °C for 1 minute.",
        "dependencies": cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_gpu_warn = {
        "uuid": uid("gpu_tr/junc_warn"),
        "expression": f'min({ref(f"lhw.gpu.temp.junction[\"{g}\"]")},1m)>{{$LHW.GPU.TEMP.MAX.WARN}}',
        "name": f"GPU [{g}]: Junction temperature elevated (over {{$LHW.GPU.TEMP.MAX.WARN}} °C)",
        "opdata": "Junction: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "AMD GPU junction temperature exceeded {$LHW.GPU.TEMP.MAX.WARN} °C for 1 minute.",
        "dependencies": [dep(tr_gpu_crit)] + cdeps,
        "tags": tags(("scope", "performance")),
    }
    gpu_protos = [
        proto("gpu_busy", f'lhw.gpu.busy["{g}"]', f"GPU [{g}]: Utilization", "AMD GPU busy percentage.", [jsonpath(f"$.gpus['{g}'].busy_pct", True)], "device", gt, True, "FLOAT", "%"),
        proto("gpu_vu", f'lhw.gpu.vram.used["{g}"]', f"GPU [{g}]: VRAM used", "AMD GPU VRAM used bytes.", [jsonpath(f"$.gpus['{g}'].vram_used", True)], "memory", gt, True, units="B"),
        proto("gpu_vt", f'lhw.gpu.vram.total["{g}"]', f"GPU [{g}]: VRAM total", "AMD GPU VRAM total bytes.", [jsonpath(f"$.gpus['{g}'].vram_total", True), heartbeat("{$LHW.LLD.HEARTBEAT}")], "memory", gt, False, units="B"),
        proto("gpu_gu", f'lhw.gpu.gtt.used["{g}"]', f"GPU [{g}]: GTT used", "AMD GPU GTT memory used bytes.", [jsonpath(f"$.gpus['{g}'].gtt_used", True)], "memory", gt, True, units="B"),
        proto("gpu_gt", f'lhw.gpu.gtt.total["{g}"]', f"GPU [{g}]: GTT total", "AMD GPU GTT memory total bytes.", [jsonpath(f"$.gpus['{g}'].gtt_total", True), heartbeat("{$LHW.LLD.HEARTBEAT}")], "memory", gt, False, units="B"),
        proto("gpu_sclk", f'lhw.gpu.freq.sclk["{g}"]', f"GPU [{g}]: SCLK frequency", "AMD GPU core clock frequency.", [jsonpath(f"$.gpus['{g}'].sclk_hz", True)], "device", gt, True, units="Hz"),
        proto("gpu_mclk", f'lhw.gpu.freq.mclk["{g}"]', f"GPU [{g}]: MCLK frequency", "AMD GPU memory clock frequency.", [jsonpath(f"$.gpus['{g}'].mclk_hz", True)], "device", gt, True, units="Hz"),
        proto("gpu_vdd", f'lhw.gpu.vddgfx["{g}"]', f"GPU [{g}]: VDDGFX voltage", "AMD GPU core voltage (mV).", [jsonpath(f"$.gpus['{g}'].vdd_mv", True)], "power", gt, True, units="mV"),
        proto("gpu_pwr", f'lhw.gpu.power["{g}"]', f"GPU [{g}]: Power (PPT)", "AMD GPU board power draw (W).", [jsonpath(f"$.gpus['{g}'].power_w", True)], "power", gt, True, "FLOAT", "W"),
        proto("gpu_te", f'lhw.gpu.temp.edge["{g}"]', f"GPU [{g}]: Edge temperature", "AMD GPU edge temperature.", [jsonpath(f"$.gpus['{g}'].temp_edge_c", True), heartbeat("{$LHW.HEARTBEAT}")], "temperature", gt, False, "FLOAT", "°C"),
        proto("gpu_tj", f'lhw.gpu.temp.junction["{g}"]', f"GPU [{g}]: Junction temperature", "AMD GPU junction/hotspot temperature.", [jsonpath(f"$.gpus['{g}'].temp_junction_c", True), heartbeat("{$LHW.HEARTBEAT}")], "temperature", gt, False, "FLOAT", "°C", triggers=[tr_gpu_crit, tr_gpu_warn]),
        proto("gpu_tm", f'lhw.gpu.temp.mem["{g}"]', f"GPU [{g}]: Memory temperature", "AMD GPU memory temperature.", [jsonpath(f"$.gpus['{g}'].temp_mem_c", True), heartbeat("{$LHW.HEARTBEAT}")], "temperature", gt, False, "FLOAT", "°C"),
        proto("gpu_fan", f'lhw.gpu.fan.rpm["{g}"]', f"GPU [{g}]: Fan speed", "AMD GPU fan speed (RPM).", [jsonpath(f"$.gpus['{g}'].fan_rpm", True), heartbeat("{$LHW.HEARTBEAT}")], "sensor", gt, False, units="RPM"),
    ]
    rule_gpu = {
        "uuid": uid("discovery/gpu"),
        "name": "AMD GPU discovery",
        "type": "DEPENDENT",
        "key": "lhw.gpu.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers AMD DRM GPUs exposing sysfs gpu_busy_percent.",
        "item_prototypes": sorted(gpu_protos, key=lambda x: x["key"]),
        "graph_prototypes": [
            {
                "uuid": uid("gpu_graph/perf"),
                "name": f"GPU [{g}]: Utilization and power",
                "graph_items": [
                    {"color": "1A7C11", "item": {"host": T, "key": f'lhw.gpu.busy["{g}"]'}},
                    {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": f'lhw.gpu.power["{g}"]'}},
                ],
            },
            {
                "uuid": uid("gpu_graph/temp"),
                "name": f"GPU [{g}]: Temperatures",
                "graph_items": [
                    {"color": "2774A4", "item": {"host": T, "key": f'lhw.gpu.temp.edge["{g}"]'}},
                    {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": f'lhw.gpu.temp.junction["{g}"]'}},
                    {"sortorder": "2", "color": "A54F10", "item": {"host": T, "key": f'lhw.gpu.temp.mem["{g}"]'}},
                ],
            },
        ],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_GPU_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    # LLD 2: CPU cores
    c = "{#LHW.CORE}"
    rule_cores = {
        "uuid": uid("discovery/cpu_cores"),
        "name": "CPU cores discovery",
        "type": "DEPENDENT",
        "key": "lhw.cpu.core.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers CPU cores from cpufreq policies and coretemp/k10temp sensors.",
        "item_prototypes": [
            proto("core_freq", f'lhw.cpu.freq.core["{c}"]', f"CPU Core {c}: Frequency", "Current scaling frequency of this CPU core.",
                  [jsonpath(f"$.cpu_freq.cores['{c}']", True)], "cpu", (("cpu-core", c),), True, units="Hz"),
            proto("core_temp", f'lhw.cpu.temp.core["{c}"]', f"CPU Core {c}: Temperature", "Temperature of this CPU core.",
                  [jsonpath(f"$.cpu_temp.cores['{c}']", True), heartbeat("{$LHW.HEARTBEAT}")], "temperature", (("cpu-core", c),), False, "FLOAT", "°C"),
        ],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_CORE_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    # LLD 3: NVMe drives
    nv = "{#LHW.NVME}"
    nvt = (("nvme", nv),)
    tr_nv_crit = {
        "uuid": uid("nvme_tr/temp_crit"),
        "expression": f'min({ref(f"lhw.nvme.temp.composite[\"{nv}\"]")},1m)>{{$LHW.NVME.TEMP.MAX.CRIT}}',
        "name": f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Temperature critical",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "NVMe composite temperature exceeded {$LHW.NVME.TEMP.MAX.CRIT} °C for 1 minute.",
        "dependencies": cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_nv_warn = {
        "uuid": uid("nvme_tr/temp_warn"),
        "expression": f'min({ref(f"lhw.nvme.temp.composite[\"{nv}\"]")},1m)>{{$LHW.NVME.TEMP.MAX.WARN}}',
        "name": f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Temperature elevated",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "NVMe composite temperature exceeded {$LHW.NVME.TEMP.MAX.WARN} °C for 1 minute.",
        "dependencies": [dep(tr_nv_crit)] + cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_nv_alarm = {
        "uuid": uid("nvme_tr/alarm"),
        "expression": f'last({ref(f"lhw.nvme.temp.alarm[\"{nv}\"]")})>0',
        "name": f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Hardware thermal alarm active",
        "opdata": "Alarm: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The NVMe controller hwmon temp1_alarm flag is asserted.",
        "dependencies": cdeps,
        "tags": tags(("scope", "availability")),
    }
    rule_nvme = {
        "uuid": uid("discovery/nvme"),
        "name": "NVMe devices discovery",
        "type": "DEPENDENT",
        "key": "lhw.nvme.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers NVMe controllers and their hwmon temperature / alarm sensors.",
        "item_prototypes": sorted([
            proto("nvme_tc", f'lhw.nvme.temp.composite["{nv}"]', f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Composite temperature",
                  "NVMe composite temperature (hwmon temp1_input).",
                  [jsonpath(f"$.nvme['{nv}'].temp_composite_c", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "temperature", nvt, False, "FLOAT", "°C", triggers=[tr_nv_crit, tr_nv_warn]),
            proto("nvme_ts1", f'lhw.nvme.temp.sensor1["{nv}"]', f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Sensor 1 temperature",
                  "NVMe secondary sensor temperature (hwmon temp2_input).",
                  [jsonpath(f"$.nvme['{nv}'].temp_sensor1_c", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "temperature", nvt, False, "FLOAT", "°C"),
            proto("nvme_al", f'lhw.nvme.temp.alarm["{nv}"]', f"NVMe [{nv}] ({{#LHW.NVME.MODEL}}): Thermal alarm",
                  "NVMe hwmon thermal alarm flag (0=OK, 1=Alarm).",
                  [jsonpath(f"$.nvme['{nv}'].temp_alarm", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "health", nvt, False, valuemap="LHW alarm state", triggers=[tr_nv_alarm]),
        ], key=lambda x: x["key"]),
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_NVME_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    # LLD 4: Extra thermal hwmon sensors (NICs, chipsets, etc.)
    th = "{#LHW.THERMAL}"
    tr_th_crit = {
        "uuid": uid("th_tr/crit"),
        "expression": f'min({ref(f"lhw.thermal.temp[\"{th}\"]")},1m)>{{$LHW.THERMAL.MAX.CRIT}}',
        "name": f"Thermal sensor [{{#LHW.THERMAL.LABEL}}]: Temperature critical",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "Hardware sensor temperature exceeded {$LHW.THERMAL.MAX.CRIT} °C for 1 minute.",
        "dependencies": cdeps,
        "tags": tags(("scope", "performance")),
    }
    tr_th_warn = {
        "uuid": uid("th_tr/warn"),
        "expression": f'min({ref(f"lhw.thermal.temp[\"{th}\"]")},1m)>{{$LHW.THERMAL.MAX.WARN}}',
        "name": f"Thermal sensor [{{#LHW.THERMAL.LABEL}}]: Temperature elevated",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Hardware sensor temperature exceeded {$LHW.THERMAL.MAX.WARN} °C for 1 minute.",
        "dependencies": [dep(tr_th_crit)] + cdeps,
        "tags": tags(("scope", "performance")),
    }
    rule_thermal = {
        "uuid": uid("discovery/thermal"),
        "name": "Extra hwmon thermal sensors discovery",
        "type": "DEPENDENT",
        "key": "lhw.thermal.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers additional hwmon thermal sensors (e.g. NICs, PCIe adapters, board sensors).",
        "item_prototypes": [
            proto("th_temp", f'lhw.thermal.temp["{th}"]', "Thermal sensor [{#LHW.THERMAL.LABEL}]: Temperature",
                  "Temperature reported by hwmon sensor {#LHW.THERMAL.LABEL}.",
                  [jsonpath(f"$.thermal['{th}'].temp_c", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "temperature", (("sensor", th),), False, "FLOAT", "°C", triggers=[tr_th_crit, tr_th_warn]),
        ],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_THERMAL_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    # LLD 5: Physical NIC error counters (0 forks/s from sysfs)
    nic = "{#LHW.NIC}"
    nict = (("nic", nic),)
    rule_nic = {
        "uuid": uid("discovery/nic"),
        "name": "Physical network interfaces discovery",
        "type": "DEPENDENT",
        "key": "lhw.nic.discovery",
        "delay": "0",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": nic, "value": "{$LHW.NIC.FILTER.MATCHES}", "formulaid": "A"},
                {"macro": nic, "value": "{$LHW.NIC.FILTER.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            ],
        },
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers physical NICs backed by a PCI/USB device in /sys/class/net.",
        "item_prototypes": sorted([
            proto("nic_td", f'lhw.nic.tx_dropped.rate["{nic}"]', f"NIC [{nic}]: TX frames dropped/s",
                  "Transmit dropped frames/s read from /sys/class/net/<if>/statistics/tx_dropped.",
                  [jsonpath(f"$.nics['{nic}'].tx_dropped", True), cps()], "network", nict, True, "FLOAT", "frames/s"),
            proto("nic_re", f'lhw.nic.rx_errors.rate["{nic}"]', f"NIC [{nic}]: RX error frames/s",
                  "Receive error frames/s read from /sys/class/net/<if>/statistics/rx_errors.",
                  [jsonpath(f"$.nics['{nic}'].rx_errors", True), cps()], "network", nict, True, "FLOAT", "frames/s"),
            proto("nic_te", f'lhw.nic.tx_errors.rate["{nic}"]', f"NIC [{nic}]: TX error frames/s",
                  "Transmit error frames/s read from /sys/class/net/<if>/statistics/tx_errors.",
                  [jsonpath(f"$.nics['{nic}'].tx_errors", True), cps()], "network", nict, True, "FLOAT", "frames/s"),
        ], key=lambda x: x["key"]),
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_NIC_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    # LLD 6: RDMA / InfiniBand ports
    rd = "{#LHW.RDMA}"
    rdt = (("rdma-port", rd),)
    tr_rdma_down = {
        "uuid": uid("rdma_tr/down"),
        "expression": f'last({ref(f"lhw.rdma.active[\"{rd}\"]")})=0 and length(last({ref(f"lhw.rdma.state[\"{rd}\"]")}))>=0',
        "name": f"RDMA port [{rd}]: Link is down",
        "opdata": "State: {ITEM.LASTVALUE2}",
        "priority": "WARNING",
        "description": "The RDMA/InfiniBand port is not ACTIVE. Exclude unused ports via {$LHW.RDMA.FILTER.NOT_MATCHES}.",
        "dependencies": cdeps,
        "tags": tags(("scope", "availability")),
    }
    rule_rdma = {
        "uuid": uid("discovery/rdma"),
        "name": "RDMA ports discovery",
        "type": "DEPENDENT",
        "key": "lhw.rdma.discovery",
        "delay": "0",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": rd, "value": "{$LHW.RDMA.FILTER.MATCHES}", "formulaid": "A"},
                {"macro": rd, "value": "{$LHW.RDMA.FILTER.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            ],
        },
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers RDMA/InfiniBand ports from /sys/class/infiniband.",
        "item_prototypes": sorted([
            proto("rdma_act", f'lhw.rdma.active["{rd}"]', f"RDMA port [{rd}]: Link active",
                  "1 when port state contains ACTIVE, 0 otherwise.",
                  [jsonpath(f"$.rdma['{rd}'].active", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "network", rdt, False, valuemap="LHW link state"),
            proto("rdma_st", f'lhw.rdma.state["{rd}"]', f"RDMA port [{rd}]: Raw state",
                  "Raw state string from /sys/class/infiniband/<dev>/ports/<n>/state.",
                  [jsonpath(f"$.rdma['{rd}'].state", True), heartbeat("{$LHW.HEARTBEAT}")],
                  "network", rdt, False, "CHAR"),
        ], key=lambda x: x["key"]),
        "trigger_prototypes": [tr_rdma_down],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_RDMA_DISCOVERY), heartbeat("{$LHW.LLD.HEARTBEAT}")],
    }

    description = f"""Monitors Linux workstation/server hardware, AMD GPUs (ROCm/amdgpu), CPU core frequencies and temperatures, NVMe drives, extra hwmon thermal sensors, physical NIC error counters, RDMA ports, kernel VM/network stats and systemd/libvirt health.
The companion daemon linux-hw-gpu-exporter (files/ in the template repository) reads sysfs and procfs directly in pure Python at 1s intervals (0 forks/s) and writes an atomic JSON file read natively by Zabbix agent / agent 2 via vfs.file.contents.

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
        "discovery_rules": [rule_gpu, rule_cores, rule_nvme, rule_thermal, rule_nic, rule_rdma],
        "tags": tags(("class", "os"), ("target", "linux"), ("target", "amd-gpu")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "valuemaps": [
            {
                "uuid": uid("valuemap/alarm"),
                "name": "LHW alarm state",
                "mappings": [{"value": "0", "newvalue": "OK"}, {"value": "1", "newvalue": "Alarm"}],
            },
            {
                "uuid": uid("valuemap/link"),
                "name": "LHW link state",
                "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Active"}],
            },
            {
                "uuid": uid("valuemap/yes_no"),
                "name": "LHW yes no",
                "mappings": [{"value": "0", "newvalue": "No"}, {"value": "1", "newvalue": "Yes"}],
            },
        ],
    }

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid("group/" + GROUP), "name": GROUP}],
            "templates": [tpl],
            "triggers": [tr_nodata],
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
