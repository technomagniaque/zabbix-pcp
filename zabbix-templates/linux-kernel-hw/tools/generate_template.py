#!/usr/bin/env python3
"""Generate template_linux_kernel_hw_zabbix_agent.yaml (Zabbix 7.0+ export).

Deterministic UUIDv4 generation, Zabbix template guidelines compliant:
  - Export version 7.0 (importable on Zabbix 7.0, 7.4 and 8.0)
  - Zero extra daemons required (lightweight POSIX sh + awk UserParameter collector)
  - Preserves linux.telemetry[fast] (1s) and linux.telemetry[slow] (30s) JSON contract
  - 21 dependent items covering VM, TCP/UDP SNMP, softnet, entropy, file-nr,
    CPU frequency, systemd units, and optional CPU/NVMe hwmon temperatures
  - Macro-driven intervals, history (60d), trends (1095d), heartbeat (1m) and thresholds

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
OUTPUT = ROOT / "template_linux_kernel_hw_zabbix_agent.yaml"
OUTPUT_ACTIVE = ROOT / "template_linux_kernel_hw_zabbix_agent_active.yaml"

NS = uuid.UUID("3a8d4e1f-9b2c-4f6a-8e15-c7a2b9d04f31")
EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-3"
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-linux-kernel-hw"
T = "Linux Kernel and Hardware Telemetry by Zabbix agent"
T_ACTIVE_HOST = f"{T} active"
T_ACTIVE_NAME = f"{T} (active)"
GROUP = "Templates/Operating systems"
GROUP_UUID = "846977d1dfed4968bc5f8bdb363285bc"
MASTER_FAST = "linux.telemetry[fast]"
MASTER_SLOW = "linux.telemetry[slow]"
# nodata() needs an item that keeps its history: on a master item (history 0), Zabbix 8.0 never evaluates it.
ALIVE_FAST = "linux.fs.file_nr_alloc"
ALIVE_SLOW = "linux.systemd.failed_units"


def uid(seed: str, *, active: bool = False) -> str:
    actual_seed = f"active/{seed}" if active else seed
    b = bytearray(uuid.uuid5(NS, actual_seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def ref(key: str, template_name: str = T) -> str:
    return f"/{template_name}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jsonpath(expr: str, discard_on_fail: bool = False) -> dict:
    step: dict = {"type": "JSONPATH", "parameters": [expr]}
    if discard_on_fail:
        step["error_handler"] = "DISCARD_VALUE"
    return step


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
    ("{$LKH.INTERVAL.FAST}", "1s",
     "Polling interval for fast Linux kernel telemetry (linux.telemetry[fast])."),
    ("{$LKH.INTERVAL.SLOW}", "30s",
     "Polling interval for slow systemd and hwmon telemetry (linux.telemetry[slow])."),
    ("{$LKH.HISTORY.FAST}", "60d",
     "History retention period for fast (1s) dependent items."),
    ("{$LKH.HISTORY.SLOW}", "60d",
     "History retention period for slow (30s) dependent items."),
    ("{$LKH.TRENDS}", "1095d",
     "Trends retention period (default 3 years)."),
    ("{$LKH.HEARTBEAT}", "1m",
     "Discard-unchanged heartbeat period for slow dependent items."),
    ("{$LKH.NODATA.FAST}", "30s",
     "Window without data from linux.telemetry[fast] before raising a HIGH availability trigger."),
    ("{$LKH.NODATA.SLOW}", "3m",
     "Window without data from linux.telemetry[slow] before raising a WARNING availability trigger."),
    ("{$LKH.CPU.TEMP.MAX.WARN}", "80",
     "Warning threshold (°C) for maximum CPU hwmon temperature sustained for 3m."),
    ("{$LKH.CPU.TEMP.MAX.CRIT}", "92",
     "High threshold (°C) for maximum CPU hwmon temperature sustained for 3m."),
    ("{$LKH.NVME.TEMP.MAX.WARN}", "65",
     "Warning threshold (°C) for maximum NVMe hwmon temperature sustained for 3m."),
    ("{$LKH.NVME.TEMP.MAX.CRIT}", "75",
     "High threshold (°C) for maximum NVMe hwmon temperature sustained for 3m."),
    ("{$LKH.SOFTNET.DROPS.MAX.WARN}", "0",
     "Warning threshold (pkt/s) for kernel softnet packet drops over 1m."),
]


def build_template(*, active: bool = False) -> dict:
    tpl_host = T_ACTIVE_HOST if active else T
    tpl_name = T_ACTIVE_NAME if active else T

    def u(seed: str) -> str:
        return uid(seed, active=active)

    def r(key: str) -> str:
        return ref(key, tpl_host)

    tr_nodata_fast = {
        "uuid": u("trigger/nodata_fast"),
        "expression": f"nodata({r(ALIVE_FAST)},{{$LKH.NODATA.FAST}})=1",
        "name": "Linux kernel telemetry: No fast telemetry data",
        "priority": "HIGH",
        "description": (
            "Zabbix agent has not returned linux.telemetry[fast] within {$LKH.NODATA.FAST}. "
            "Check zabbix-agent / zabbix-agent2, 20-linux-telemetry.conf and /usr/local/bin/linux-telemetry.sh."
        ),
        "tags": tags(("scope", "availability")),
    }
    tr_nodata_slow = {
        "uuid": u("trigger/nodata_slow"),
        "expression": f"nodata({r(ALIVE_SLOW)},{{$LKH.NODATA.SLOW}})=1",
        "name": "Linux kernel telemetry: No slow telemetry data",
        "priority": "WARNING",
        "description": (
            "Zabbix agent has not returned linux.telemetry[slow] within {$LKH.NODATA.SLOW}. "
            "Check systemctl permissions and /usr/local/bin/linux-telemetry.sh slow."
        ),
        "dependencies": [dep(tr_nodata_fast)],
        "tags": tags(("scope", "availability")),
    }

    def master_item(
        seed: str,
        name: str,
        key: str,
        delay: str,
        desc: str,
    ) -> dict:
        it: dict = {"uuid": u(seed), "name": name}
        if active:
            it["type"] = "ZABBIX_ACTIVE"
        it.update({
            "key": key,
            "delay": delay,
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": desc,
            "tags": tags(("component", "raw")),
        })
        return it

    i_master_fast = master_item(
        "item/master_fast",
        "Linux kernel telemetry: Get fast JSON",
        MASTER_FAST,
        "{$LKH.INTERVAL.FAST}",
        (
            "Collects fast Linux kernel telemetry as JSON via UserParameter linux.telemetry[fast] "
            "(/proc/vmstat, /proc/net/snmp, /proc/net/softnet_stat, entropy, file-nr, cpufreq)."
        ),
    )
    i_master_slow = master_item(
        "item/master_slow",
        "Linux kernel telemetry: Get slow JSON",
        MASTER_SLOW,
        "{$LKH.INTERVAL.SLOW}",
        (
            "Collects slow Linux telemetry as JSON via UserParameter linux.telemetry[slow] "
            "(systemd active/failed unit counts and CPU/NVMe hwmon max temperatures)."
        ),
    )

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
        triggers: list[dict] | None = None,
    ) -> dict:
        it: dict = {
            "uuid": u("item/" + seed),
            "name": name,
            "type": "DEPENDENT",
            "key": key,
            "delay": "0",
            "history": "{$LKH.HISTORY.FAST}" if fast else "{$LKH.HISTORY.SLOW}",
            "trends": "{$LKH.TRENDS}",
            "description": desc,
            "preprocessing": pre,
            "master_item": {"key": MASTER_FAST if fast else MASTER_SLOW},
            "tags": tags(("component", comp)),
        }
        if vt != "UNSIGNED":
            it["value_type"] = vt
        if units:
            it["units"] = units
        if triggers:
            it["triggers"] = triggers
        return it

    # Dependent triggers
    tr_softnet_drops = {
        "uuid": u("trigger/softnet_dropped"),
        "expression": f"max({r('linux.softnet.dropped.rate')},1m)>{{$LKH.SOFTNET.DROPS.MAX.WARN}}",
        "name": "Softnet: Packet drops detected (>{$LKH.SOFTNET.DROPS.MAX.WARN} pkt/s)",
        "opdata": "Drops: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": (
            "Kernel softnet dropped incoming packets over the last minute. "
            "Check net.core.netdev_max_backlog, NAPI budget and NIC IRQ distribution."
        ),
        "dependencies": [dep(tr_nodata_fast)],
        "tags": tags(("scope", "performance")),
    }
    tr_systemd_failed = {
        "uuid": u("trigger/systemd_failed"),
        "expression": f"last({r('linux.systemd.failed_units')})>0",
        "name": "Systemd: Failed units detected",
        "opdata": "Failed units: {ITEM.LASTVALUE1}",
        "priority": "AVERAGE",
        "description": "One or more systemd units are in the failed state. Inspect with 'systemctl --failed'.",
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "availability")),
    }
    tr_cpu_temp_crit = {
        "uuid": u("trigger/cpu_temp_crit"),
        "expression": f"min({r('linux.hwmon.cpu_max_c')},3m)>{{$LKH.CPU.TEMP.MAX.CRIT}}",
        "name": "CPU: Hwmon temperature is critical (>{$LKH.CPU.TEMP.MAX.CRIT}°C for 3m)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": (
            "Maximum CPU hwmon temperature stayed above {$LKH.CPU.TEMP.MAX.CRIT}°C for 3 minutes. "
            "Check cooling, fans and airflow immediately."
        ),
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "performance")),
    }
    tr_cpu_temp_warn = {
        "uuid": u("trigger/cpu_temp_warn"),
        "expression": f"min({r('linux.hwmon.cpu_max_c')},3m)>{{$LKH.CPU.TEMP.MAX.WARN}}",
        "name": "CPU: Hwmon temperature is high (>{$LKH.CPU.TEMP.MAX.WARN}°C for 3m)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Maximum CPU hwmon temperature stayed above {$LKH.CPU.TEMP.MAX.WARN}°C for 3 minutes.",
        "dependencies": [dep(tr_nodata_slow), dep(tr_cpu_temp_crit)],
        "tags": tags(("scope", "performance")),
    }
    tr_nvme_temp_crit = {
        "uuid": u("trigger/nvme_temp_crit"),
        "expression": f"min({r('linux.hwmon.nvme_max_c')},3m)>{{$LKH.NVME.TEMP.MAX.CRIT}}",
        "name": "NVMe: Hwmon temperature is critical (>{$LKH.NVME.TEMP.MAX.CRIT}°C for 3m)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": (
            "Maximum NVMe hwmon temperature stayed above {$LKH.NVME.TEMP.MAX.CRIT}°C for 3 minutes. "
            "Thermal throttling or drive degradation risk."
        ),
        "dependencies": [dep(tr_nodata_slow)],
        "tags": tags(("scope", "performance")),
    }
    tr_nvme_temp_warn = {
        "uuid": u("trigger/nvme_temp_warn"),
        "expression": f"min({r('linux.hwmon.nvme_max_c')},3m)>{{$LKH.NVME.TEMP.MAX.WARN}}",
        "name": "NVMe: Hwmon temperature is high (>{$LKH.NVME.TEMP.MAX.WARN}°C for 3m)",
        "opdata": "Temp: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "Maximum NVMe hwmon temperature stayed above {$LKH.NVME.TEMP.MAX.WARN}°C for 3 minutes.",
        "dependencies": [dep(tr_nodata_slow), dep(tr_nvme_temp_crit)],
        "tags": tags(("scope", "performance")),
    }

    # Fast dependent items (17)
    i_cpu_freq = dep_item(
        "cpu_freq_avg_hz",
        "linux.cpu.freq_avg_hz",
        "CPU: Average scaling frequency",
        "Mean current CPU frequency across all cpufreq policies (0 when cpufreq is unavailable).",
        [jsonpath("$.cpu_freq_avg_hz")],
        "cpu",
        fast=True,
        units="Hz",
    )
    i_file_nr = dep_item(
        "file_nr_alloc",
        "linux.fs.file_nr_alloc",
        "Filesystem: Allocated file handles",
        "Total number of allocated file handles from /proc/sys/fs/file-nr.",
        [jsonpath("$.file_nr_alloc")],
        "os",
        fast=True,
        triggers=[tr_nodata_fast],
    )
    i_entropy = dep_item(
        "entropy_avail",
        "linux.kernel.entropy_avail",
        "Kernel: Entropy available",
        "Available kernel entropy pool size from /proc/sys/kernel/random/entropy_avail.",
        [jsonpath("$.entropy_avail")],
        "os",
        fast=True,
        units="bits",
    )
    i_softnet_pkts = dep_item(
        "softnet_packets",
        "linux.softnet.packets.rate",
        "Softnet: Packets processed/s",
        "Rate of network packets processed across all CPUs from /proc/net/softnet_stat (column 1).",
        [jsonpath("$.softnet_packets"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="pkt/s",
    )
    i_softnet_drop = dep_item(
        "softnet_dropped",
        "linux.softnet.dropped.rate",
        "Softnet: Packets dropped/s",
        "Rate of packets dropped due to full per-CPU backlog queue from /proc/net/softnet_stat (column 2).",
        [jsonpath("$.softnet_dropped"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="pkt/s",
        triggers=[tr_softnet_drops],
    )
    i_softnet_sqz = dep_item(
        "softnet_time_squeeze",
        "linux.softnet.time_squeeze.rate",
        "Softnet: Time squeeze/s",
        "Rate of NAPI poll budget/time-squeeze events across all CPUs from /proc/net/softnet_stat (column 3).",
        [jsonpath("$.softnet_time_squeeze"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="/s",
    )
    i_tcp_estab = dep_item(
        "tcp_curr_estab",
        "linux.tcp.curr_estab",
        "TCP: Current established connections",
        "Current number of TCP connections in ESTABLISHED or CLOSE-WAIT state from /proc/net/snmp.",
        [jsonpath("$.tcp_curr_estab")],
        "network",
        fast=True,
    )
    i_tcp_in = dep_item(
        "tcp_in_segs",
        "linux.tcp.in_segs.rate",
        "TCP: Segments received/s",
        "Rate of incoming TCP segments from /proc/net/snmp (Tcp: InSegs).",
        [jsonpath("$.tcp_in_segs"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="segs/s",
    )
    i_tcp_out = dep_item(
        "tcp_out_segs",
        "linux.tcp.out_segs.rate",
        "TCP: Segments sent/s",
        "Rate of outgoing TCP segments from /proc/net/snmp (Tcp: OutSegs).",
        [jsonpath("$.tcp_out_segs"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="segs/s",
    )
    i_tcp_retrans = dep_item(
        "tcp_retrans_segs",
        "linux.tcp.retrans_segs.rate",
        "TCP: Segments retransmitted/s",
        "Rate of retransmitted TCP segments from /proc/net/snmp (Tcp: RetransSegs).",
        [jsonpath("$.tcp_retrans_segs"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="segs/s",
    )
    i_udp_in = dep_item(
        "udp_in_dgrams",
        "linux.udp.in_dgrams.rate",
        "UDP: Datagrams received/s",
        "Rate of incoming UDP datagrams from /proc/net/snmp (Udp: InDatagrams).",
        [jsonpath("$.udp_in_dgrams"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="dgrams/s",
    )
    i_udp_out = dep_item(
        "udp_out_dgrams",
        "linux.udp.out_dgrams.rate",
        "UDP: Datagrams sent/s",
        "Rate of outgoing UDP datagrams from /proc/net/snmp (Udp: OutDatagrams).",
        [jsonpath("$.udp_out_dgrams"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="dgrams/s",
    )
    i_udp_rcvbuf = dep_item(
        "udp_rcvbuf_errs",
        "linux.udp.rcvbuf_errs.rate",
        "UDP: Receive buffer errors/s",
        "Rate of UDP receive buffer overflow errors from /proc/net/snmp (Udp: RcvbufErrors).",
        [jsonpath("$.udp_rcvbuf_errs"), cps()],
        "network",
        fast=True,
        vt="FLOAT",
        units="errs/s",
    )
    i_vm_pgfault = dep_item(
        "vm_pgfault",
        "linux.vm.pgfault.rate",
        "VM: Page faults/s",
        "Rate of minor and major page faults per second from /proc/vmstat (pgfault).",
        [jsonpath("$.vm_pgfault"), cps()],
        "memory",
        fast=True,
        vt="FLOAT",
        units="faults/s",
    )
    i_vm_pgmajfault = dep_item(
        "vm_pgmajfault",
        "linux.vm.pgmajfault.rate",
        "VM: Major page faults/s",
        "Rate of major page faults requiring disk I/O per second from /proc/vmstat (pgmajfault).",
        [jsonpath("$.vm_pgmajfault"), cps()],
        "memory",
        fast=True,
        vt="FLOAT",
        units="faults/s",
    )
    i_vm_pswpin = dep_item(
        "vm_pswpin",
        "linux.vm.pswpin.rate",
        "VM: Swap pages in/s",
        "Rate of pages paged in from swap per second from /proc/vmstat (pswpin).",
        [jsonpath("$.vm_pswpin"), cps()],
        "memory",
        fast=True,
        vt="FLOAT",
        units="pages/s",
    )
    i_vm_pswpout = dep_item(
        "vm_pswpout",
        "linux.vm.pswpout.rate",
        "VM: Swap pages out/s",
        "Rate of pages paged out to swap per second from /proc/vmstat (pswpout).",
        [jsonpath("$.vm_pswpout"), cps()],
        "memory",
        fast=True,
        vt="FLOAT",
        units="pages/s",
    )

    # Slow dependent items (4)
    i_systemd_active = dep_item(
        "systemd_active",
        "linux.systemd.active_units",
        "Systemd: Active units count",
        "Number of systemd units currently in the active state.",
        [jsonpath("$.systemd_active"), heartbeat("{$LKH.HEARTBEAT}")],
        "os",
        fast=False,
    )
    i_systemd_failed = dep_item(
        "systemd_failed",
        "linux.systemd.failed_units",
        "Systemd: Failed units count",
        "Number of systemd units currently in the failed state.",
        [jsonpath("$.systemd_failed"), heartbeat("{$LKH.HEARTBEAT}")],
        "os",
        fast=False,
        triggers=[tr_systemd_failed, tr_nodata_slow],
    )
    i_hwmon_cpu = dep_item(
        "hwmon_cpu_max_c",
        "linux.hwmon.cpu_max_c",
        "CPU: Hwmon max temperature",
        "Highest temperature reported across CPU hwmon drivers (coretemp, k10temp, zenpower, acpitz); discarded if absent.",
        [jsonpath("$.hwmon_cpu_max_c", discard_on_fail=True), heartbeat("{$LKH.HEARTBEAT}")],
        "temperature",
        fast=False,
        vt="FLOAT",
        units="°C",
        triggers=[tr_cpu_temp_warn, tr_cpu_temp_crit],
    )
    i_hwmon_nvme = dep_item(
        "hwmon_nvme_max_c",
        "linux.hwmon.nvme_max_c",
        "NVMe: Hwmon max temperature",
        "Highest temperature reported across NVMe hwmon sensors; discarded if absent.",
        [jsonpath("$.hwmon_nvme_max_c", discard_on_fail=True), heartbeat("{$LKH.HEARTBEAT}")],
        "temperature",
        fast=False,
        vt="FLOAT",
        units="°C",
        triggers=[tr_nvme_temp_warn, tr_nvme_temp_crit],
    )

    # Template graphs (3)
    graphs = [
        {
            "uuid": u("graph/tcp_segments"),
            "name": "Linux kernel: TCP segments/s",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": tpl_host, "key": i_tcp_in["key"]}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": tpl_host, "key": i_tcp_out["key"]}},
                {"sortorder": "2", "color": "F63100", "item": {"host": tpl_host, "key": i_tcp_retrans["key"]}},
            ],
        },
        {
            "uuid": u("graph/vm_paging"),
            "name": "Linux kernel: VM major page faults and swap/s",
            "graph_items": [
                {"color": "A54F10", "item": {"host": tpl_host, "key": i_vm_pgmajfault["key"]}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": tpl_host, "key": i_vm_pswpin["key"]}},
                {"sortorder": "2", "color": "F63100", "item": {"host": tpl_host, "key": i_vm_pswpout["key"]}},
            ],
        },
        {
            "uuid": u("graph/hwmon_temps"),
            "name": "Linux hardware: CPU and NVMe max temperatures",
            "graph_items": [
                {"color": "F63100", "item": {"host": tpl_host, "key": i_hwmon_cpu["key"]}},
                {"sortorder": "1", "color": "6C59DC", "item": {"host": tpl_host, "key": i_hwmon_nvme["key"]}},
            ],
        },
    ]

    dashboard = {
        "uuid": u("dashboard/overview"),
        "name": "Linux kernel and hardware telemetry overview",
        "pages": [{
            "name": "Overview",
            "widgets": [
                {
                    "type": "graph", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": tpl_host, "name": graphs[0]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LKHAA"},
                    ],
                },
                {
                    "type": "graph", "x": "36", "width": "36", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": tpl_host, "name": graphs[1]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LKHAB"},
                    ],
                },
                {
                    "type": "graph", "y": "5", "width": "72", "height": "5",
                    "fields": [
                        {"type": "GRAPH", "name": "graphid", "value": {"host": tpl_host, "name": graphs[2]["name"]}},
                        {"type": "STRING", "name": "reference", "value": "LKHAC"},
                    ],
                },
            ],
        }],
    }

    all_items = sorted([
        i_master_fast, i_master_slow,
        i_cpu_freq, i_file_nr, i_entropy,
        i_softnet_pkts, i_softnet_drop, i_softnet_sqz,
        i_tcp_estab, i_tcp_in, i_tcp_out, i_tcp_retrans,
        i_udp_in, i_udp_out, i_udp_rcvbuf,
        i_vm_pgfault, i_vm_pgmajfault, i_vm_pswpin, i_vm_pswpout,
        i_systemd_active, i_systemd_failed, i_hwmon_cpu, i_hwmon_nvme,
    ], key=lambda x: x["key"])

    description = f"""Monitors Linux kernel and hardware telemetry using Zabbix agent / agent 2 without requiring any additional background daemon.
Two UserParameter master items invoke a lightweight POSIX sh + awk collector (files/linux-telemetry.sh):
  - linux.telemetry[fast] (default 1s): /proc/vmstat paging & swap, /proc/net/snmp TCP & UDP, /proc/net/softnet_stat, entropy pool, allocated file handles, and average CPU scaling frequency.
  - linux.telemetry[slow] (default 30s): systemd active/failed unit counts and CPU/NVMe hwmon max temperatures.
Setup: install files/linux-telemetry.sh to /usr/local/bin/linux-telemetry.sh (0755), drop files/20-linux-telemetry.conf into /etc/zabbix/zabbix_agent2.d/ (or zabbix_agentd.d/), restart the agent, and link the template.

Author: {AUTHOR}
Source: {REPO_URL}
License: MIT
Template version: {TEMPLATE_VERSION}"""

    lld_temps: dict = {
        "uuid": u("lld/temps"),
        "name": "Temperature sensors discovery",
    }
    if active:
        lld_temps["type"] = "ZABBIX_ACTIVE"
    lld_temps.update({
        "key": "linux.telemetry[temp.discovery]",
        "delay": "1h",
        "lifetime": "7d",
        "description": "Discovers all hardware temperature sensors exposed under /sys/class/hwmon/hwmon*/temp*_input.",
        "item_prototypes": [
            {
                "uuid": u("proto/hwmon_temp"),
                "name": "Temperature: {#TEMP.CHIP} {#TEMP.LABEL}",
                "type": "DEPENDENT",
                "key": "linux.hwmon.temp[{#TEMP.ID}]",
                "delay": "0",
                "history": "{$LKH.HISTORY.SLOW}",
                "trends": "{$LKH.TRENDS}",
                "value_type": "FLOAT",
                "units": "°C",
                "description": "Temperature reading for {#TEMP.CHIP} ({#TEMP.LABEL}) from /sys/class/hwmon.",
                "master_item": {"key": MASTER_SLOW},
                "preprocessing": [
                    jsonpath("$.temps['{#TEMP.ID}']", discard_on_fail=True),
                    heartbeat("{$LKH.HEARTBEAT}"),
                ],
                "tags": tags(("component", "temperature")),
            }
        ],
    })

    tpl = {
        "uuid": u("template"),
        "template": tpl_host,
        "name": tpl_name,
        "description": description,
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": all_items,
        "discovery_rules": [lld_temps],
        "tags": tags(("class", "os"), ("target", "linux")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "dashboards": [dashboard],
    }

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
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


def render(*, active: bool = False) -> str:
    return yaml.dump(
        build_template(active=active),
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=4096,
        default_flow_style=False,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--active", action="store_true", help="Generate/check the active-checks variant")
    ap.add_argument("--all", action="store_true", help="Generate/check both passive and active variants")
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()
    if args.all and (args.active or args.output is not None):
        ap.error("--all cannot be combined with --active or --output")

    targets = (
        [(False, OUTPUT), (True, OUTPUT_ACTIVE)]
        if args.all
        else [(args.active, args.output or (OUTPUT_ACTIVE if args.active else OUTPUT))]
    )
    for is_active, out_path in targets:
        text = render(active=is_active)
        if args.check:
            cur = out_path.read_text(encoding="utf-8") if out_path.exists() else ""
            if cur != text:
                print(f"{out_path} is stale: run tools/generate_template.py --all", file=sys.stderr)
                return 1
            print(f"{out_path} is up to date")
        else:
            out_path.write_text(text, encoding="utf-8")
            print(f"written {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
