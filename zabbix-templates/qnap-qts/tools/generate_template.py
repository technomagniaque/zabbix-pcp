#!/usr/bin/env python3
"""Generate the "QNAP QTS by SNMP (QTS-MIB)" Zabbix template (export format 7.0).

Compatible with Zabbix 7.0, 7.4 and 8.0. Exploits the full QTS-MIB (NAS.mib, enterprises.55062)
plus QNAP Storage/System MIB (enterprises.24681), HOST-RESOURCES-MIB (RAM/Swap), IF-MIB 64-bit
and ICMP ping using SNMP bulk walks + dependent items/LLD (zero unsupported items for absent
features such as redundant PSUs, mSATA cache, iSCSI LUNs or Fibre Channel ports).

Usage:
    python3 tools/generate_template.py                 # writes template_qnap_qts_snmp.yaml
    python3 tools/generate_template.py --check         # exit 1 if the file is stale
    python3 tools/generate_template.py --macros-md     # print the macro table

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import yaml

TEMPLATE_VERSION = "7.0-2"
EXPORT_VERSION = "7.0"
TEMPLATE = "QNAP QTS-MIB by SNMP"
TEMPLATE_NAME = "QNAP QTS by SNMP (QTS-MIB)"
T = TEMPLATE
GROUP = "Templates/Storage"
GROUP_UUID = "9f1d2f418a914c69a2c4f67b8e1102a1"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("b9d25c40-3f18-4e7a-9b14-550622468101")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_qnap_qts_snmp.yaml"

QTS = "1.3.6.1.4.1.55062.1"
Q24 = "1.3.6.1.4.1.24681.1"

OIDS = {
    # SNMPv2-MIB
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "sysContact": "1.3.6.1.2.1.1.4.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
    "sysLocation": "1.3.6.1.2.1.1.6.0",
    # IF-MIB
    "ifDescr": "1.3.6.1.2.1.2.2.1.2",
    "ifAdminStatus": "1.3.6.1.2.1.2.2.1.7",
    "ifOperStatus": "1.3.6.1.2.1.2.2.1.8",
    "ifInDiscards": "1.3.6.1.2.1.2.2.1.13",
    "ifInErrors": "1.3.6.1.2.1.2.2.1.14",
    "ifOutDiscards": "1.3.6.1.2.1.2.2.1.19",
    "ifOutErrors": "1.3.6.1.2.1.2.2.1.20",
    "ifName": "1.3.6.1.2.1.31.1.1.1.1",
    "ifHCInOctets": "1.3.6.1.2.1.31.1.1.1.6",
    "ifHCInUcastPkts": "1.3.6.1.2.1.31.1.1.1.7",
    "ifHCOutOctets": "1.3.6.1.2.1.31.1.1.1.10",
    "ifHCOutUcastPkts": "1.3.6.1.2.1.31.1.1.1.11",
    "ifHighSpeed": "1.3.6.1.2.1.31.1.1.1.15",
    "ifAlias": "1.3.6.1.2.1.31.1.1.1.18",
    # HOST-RESOURCES-MIB (RAM)
    "hrMemTotal": "1.3.6.1.2.1.25.2.3.1.5.1",
    "hrMemAvail": "1.3.6.1.2.1.25.2.3.1.5.11",
    # QNAP CPU & Performance (24681)
    "cpuUtilStr": f"{Q24}.2.1.0",
    "cpuCoreIndex": f"{Q24}.4.1.1.1.1.4.3.1.1",
    "cpuCoreUtil": f"{Q24}.4.1.1.1.1.4.3.1.3",
    "diskPerfIndex": f"{Q24}.4.1.11.5.6.2.1.1",
    "diskPerfBlvId": f"{Q24}.4.1.11.5.6.2.1.2",
    "diskPerfIops": f"{Q24}.4.1.11.5.6.2.1.3",
    "diskPerfLatency": f"{Q24}.4.1.11.5.6.2.1.4",
    # QTS-MIB (55062): Enclosures
    "encModel": f"{QTS}.10.34.1.3",
    "encSerial": f"{QTS}.10.34.1.4",
    "encName": f"{QTS}.10.34.1.6",
    "encTemp": f"{QTS}.10.34.1.7",
    # QNAP Fans & PSUs (24681 + 55062)
    "fanIndex": f"{Q24}.4.1.1.1.1.2.2.1.1",
    "fanStatus": f"{Q24}.4.1.1.1.1.2.2.1.4",
    "fanSpeed": f"{Q24}.4.1.1.1.1.2.2.1.5",
    "fanName": f"{QTS}.12.9.1.2",
    "psuIndex": f"{Q24}.4.1.1.1.1.3.2.1.1",
    "psuStatus": f"{Q24}.4.1.1.1.1.3.2.1.4",
    "psuFanSpeed": f"{Q24}.4.1.1.1.1.3.2.1.5",
    "psuTemp": f"{Q24}.4.1.1.1.1.3.2.1.6",
    # QTS-MIB (55062) + 24681: Disks
    "diskId": f"{QTS}.10.2.1.2",
    "diskVendor": f"{QTS}.10.2.1.3",
    "diskModel": f"{QTS}.10.2.1.4",
    "diskSerial": f"{QTS}.10.2.1.5",
    "diskType": f"{QTS}.10.2.1.6",
    "diskStatusStr": f"{QTS}.10.2.1.7",
    "diskTemp": f"{QTS}.10.2.1.8",
    "diskCapacity": f"{QTS}.10.2.1.9",
    "diskSmartCode": f"{Q24}.4.1.1.1.1.5.2.1.5",
    "diskHotSpare": f"{Q24}.4.1.1.1.1.5.2.1.7",
    # QTS-MIB (55062): SMART attributes table
    "smartDisk": f"{QTS}.10.3.1.2",
    "smartName": f"{QTS}.10.3.1.3",
    "smartId": f"{QTS}.10.3.1.4",
    "smartValue": f"{QTS}.10.3.1.5",
    "smartWorst": f"{QTS}.10.3.1.6",
    "smartThreshold": f"{QTS}.10.3.1.7",
    "smartRaw": f"{QTS}.10.3.1.8",
    "smartStatus": f"{QTS}.10.3.1.9",
    # QTS-MIB (55062): RAID
    "raidId": f"{QTS}.10.5.1.2",
    "raidDev": f"{QTS}.10.5.1.3",
    "raidStatus": f"{QTS}.10.5.1.4",
    "raidCapacity": f"{QTS}.10.5.1.5",
    "raidLevel": f"{QTS}.10.5.1.7",
    # QTS-MIB (55062): Storage Pools
    "poolId": f"{QTS}.10.7.1.2",
    "poolCapacity": f"{QTS}.10.7.1.3",
    "poolFree": f"{QTS}.10.7.1.4",
    "poolStatus": f"{QTS}.10.7.1.5",
    # QTS-MIB (55062): Volumes
    "volId": f"{QTS}.10.9.1.2",
    "volCapacity": f"{QTS}.10.9.1.3",
    "volFree": f"{QTS}.10.9.1.4",
    "volStateStr": f"{QTS}.10.9.1.5",
    "volSSDCache": f"{QTS}.10.9.1.6",       # volumeSSDCache no(0)/yes(1): QTS-MIB has no numeric volume status
    "volName": f"{QTS}.10.9.1.8",
    # QTS-MIB (55062): iSCSI LUNs
    "lunIndex": f"{Q24}.4.1.1.2.1.11.2.1.1",
    "lunName": f"{Q24}.4.1.1.2.1.11.2.1.3",
    "lunStatus": f"{Q24}.4.1.1.2.1.11.2.1.5",
    # QTS-MIB (55062): Applications (QPKG)
    "appName": f"{QTS}.15.1.1.2",
    "appVersion": f"{QTS}.15.1.1.3",
    "appDisplayPermission": f"{QTS}.15.1.1.6",  # adminOnly(0)/adminGroup(1)/everyUser(2): QTS-MIB has no app run state
}

_seen_uuid_names: set[str] = set()


def uid(name: str) -> str:
    if name in _seen_uuid_names:
        raise SystemExit(f"duplicate UUID seed: {name}")
    _seen_uuid_names.add(name)
    raw = bytearray(uuid.uuid5(UUID_NAMESPACE, "zabbix-template-qnap-qts/" + name).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def walk_val(o: str, discard_unchanged: str | None = None) -> list[dict]:
    steps = [{"type": "SNMP_WALK_VALUE", "parameters": [o, "0"], "error_handler": "DISCARD_VALUE"}]
    if discard_unchanged:
        steps.append({"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [discard_unchanged]})
    return steps


MACROS: list[tuple[str, str, str]] = [
    ("{$QNAP.INTERVAL.FAST}", "10s", "Fast SNMP bulk walk interval (interfaces 64-bit, CPU, RAM, disk IOPS/latency). 10s avoids overloading ARM QNAP SNMP agents (~3s walk time); lower to 1s-5s on x86 QNAP models."),
    ("{$QNAP.INTERVAL.SLOW}", "30s", "Slow SNMP bulk walk interval (enclosures, fans, PSUs, disks, RAID, pools, volumes, LUNs)."),
    ("{$QNAP.INTERVAL.SMART}", "5m", "SNMP bulk walk interval for detailed QTS-MIB SMART attribute table and QPKG applications."),
    ("{$QNAP.INTERVAL.ICMP}", "30s", "ICMP ping / loss / response time interval."),
    ("{$QNAP.HISTORY.FAST}", "60d", "History retention for fast metrics."),
    ("{$QNAP.HISTORY.SLOW}", "60d", "History retention for slow metrics."),
    ("{$QNAP.TRENDS}", "1095d", "Trends retention period."),
    ("{$QNAP.LLD.HEARTBEAT}", "1h", "Heartbeat for LLD unchanged-data discarding."),
    ("{$QNAP.SNMP.TIMEOUT}", "5m", "SNMP unavailability trigger window."),
    ("{$QNAP.ICMP.LOSS.WARN}", "20", "ICMP packet loss warning threshold (%)."),
    ("{$QNAP.ICMP.RESP.WARN}", "0.15", "ICMP response time warning threshold (s)."),
    ("{$QNAP.CPU.UTIL.WARN}", "90", "CPU utilization warning threshold (%)."),
    ("{$QNAP.MEM.UTIL.WARN}", "85", "Memory utilization warning threshold (%)."),
    ("{$QNAP.MEM.UTIL.CRIT}", "95", "Memory utilization critical threshold (%)."),
    ("{$QNAP.ENC.TEMP.WARN}", "60", "Enclosure temperature warning threshold (°C)."),
    ("{$QNAP.ENC.TEMP.CRIT}", "70", "Enclosure temperature critical threshold (°C)."),
    ("{$QNAP.HDD.TEMP.WARN}", "48", "Disk temperature warning threshold (°C)."),
    ("{$QNAP.HDD.TEMP.CRIT}", "55", "Disk temperature critical threshold (°C)."),
    ("{$QNAP.POOL.FREE.WARN}", "15", "Storage pool low free space warning threshold (%)."),
    ("{$QNAP.POOL.FREE.CRIT}", "5", "Storage pool critical free space threshold (%)."),
    ("{$QNAP.VOLUME.FREE.WARN}", "15", "Volume low free space warning threshold (%)."),
    ("{$QNAP.VOLUME.FREE.CRIT}", "5", "Volume critical free space threshold (%)."),
    ("{$QNAP.IFCONTROL}", "1", "Set to 0 (with interface context) to suppress link-down alerts on unused ports."),
    ("{$QNAP.IF.NAME.MATCHES}", "^.*$", "Regex of network interfaces to discover."),
    ("{$QNAP.IF.NAME.NOT_MATCHES}", "^(lo|dummy[0-9]*|docker[0-9]*|lxc.*|veth.*)$", "Regex of network interfaces to exclude."),
    ("{$QNAP.ENCLOSURE.NOT_MATCHES}", "^(BOOT|USB)$", "Regex of synthetic enclosure models (BOOT/USB) to exclude."),
    ("{$QNAP.APP.NAME.MATCHES}", "^.*$", "Regex of QPKG applications to discover (set to '^$' to disable QPKG discovery)."),
]

FAST_MASTER = "qnap.fast.get"
SLOW_MASTER = "qnap.slow.get"
SMART_MASTER = "qnap.smart.get"

FAST_WALK_OIDS = [
    OIDS["ifHCInOctets"],
    OIDS["ifHCOutOctets"],
    OIDS["ifHCInUcastPkts"],
    OIDS["ifHCOutUcastPkts"],
    OIDS["ifOperStatus"],
    OIDS["ifInErrors"],
    OIDS["ifOutErrors"],
    OIDS["ifInDiscards"],
    OIDS["ifOutDiscards"],
    OIDS["hrMemTotal"],
    OIDS["hrMemAvail"],
    OIDS["cpuUtilStr"],
    f"{Q24}.4.1.1.1.1.4.3",     # cpuTable
    f"{Q24}.4.1.11.5.6.2",      # diskPerformanceTable
]

SLOW_WALK_OIDS = [
    # SNMPv2-MIB system scalars only: QTS answers sysORTable (1.3.6.1.2.1.1.9) partially, which made the
    # whole master walk "only partial data received" (name, uptime and LUN discovery unsupported).
    *(OIDS[k][:-2] for k in ("sysDescr", "sysUpTime", "sysContact", "sysName", "sysLocation")),  # without ".0": 512-char snmp_oid limit
    OIDS["ifName"],
    OIDS["ifDescr"],
    OIDS["ifAlias"],
    OIDS["ifHighSpeed"],
    f"{QTS}.10.2",              # diskTable
    f"{QTS}.10.5",              # raidTable
    f"{QTS}.10.7",              # storagepoolTable
    f"{QTS}.10.9",              # volumeTable
    f"{QTS}.10.34",             # enclosureTable
    f"{QTS}.12.9",              # systemFanTable (55062)
    f"{Q24}.4.1.1.1.1.2.2",     # systemFan2Table
    f"{Q24}.4.1.1.1.1.3.2",     # systemPowerTable
    f"{Q24}.4.1.1.1.1.5.2.1.5", # diskSmartCode
    f"{Q24}.4.1.1.1.1.5.2.1.7", # diskHotSpare
    f"{Q24}.4.1.1.2.1.11.2",    # lunTable
]

SMART_WALK_OIDS = [
    f"{QTS}.10.3",              # diskSMARTInfoTable
    f"{QTS}.15.1",              # applicationsTable
]

JS_IF_DISCO = """
var rows = JSON.parse(value);
var out = [];
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    r['{#IFNAME}'] = r['{#IFNAME}'] || r['{#IFDESCR}'] || ('if' + r['{#SNMPINDEX}']);
    r['{#IFALIAS}'] = r['{#IFALIAS}'] || '';
    out.push(r);
}
return JSON.stringify(out);
""".strip()

JS_PSU_DISCO = """
var rows = JSON.parse(value);
var out = [];
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    // Exclude desktop/dummy enclosures where fan speed and temp are both -1 or 0 without a real PSU
    if (String(r['{#PSU.FAN}']) === '-1' && String(r['{#PSU.TEMP}']) === '-1') continue;
    if (String(r['{#PSU.FAN}']) === '0' && String(r['{#PSU.TEMP}']) === '0') continue;
    out.push(r);
}
return JSON.stringify(out);
""".strip()


def dep_item(
    key: str,
    name: str,
    master: str,
    oid: str,
    *,
    vtype: str = "UNSIGNED",
    units: str = "",
    history: str = "{$QNAP.HISTORY.SLOW}",
    trends: str = "{$QNAP.TRENDS}",
    extra_pre: list[dict] | None = None,
    discard_hb: str | None = None,
    item_tags: list[dict] | None = None,
    valuemap: str | None = None,
    inventory: str | None = None,
    triggers: list[dict] | None = None,
) -> dict:
    pre = walk_val(oid, discard_hb)
    if extra_pre:
        pre = pre[:1] + extra_pre + pre[1:]
    d: dict = {
        "uuid": uid("item:" + key),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "delay": "0",
        "history": history,
        "master_item": {"key": master},
        "preprocessing": pre,
        "tags": item_tags or tags(("component", "system")),
    }
    if vtype != "UNSIGNED":
        d["value_type"] = vtype
    if vtype in ("CHAR", "TEXT", "LOG"):
        d["trends"] = "0"
    elif trends:
        d["trends"] = trends
    if units:
        d["units"] = units
    if valuemap:
        d["valuemap"] = {"name": valuemap}
    if inventory:
        d["inventory_link"] = inventory
    if triggers:
        d["triggers"] = triggers
    return d


def lld_rule(
    key: str,
    name: str,
    master: str,
    walk_map: list[str],
    item_protos: list[dict],
    *,
    js: str | None = None,
    filters: list[dict] | None = None,
    graph_protos: list[dict] | None = None,
    optional: bool = False,
) -> dict:
    # optional=True: the table may not exist at all on a model (e.g. no iSCSI LUN). An empty discovery is then
    # reported instead of discarding the value, which would leave a stale "unsupported" error on the rule.
    walk_step = {"type": "SNMP_WALK_TO_JSON", "parameters": walk_map, "error_handler": "DISCARD_VALUE"}
    if optional:
        walk_step.update(error_handler="CUSTOM_VALUE", error_handler_params="[]")
    pre: list[dict] = [walk_step]
    if js:
        pre.append({"type": "JAVASCRIPT", "parameters": [js]})
    pre.append({"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$QNAP.LLD.HEARTBEAT}"]})
    for p in item_protos:
        if "triggers" in p:
            p["trigger_prototypes"] = p.pop("triggers")
    r: dict = {
        "uuid": uid("lld:" + key),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "delay": "0",
        "master_item": {"key": master},
        "preprocessing": pre,
        "item_prototypes": item_protos,
    }
    if filters:
        r["filter"] = {"evaltype": "AND", "conditions": filters}
    if graph_protos:
        r["graph_prototypes"] = graph_protos
    return r


def build_items() -> list[dict]:
    return [
        {
            "uuid": uid("item:" + FAST_MASTER),
            "name": "QNAP: Fast SNMP walk (interfaces, CPU, RAM, disk performance)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(FAST_WALK_OIDS) + "]",
            "key": FAST_MASTER,
            "delay": "{$QNAP.INTERVAL.FAST}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item:" + SLOW_MASTER),
            "name": "QNAP: Slow SNMP walk (QTS-MIB enclosures, disks, RAID, pools, volumes, fans, PSUs)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(SLOW_WALK_OIDS) + "]",
            "key": SLOW_MASTER,
            "delay": "{$QNAP.INTERVAL.SLOW}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item:" + SMART_MASTER),
            "name": "QNAP: SMART attributes and QPKG apps walk (QTS-MIB)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(SMART_WALK_OIDS) + "]",
            "key": SMART_MASTER,
            "delay": "{$QNAP.INTERVAL.SMART}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "tags": tags(("component", "raw")),
        },
        # ICMP & Availability
        {
            "uuid": uid("item:icmpping"),
            "name": "ICMP ping",
            "type": "SIMPLE",
            "key": "icmpping",
            "delay": "{$QNAP.INTERVAL.ICMP}",
            "history": "{$QNAP.HISTORY.SLOW}",
            "trends": "{$QNAP.TRENDS}",
            "valuemap": {"name": "Service state"},
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [{
                "uuid": uid("trg:icmpping"),
                "expression": f"max(/{T}/icmpping,#3)=0",
                "name": "Unavailable by ICMP ping",
                "priority": "HIGH",
            }],
        },
        {
            "uuid": uid("item:icmppingloss"),
            "name": "ICMP loss",
            "type": "SIMPLE",
            "key": "icmppingloss",
            "delay": "{$QNAP.INTERVAL.ICMP}",
            "history": "{$QNAP.HISTORY.SLOW}",
            "trends": "{$QNAP.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [{
                "uuid": uid("trg:icmppingloss"),
                "expression": f"min(/{T}/icmppingloss,5m)>{{$QNAP.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100",
                "name": "High ICMP ping loss",
                "priority": "WARNING",
                "dependencies": [{"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
            }],
        },
        {
            "uuid": uid("item:icmppingsec"),
            "name": "ICMP response time",
            "type": "SIMPLE",
            "key": "icmppingsec",
            "delay": "{$QNAP.INTERVAL.ICMP}",
            "history": "{$QNAP.HISTORY.SLOW}",
            "trends": "{$QNAP.TRENDS}",
            "value_type": "FLOAT",
            "units": "s",
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [{
                "uuid": uid("trg:icmppingsec"),
                "expression": f"avg(/{T}/icmppingsec,5m)>{{$QNAP.ICMP.RESP.WARN}}",
                "name": "High ICMP ping response time",
                "priority": "WARNING",
                "dependencies": [{"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
            }],
        },
        {
            "uuid": uid("item:snmp.available"),
            "name": "SNMP agent availability",
            "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]",
            "delay": "{$QNAP.INTERVAL.SLOW}",
            "history": "{$QNAP.HISTORY.SLOW}",
            "trends": "{$QNAP.TRENDS}",
            "valuemap": {"name": "zabbix.host.available"},
            "tags": tags(("component", "health")),
            "triggers": [{
                "uuid": uid("trg:snmp.available"),
                "expression": f"max(/{T}/zabbix[host,snmp,available],{{$QNAP.SNMP.TIMEOUT}})=0",
                "name": "No SNMP data collection",
                "priority": "WARNING",
                "dependencies": [{"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
            }],
        },
        # System
        dep_item(
            "qnap.system.uptime", "System uptime", SLOW_MASTER, OIDS["sysUpTime"],
            units="uptime", extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.01"]}],
            triggers=[{
                "uuid": uid("trg:uptime"),
                "expression": f"last(/{T}/qnap.system.uptime)<10m",
                "name": "{HOST.NAME} has been restarted (uptime < 10m)",
                "priority": "WARNING",
                "manual_close": "YES",
                "dependencies": [{"name": "No SNMP data collection", "expression": f"max(/{T}/zabbix[host,snmp,available],{{$QNAP.SNMP.TIMEOUT}})=0"}],
            }],
        ),
        dep_item("qnap.system.name", "System name", SLOW_MASTER, OIDS["sysName"], vtype="CHAR", discard_hb="1h", inventory="NAME"),
        dep_item("qnap.system.descr", "System description (QTS version)", SLOW_MASTER, OIDS["sysDescr"], vtype="CHAR", discard_hb="1d", inventory="OS"),
        # CPU & RAM
        dep_item(
            "qnap.cpu.util", "CPU: Utilization", FAST_MASTER, OIDS["cpuUtilStr"],
            vtype="FLOAT", units="%", history="{$QNAP.HISTORY.FAST}",
            extra_pre=[{"type": "REGEX", "parameters": ["([0-9.]+)", "\\1"]}],
            item_tags=tags(("component", "cpu")),
            triggers=[{
                "uuid": uid("trg:cpu.util"),
                "expression": f"min(/{T}/qnap.cpu.util,15m)>={{$QNAP.CPU.UTIL.WARN}}",
                "name": "High CPU utilization (>={$QNAP.CPU.UTIL.WARN}% for 15m)",
                "opdata": "Current: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
            }],
        ),
        dep_item("qnap.memory.total", "Memory: Total", FAST_MASTER, OIDS["hrMemTotal"], units="B", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1024"]}], discard_hb="1h", item_tags=tags(("component", "memory"))),
        dep_item("qnap.memory.available", "Memory: Available", FAST_MASTER, OIDS["hrMemAvail"], units="B", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1024"]}], item_tags=tags(("component", "memory"))),
        {
            "uuid": uid("item:qnap.memory.util"),
            "name": "Memory: Utilization",
            "type": "CALCULATED",
            "key": "qnap.memory.util",
            "delay": "{$QNAP.INTERVAL.FAST}",
            "history": "{$QNAP.HISTORY.FAST}",
            "trends": "{$QNAP.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "params": "100-(last(//qnap.memory.available)/last(//qnap.memory.total)*100)",
            "tags": tags(("component", "memory")),
            "triggers": [
                {
                    "uuid": uid("trg:mem.warn"),
                    "expression": f"min(/{T}/qnap.memory.util,15m)>={{$QNAP.MEM.UTIL.WARN}}",
                    "name": "High memory utilization (>={$QNAP.MEM.UTIL.WARN}% for 15m)",
                    "opdata": "Used: {ITEM.LASTVALUE1}",
                    "priority": "WARNING",
                },
                {
                    "uuid": uid("trg:mem.crit"),
                    "expression": f"min(/{T}/qnap.memory.util,15m)>={{$QNAP.MEM.UTIL.CRIT}}",
                    "name": "Critical memory utilization (>={$QNAP.MEM.UTIL.CRIT}% for 15m)",
                    "opdata": "Used: {ITEM.LASTVALUE1}",
                    "priority": "HIGH",
                },
            ],
        },
    ]


def build_discovery_rules() -> list[dict]:
    return [
        # 1. Enclosures (QTS-MIB 55062.1.10.34)
        lld_rule(
            "qnap.enclosure.discovery", "Enclosures discovery (QTS-MIB)", SLOW_MASTER,
            ["{#ENC.MODEL}", OIDS["encModel"], "0", "{#ENC.NAME}", OIDS["encName"], "0"],
            [
                dep_item("qnap.enc.model[{#SNMPINDEX}]", "Enclosure #{#SNMPINDEX}: Model", SLOW_MASTER, OIDS["encModel"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "hardware"))),
                dep_item("qnap.enc.serial[{#SNMPINDEX}]", "Enclosure #{#SNMPINDEX}: Serial number", SLOW_MASTER, OIDS["encSerial"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "hardware"))),
                dep_item(
                    "qnap.enc.temp[{#SNMPINDEX}]", "Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): Temperature", SLOW_MASTER,
                    OIDS["encTemp"] + ".{#SNMPINDEX}", units="°C",
                    item_tags=tags(("component", "temperature")),
                    triggers=[
                        {
                            "uuid": uid("tp:enc.temp.warn"),
                            "expression": f"min(/{T}/qnap.enc.temp[{{#SNMPINDEX}}],10m)>={{$QNAP.ENC.TEMP.WARN}}",
                            "name": "Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): High temperature (>={$QNAP.ENC.TEMP.WARN}°C)",
                            "opdata": "Current: {ITEM.LASTVALUE1}",
                            "priority": "WARNING",
                        },
                        {
                            "uuid": uid("tp:enc.temp.crit"),
                            "expression": f"min(/{T}/qnap.enc.temp[{{#SNMPINDEX}}],5m)>={{$QNAP.ENC.TEMP.CRIT}}",
                            "name": "Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): Critical temperature (>={$QNAP.ENC.TEMP.CRIT}°C)",
                            "opdata": "Current: {ITEM.LASTVALUE1}",
                            "priority": "HIGH",
                        },
                    ],
                ),
            ],
            filters=[{"macro": "{#ENC.MODEL}", "value": "{$QNAP.ENCLOSURE.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}],
        ),
        # 2. CPU Cores
        lld_rule(
            "qnap.cpu.core.discovery", "CPU cores discovery", FAST_MASTER,
            ["{#CPU.IDX}", OIDS["cpuCoreIndex"], "0"],
            [
                dep_item("qnap.cpu.core.util[{#SNMPINDEX}]", "CPU core #{#CPU.IDX}: Utilization", FAST_MASTER, OIDS["cpuCoreUtil"] + ".{#SNMPINDEX}", units="%", history="{$QNAP.HISTORY.FAST}", item_tags=tags(("component", "cpu"))),
            ],
        ),
        # 3. Fans
        lld_rule(
            "qnap.fan.discovery", "Fans discovery", SLOW_MASTER,
            ["{#FAN.IDX}", OIDS["fanIndex"], "0"],
            [
                dep_item("qnap.fan.name[{#SNMPINDEX}]", "FAN #{#FAN.IDX}: Name", SLOW_MASTER, OIDS["fanName"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "fan"))),
                dep_item("qnap.fan.speed[{#SNMPINDEX}]", "FAN #{#FAN.IDX}: Speed", SLOW_MASTER, OIDS["fanSpeed"] + ".{#SNMPINDEX}", units="rpm", item_tags=tags(("component", "fan"))),
                dep_item(
                    "qnap.fan.status[{#SNMPINDEX}]", "FAN #{#FAN.IDX}: Status", SLOW_MASTER,
                    OIDS["fanStatus"] + ".{#SNMPINDEX}", vtype="FLOAT", valuemap="QNAP Alarm state",  # fail = -1 (signed)
                    item_tags=tags(("component", "fan")),
                    triggers=[{
                        "uuid": uid("tp:fan.status"),
                        "expression": f"last(/{T}/qnap.fan.status[{{#SNMPINDEX}}])<>0",
                        "name": "FAN #{#FAN.IDX}: Alarm state",
                        "priority": "HIGH",
                    }],
                ),
            ],
        ),
        # 4. Power Supplies (rack QNAPs with redundant PSUs)
        lld_rule(
            "qnap.psu.discovery", "Power supplies discovery", SLOW_MASTER,
            [
                "{#PSU.IDX}", OIDS["psuIndex"], "0",
                "{#PSU.FAN}", OIDS["psuFanSpeed"], "0",
                "{#PSU.TEMP}", OIDS["psuTemp"], "0",
            ],
            [
                dep_item(
                    "qnap.psu.status[{#SNMPINDEX}]", "PSU #{#PSU.IDX}: Status", SLOW_MASTER,
                    OIDS["psuStatus"] + ".{#SNMPINDEX}", vtype="FLOAT", valuemap="QNAP Alarm state",  # fail = -1 (signed)
                    item_tags=tags(("component", "power")),
                    triggers=[{
                        "uuid": uid("tp:psu.status"),
                        "expression": f"last(/{T}/qnap.psu.status[{{#SNMPINDEX}}])<>0",
                        "name": "PSU #{#PSU.IDX}: Faulty power supply",
                        "priority": "HIGH",
                    }],
                ),
                dep_item("qnap.psu.fan[{#SNMPINDEX}]", "PSU #{#PSU.IDX}: Fan speed", SLOW_MASTER, OIDS["psuFanSpeed"] + ".{#SNMPINDEX}", units="rpm", item_tags=tags(("component", "power"))),
                dep_item("qnap.psu.temp[{#SNMPINDEX}]", "PSU #{#PSU.IDX}: Temperature", SLOW_MASTER, OIDS["psuTemp"] + ".{#SNMPINDEX}", units="°C", item_tags=tags(("component", "power"))),
            ],
            js=JS_PSU_DISCO,
        ),
        # 5. Physical Disks (QTS-MIB 55062.1.10.2 + 24681)
        lld_rule(
            "qnap.disk.discovery", "Physical disks discovery (QTS-MIB)", SLOW_MASTER,
            [
                "{#DISK.ID}", OIDS["diskId"], "0",
                "{#DISK.MODEL}", OIDS["diskModel"], "0",
                "{#DISK.SERIAL}", OIDS["diskSerial"], "0",
            ],
            [
                dep_item("qnap.disk.vendor[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Vendor", SLOW_MASTER, OIDS["diskVendor"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.model[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Model", SLOW_MASTER, OIDS["diskModel"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.serial[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Serial number", SLOW_MASTER, OIDS["diskSerial"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.type[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Type", SLOW_MASTER, OIDS["diskType"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.capacity[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Capacity", SLOW_MASTER, OIDS["diskCapacity"] + ".{#SNMPINDEX}", units="B", discard_hb="1d", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.status.str[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Status text", SLOW_MASTER, OIDS["diskStatusStr"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "disk"))),
                dep_item("qnap.disk.hotspare[{#SNMPINDEX}]", "Disk #{#DISK.ID}: Hot spare", SLOW_MASTER, OIDS["diskHotSpare"] + ".{#SNMPINDEX}", valuemap="QNAP Hot Spare", discard_hb="1h", item_tags=tags(("component", "disk"))),
                dep_item(
                    "qnap.disk.smart[{#SNMPINDEX}]", "Disk #{#DISK.ID} ({#DISK.MODEL}): SMART state", SLOW_MASTER,
                    OIDS["diskSmartCode"] + ".{#SNMPINDEX}", vtype="FLOAT", valuemap="QNAP S.M.A.R.T State",
                    item_tags=tags(("component", "disk"), ("component", "smart")),
                    triggers=[{
                        "uuid": uid("tp:disk.smart"),
                        "expression": f"last(/{T}/qnap.disk.smart[{{#SNMPINDEX}}])<>0",
                        "name": "Disk #{#DISK.ID} ({#DISK.MODEL}): Faulty SMART state",
                        "opdata": "State: {ITEM.LASTVALUE1}",
                        "priority": "HIGH",
                    }],
                ),
                dep_item(
                    "qnap.disk.temp[{#SNMPINDEX}]", "Disk #{#DISK.ID} ({#DISK.MODEL}): Temperature", SLOW_MASTER,
                    OIDS["diskTemp"] + ".{#SNMPINDEX}", units="°C",
                    item_tags=tags(("component", "disk"), ("component", "temperature")),
                    triggers=[
                        {
                            "uuid": uid("tp:disk.temp.warn"),
                            "expression": f"min(/{T}/qnap.disk.temp[{{#SNMPINDEX}}],10m)>={{$QNAP.HDD.TEMP.WARN}}",
                            "name": "Disk #{#DISK.ID} ({#DISK.MODEL}): High temperature (>={$QNAP.HDD.TEMP.WARN}°C)",
                            "opdata": "Current: {ITEM.LASTVALUE1}",
                            "priority": "WARNING",
                        },
                        {
                            "uuid": uid("tp:disk.temp.crit"),
                            "expression": f"min(/{T}/qnap.disk.temp[{{#SNMPINDEX}}],5m)>={{$QNAP.HDD.TEMP.CRIT}}",
                            "name": "Disk #{#DISK.ID} ({#DISK.MODEL}): Critical temperature (>={$QNAP.HDD.TEMP.CRIT}°C)",
                            "opdata": "Current: {ITEM.LASTVALUE1}",
                            "priority": "HIGH",
                        },
                    ],
                ),
            ],
        ),
        # 6. Disk Performance (IOPS & Latency)
        lld_rule(
            "qnap.disk.perf.discovery", "Disk performance discovery", FAST_MASTER,
            ["{#PERF.BLV}", OIDS["diskPerfBlvId"], "0"],
            [
                dep_item("qnap.disk.iops[{#SNMPINDEX}]", "Disk perf #{#PERF.BLV}: IOPS", FAST_MASTER, OIDS["diskPerfIops"] + ".{#SNMPINDEX}", units="iops", history="{$QNAP.HISTORY.FAST}", item_tags=tags(("component", "storage"))),
                dep_item("qnap.disk.latency[{#SNMPINDEX}]", "Disk perf #{#PERF.BLV}: Latency", FAST_MASTER, OIDS["diskPerfLatency"] + ".{#SNMPINDEX}", history="{$QNAP.HISTORY.FAST}", item_tags=tags(("component", "storage"))),
            ],
        ),
        # 7. Detailed SMART Attributes (QTS-MIB 55062.1.10.3)
        lld_rule(
            "qnap.smart.attr.discovery", "SMART attributes discovery (QTS-MIB)", SMART_MASTER,
            [
                "{#SMART.DISK}", OIDS["smartDisk"], "0",
                "{#SMART.NAME}", OIDS["smartName"], "0",
                "{#SMART.ID}", OIDS["smartId"], "0",
            ],
            [
                dep_item("qnap.smart.raw[{#SNMPINDEX}]", "SMART [{#SMART.DISK}] {#SMART.NAME} (ID {#SMART.ID}): Raw value", SMART_MASTER, OIDS["smartRaw"] + ".{#SNMPINDEX}", item_tags=tags(("component", "smart"), ("disk", "{#SMART.DISK}"))),
                dep_item("qnap.smart.val[{#SNMPINDEX}]", "SMART [{#SMART.DISK}] {#SMART.NAME} (ID {#SMART.ID}): Value", SMART_MASTER, OIDS["smartValue"] + ".{#SNMPINDEX}", item_tags=tags(("component", "smart"), ("disk", "{#SMART.DISK}"))),
                dep_item(
                    "qnap.smart.status[{#SNMPINDEX}]", "SMART [{#SMART.DISK}] {#SMART.NAME} (ID {#SMART.ID}): Status", SMART_MASTER,
                    OIDS["smartStatus"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h",
                    item_tags=tags(("component", "smart"), ("disk", "{#SMART.DISK}")),
                    triggers=[{
                        "uuid": uid("tp:smart.attr.status"),
                        "expression": f'last(/{T}/qnap.smart.status[{{#SNMPINDEX}}])<>"Good"',
                        "name": "SMART [{#SMART.DISK}] {#SMART.NAME}: Abnormal status ({ITEM.LASTVALUE1})",
                        "priority": "HIGH",
                    }],
                ),
            ],
        ),
        # 8. RAID Groups (QTS-MIB 55062.1.10.5)
        lld_rule(
            "qnap.raid.discovery", "RAID groups discovery (QTS-MIB)", SLOW_MASTER,
            ["{#RAID.ID}", OIDS["raidId"], "0", "{#RAID.DEV}", OIDS["raidDev"], "0"],
            [
                dep_item("qnap.raid.capacity[{#SNMPINDEX}]", "RAID #{#RAID.ID} ({#RAID.DEV}): Capacity", SLOW_MASTER, OIDS["raidCapacity"] + ".{#SNMPINDEX}", units="B", discard_hb="1h", item_tags=tags(("component", "raid"))),
                dep_item("qnap.raid.level[{#SNMPINDEX}]", "RAID #{#RAID.ID} ({#RAID.DEV}): Level", SLOW_MASTER, OIDS["raidLevel"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "raid"))),
                dep_item(
                    "qnap.raid.status[{#SNMPINDEX}]", "RAID #{#RAID.ID} ({#RAID.DEV}): Status", SLOW_MASTER,
                    OIDS["raidStatus"] + ".{#SNMPINDEX}", vtype="CHAR",
                    item_tags=tags(("component", "raid")),
                    triggers=[{
                        "uuid": uid("tp:raid.status"),
                        "expression": f'find(/{T}/qnap.raid.status[{{#SNMPINDEX}}],,"iregexp","^(Ready|Synchronizing)")=0',
                        "name": "RAID #{#RAID.ID} ({#RAID.DEV}): Degraded or faulty state ({ITEM.LASTVALUE1})",
                        "priority": "HIGH",
                        "manual_close": "YES",
                    }],
                ),
            ],
        ),
        # 9. Storage Pools (QTS-MIB 55062.1.10.7)
        lld_rule(
            "qnap.pool.discovery", "Storage pools discovery (QTS-MIB)", SLOW_MASTER,
            ["{#POOL.ID}", OIDS["poolId"], "0"],
            [
                dep_item("qnap.pool.capacity[{#SNMPINDEX}]", "Pool #{#POOL.ID}: Capacity", SLOW_MASTER, OIDS["poolCapacity"] + ".{#SNMPINDEX}", units="B", item_tags=tags(("component", "pool"))),
                dep_item("qnap.pool.free[{#SNMPINDEX}]", "Pool #{#POOL.ID}: Free size", SLOW_MASTER, OIDS["poolFree"] + ".{#SNMPINDEX}", units="B", item_tags=tags(("component", "pool"))),
                {
                    "uuid": uid("ip:pool.freepct"),
                    "name": "Pool #{#POOL.ID}: Free space in %",
                    "type": "CALCULATED",
                    "key": "qnap.pool.freepct[{#SNMPINDEX}]",
                    "delay": "{$QNAP.INTERVAL.SLOW}",
                    "history": "{$QNAP.HISTORY.SLOW}",
                    "trends": "{$QNAP.TRENDS}",
                    "value_type": "FLOAT",
                    "units": "%",
                    "params": "last(//qnap.pool.free[{#SNMPINDEX}])/last(//qnap.pool.capacity[{#SNMPINDEX}])*100",
                    "tags": tags(("component", "pool")),
                    "trigger_prototypes": [
                        {
                            "uuid": uid("tp:pool.free.warn"),
                            "expression": f"last(/{T}/qnap.pool.freepct[{{#SNMPINDEX}}])<{{$QNAP.POOL.FREE.WARN}}",
                            "name": "Pool #{#POOL.ID}: Low free space (<{$QNAP.POOL.FREE.WARN}%)",
                            "opdata": "Free: {ITEM.LASTVALUE1}",
                            "priority": "WARNING",
                        },
                        {
                            "uuid": uid("tp:pool.free.crit"),
                            "expression": f"last(/{T}/qnap.pool.freepct[{{#SNMPINDEX}}])<{{$QNAP.POOL.FREE.CRIT}}",
                            "name": "Pool #{#POOL.ID}: Critical free space (<{$QNAP.POOL.FREE.CRIT}%)",
                            "opdata": "Free: {ITEM.LASTVALUE1}",
                            "priority": "HIGH",
                        },
                    ],
                },
                dep_item(
                    "qnap.pool.status[{#SNMPINDEX}]", "Pool #{#POOL.ID}: Status", SLOW_MASTER,
                    OIDS["poolStatus"] + ".{#SNMPINDEX}", vtype="FLOAT", valuemap="QNAP Storage pool status",  # faults are negative item_tags=tags(("component", "pool")),
                    triggers=[{
                        "uuid": uid("tp:pool.status"),
                        # Negative values are faults (error/notReady/warning/removing/locked); positive
                        # values are normal transitional states (Qtier, scrubbing, resilvering...).
                        "expression": f"last(/{T}/qnap.pool.status[{{#SNMPINDEX}}])<0",
                        "opdata": "State: {ITEM.LASTVALUE1}",
                        "name": "Pool #{#POOL.ID}: Faulty state",
                        "priority": "HIGH",
                    }],
                ),
            ],
        ),
        # 10. Volumes (QTS-MIB 55062.1.10.9)
        lld_rule(
            "qnap.volume.discovery", "Volumes discovery (QTS-MIB)", SLOW_MASTER,
            ["{#VOL.ID}", OIDS["volId"], "0", "{#VOL.NAME}", OIDS["volName"], "0"],
            [
                dep_item("qnap.volume.capacity[{#SNMPINDEX}]", "Volume {#VOL.NAME} (#{#VOL.ID}): Capacity", SLOW_MASTER, OIDS["volCapacity"] + ".{#SNMPINDEX}", units="B", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1024"]}], item_tags=tags(("component", "volume"))),
                dep_item("qnap.volume.free[{#SNMPINDEX}]", "Volume {#VOL.NAME} (#{#VOL.ID}): Free space", SLOW_MASTER, OIDS["volFree"] + ".{#SNMPINDEX}", units="B", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1024"]}], item_tags=tags(("component", "volume"))),
                {
                    "uuid": uid("ip:vol.freepct"),
                    "name": "Volume {#VOL.NAME} (#{#VOL.ID}): Free space in %",
                    "type": "CALCULATED",
                    "key": "qnap.volume.freepct[{#SNMPINDEX}]",
                    "delay": "{$QNAP.INTERVAL.SLOW}",
                    "history": "{$QNAP.HISTORY.SLOW}",
                    "trends": "{$QNAP.TRENDS}",
                    "value_type": "FLOAT",
                    "units": "%",
                    "params": "last(//qnap.volume.free[{#SNMPINDEX}])/last(//qnap.volume.capacity[{#SNMPINDEX}])*100",
                    "tags": tags(("component", "volume")),
                    "trigger_prototypes": [
                        {
                            "uuid": uid("tp:vol.free.warn"),
                            "expression": f"last(/{T}/qnap.volume.freepct[{{#SNMPINDEX}}])<{{$QNAP.VOLUME.FREE.WARN}}",
                            "name": "Volume {#VOL.NAME}: Low free space (<{$QNAP.VOLUME.FREE.WARN}%)",
                            "opdata": "Free: {ITEM.LASTVALUE1}",
                            "priority": "WARNING",
                        },
                        {
                            "uuid": uid("tp:vol.free.crit"),
                            "expression": f"last(/{T}/qnap.volume.freepct[{{#SNMPINDEX}}])<{{$QNAP.VOLUME.FREE.CRIT}}",
                            "name": "Volume {#VOL.NAME}: Critical free space (<{$QNAP.VOLUME.FREE.CRIT}%)",
                            "opdata": "Free: {ITEM.LASTVALUE1}",
                            "priority": "HIGH",
                        },
                    ],
                },
                dep_item("qnap.volume.state[{#SNMPINDEX}]", "Volume {#VOL.NAME} (#{#VOL.ID}): State", SLOW_MASTER, OIDS["volStateStr"] + ".{#SNMPINDEX}", vtype="CHAR", item_tags=tags(("component", "volume"))),
                # Key kept for history continuity: this column is volumeSSDCache, not a status.
                dep_item(
                    "qnap.volume.status[{#SNMPINDEX}]", "Volume {#VOL.NAME} (#{#VOL.ID}): SSD cache enabled", SLOW_MASTER,
                    OIDS["volSSDCache"] + ".{#SNMPINDEX}", valuemap="QNAP No/Yes", discard_hb="1h",
                    item_tags=tags(("component", "volume")),
                ),
            ],
        ),
        # 11. iSCSI LUNs
        lld_rule(
            "qnap.lun.discovery", "iSCSI LUNs discovery", SLOW_MASTER,
            ["{#LUN.IDX}", OIDS["lunIndex"], "0"],
            [
                dep_item("qnap.lun.name[{#SNMPINDEX}]", "LUN #{#LUN.IDX}: Name", SLOW_MASTER, OIDS["lunName"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "iscsi"))),
                dep_item(
                    "qnap.lun.status[{#SNMPINDEX}]", "LUN #{#LUN.IDX}: Status", SLOW_MASTER,
                    OIDS["lunStatus"] + ".{#SNMPINDEX}", vtype="FLOAT", valuemap="QNAP LUN Status",  # offline = -1 (signed)
                    item_tags=tags(("component", "iscsi")),
                    triggers=[{
                        "uuid": uid("tp:lun.status"),
                        "expression": f"last(/{T}/qnap.lun.status[{{#SNMPINDEX}}])<0",
                        "name": "LUN #{#LUN.IDX}: Offline",
                        "priority": "WARNING",
                    }],
                ),
            ],
            optional=True,
        ),
        # 12. Installed QPKG Applications (QTS-MIB 55062.1.15.1)
        lld_rule(
            "qnap.app.discovery", "Installed QPKG applications discovery (QTS-MIB)", SMART_MASTER,
            ["{#APP.NAME}", OIDS["appName"], "0"],
            [
                dep_item("qnap.app.version[{#SNMPINDEX}]", "App [{#APP.NAME}]: Version", SMART_MASTER, OIDS["appVersion"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d", item_tags=tags(("component", "application"))),
                dep_item("qnap.app.status[{#SNMPINDEX}]", "App [{#APP.NAME}]: Display permission", SMART_MASTER, OIDS["appDisplayPermission"] + ".{#SNMPINDEX}", valuemap="QNAP App display permission", discard_hb="1h", item_tags=tags(("component", "application"))),
            ],
            filters=[{"macro": "{#APP.NAME}", "value": "{$QNAP.APP.NAME.MATCHES}", "formulaid": "A"}],
        ),
        # 13. Network Interfaces (IF-MIB 64-bit ifXTable)
        lld_rule(
            "qnap.net.if.discovery", "Network interfaces discovery (IF-MIB 64-bit)", SLOW_MASTER,
            ["{#IFNAME}", OIDS["ifName"], "0", "{#IFDESCR}", OIDS["ifDescr"], "0", "{#IFALIAS}", OIDS["ifAlias"], "0"],
            [
                dep_item("qnap.net.if.in[{#SNMPINDEX}]", "Interface {#IFNAME}: Bits received", FAST_MASTER, OIDS["ifHCInOctets"] + ".{#SNMPINDEX}", units="bps", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
                dep_item("qnap.net.if.out[{#SNMPINDEX}]", "Interface {#IFNAME}: Bits sent", FAST_MASTER, OIDS["ifHCOutOctets"] + ".{#SNMPINDEX}", units="bps", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
                dep_item("qnap.net.if.in.err[{#SNMPINDEX}]", "Interface {#IFNAME}: Inbound errors", FAST_MASTER, OIDS["ifInErrors"] + ".{#SNMPINDEX}", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
                dep_item("qnap.net.if.out.err[{#SNMPINDEX}]", "Interface {#IFNAME}: Outbound errors", FAST_MASTER, OIDS["ifOutErrors"] + ".{#SNMPINDEX}", history="{$QNAP.HISTORY.FAST}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
                dep_item(
                    "qnap.net.if.status[{#SNMPINDEX}]", "Interface {#IFNAME}: Operational status", FAST_MASTER,
                    OIDS["ifOperStatus"] + ".{#SNMPINDEX}", history="{$QNAP.HISTORY.FAST}", valuemap="IF-MIB::ifOperStatus",
                    item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
                    triggers=[{
                        "uuid": uid("tp:if.down"),
                        "expression": (
                            f'{{$QNAP.IFCONTROL:"{{#IFNAME}}"}} = 1 and '
                            f'(last(/{T}/qnap.net.if.status[{{#SNMPINDEX}}])=2 and '
                            f'(last(/{T}/qnap.net.if.status[{{#SNMPINDEX}}],#1)<>last(/{T}/qnap.net.if.status[{{#SNMPINDEX}}],#2))=1)'
                        ),
                        "recovery_mode": "RECOVERY_EXPRESSION",
                        "recovery_expression": f'last(/{T}/qnap.net.if.status[{{#SNMPINDEX}}])<>2 or {{$QNAP.IFCONTROL:"{{#IFNAME}}"}} = 0',
                        "name": "Interface {#IFNAME}: Link down",
                        "priority": "AVERAGE",
                        "manual_close": "YES",
                    }],
                ),
                dep_item("qnap.net.if.speed[{#SNMPINDEX}]", "Interface {#IFNAME}: Speed", SLOW_MASTER, OIDS["ifHighSpeed"] + ".{#SNMPINDEX}", units="bps", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1000000"]}], discard_hb="1h", item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
            ],
            js=JS_IF_DISCO,
            filters=[
                {"macro": "{#IFNAME}", "value": "{$QNAP.IF.NAME.MATCHES}", "formulaid": "A"},
                {"macro": "{#IFNAME}", "value": "{$QNAP.IF.NAME.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            ],
            graph_protos=[
                {
                    "uuid": uid("gp:if.traffic"),
                    "name": "Interface {#IFNAME}: Network traffic",
                    "graph_items": [
                        {"drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "qnap.net.if.in[{#SNMPINDEX}]"}},
                        {"sortorder": "1", "drawtype": "BOLD_LINE", "color": "2774A4", "item": {"host": T, "key": "qnap.net.if.out[{#SNMPINDEX}]"}},
                    ],
                }
            ],
        ),
    ]


def build_valuemaps() -> list[dict]:
    return [
        {"uuid": uid("vm:service"), "name": "Service state", "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Up"}]},
        {"uuid": uid("vm:avail"), "name": "zabbix.host.available", "mappings": [{"value": "0", "newvalue": "not available"}, {"value": "1", "newvalue": "available"}, {"value": "2", "newvalue": "unknown"}]},
        {"uuid": uid("vm:ifoper"), "name": "IF-MIB::ifOperStatus", "mappings": [
            {"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"},
            {"value": "4", "newvalue": "unknown"}, {"value": "5", "newvalue": "dormant"}, {"value": "6", "newvalue": "notPresent"}, {"value": "7", "newvalue": "lowerLayerDown"},
        ]},
        {"uuid": uid("vm:alarm"), "name": "QNAP Alarm state", "mappings": [{"value": "-1", "newvalue": "Fail"}, {"value": "0", "newvalue": "Ok"}, {"value": "1", "newvalue": "Alarm"}]},
        {"uuid": uid("vm:hotspare"), "name": "QNAP Hot Spare", "mappings": [{"value": "0", "newvalue": "No"}, {"value": "1", "newvalue": "Yes"}]},
        {"uuid": uid("vm:lun"), "name": "QNAP LUN Status", "mappings": [{"value": "-1", "newvalue": "Offline"}, {"value": "0", "newvalue": "Ready"}, {"value": "1", "newvalue": "Connected"}]},
        {"uuid": uid("vm:smart"), "name": "QNAP S.M.A.R.T State", "mappings": [
            {"value": "-1", "newvalue": "Error"}, {"value": "0", "newvalue": "Good"}, {"value": "1", "newvalue": "Warning"}, {"value": "2", "newvalue": "Abnormal"},
        ]},
        {"uuid": uid("vm:app"), "name": "QNAP App display permission", "mappings": [{"value": "0", "newvalue": "Admin only"}, {"value": "1", "newvalue": "Admin group"}, {"value": "2", "newvalue": "Every user"}]},
        {"uuid": uid("vm:noyes"), "name": "QNAP No/Yes", "mappings": [{"value": "0", "newvalue": "No"}, {"value": "1", "newvalue": "Yes"}]},
        {"uuid": uid("vm:pool"), "name": "QNAP Storage pool status", "mappings": [
            {"value": "-6", "newvalue": "SED locked"}, {"value": "-5", "newvalue": "Detaching"}, {"value": "-4", "newvalue": "Removing / SED locked (QuTS hero)"},
            {"value": "-3", "newvalue": "Error"}, {"value": "-2", "newvalue": "Not ready"}, {"value": "-1", "newvalue": "Warning"}, {"value": "0", "newvalue": "Ready"},
        ]},
    ]


def build_dashboards() -> list[dict]:
    return [
        {
            "uuid": uid("dash:overview"),
            "name": "QNAP QTS Overview",
            "pages": [
                {
                    "name": "CPU & Memory",
                    "widgets": [
                        {
                            "type": "svggraph", "name": "CPU utilization", "width": "12", "height": "5",
                            "fields": [
                                {"type": "INTEGER", "name": "ds.0.dataset_type", "value": "0"},
                                {"type": "STRING", "name": "ds.0.items.0", "value": "CPU: Utilization"},
                                {"type": "STRING", "name": "ds.0.color.0", "value": "1A7C11"},
                            ],
                        },
                        {
                            "type": "svggraph", "name": "Memory utilization", "x": "12", "width": "12", "height": "5",
                            "fields": [
                                {"type": "INTEGER", "name": "ds.0.dataset_type", "value": "0"},
                                {"type": "STRING", "name": "ds.0.items.0", "value": "Memory: Utilization"},
                                {"type": "STRING", "name": "ds.0.color.0", "value": "2774A4"},
                            ],
                        },
                    ],
                },
                {
                    "name": "Network Interfaces",
                    "widgets": [
                        {
                            "type": "graphprototype", "name": "Interfaces traffic", "width": "24", "height": "6",
                            "fields": [
                                {"type": "INTEGER", "name": "source_type", "value": "2"},
                                {"type": "INTEGER", "name": "columns", "value": "2"},
                                {"type": "INTEGER", "name": "rows", "value": "2"},
                                {"type": "GRAPH_PROTOTYPE", "name": "graphid", "value": {"host": T, "name": "Interface {#IFNAME}: Network traffic"}},
                            ],
                        }
                    ],
                },
            ],
        }
    ]



TRIGGER_DESCRIPTIONS: dict[str, str] = {
    'Unavailable by ICMP ping':
        'Fires when the last 3 ICMP echo checks all failed (icmpping = 0). Check network reachability, the NAS power and link state, and any firewall blocking ICMP.',
    'High ICMP ping loss':
        'Fires when the minimum ICMP packet loss over 5 minutes is above {$QNAP.ICMP.LOSS.WARN}% but below 100%. Check the network path and link quality; total loss is reported by the unavailability trigger.',
    'High ICMP ping response time':
        'Fires when the average ICMP response time over 5 minutes is above {$QNAP.ICMP.RESP.WARN} s. Check network congestion and the load of the NAS.',
    'No SNMP data collection':
        'Fires when Zabbix has had no successful SNMP data collection from the host during {$QNAP.SNMP.TIMEOUT}. Check the SNMP service and community or credentials on the NAS, the allowed addresses and the network path.',
    '{HOST.NAME} has been restarted (uptime < 10m)':
        'Fires when the system uptime is below 10 minutes, meaning the NAS rebooted recently. Check whether the restart was planned and why it happened; it can be closed manually.',
    'High CPU utilization (>={$QNAP.CPU.UTIL.WARN}% for 15m)':
        'Fires when even the lowest CPU utilization over 15 minutes is at or above {$QNAP.CPU.UTIL.WARN}%. Check running services, backups, indexing or scans on the NAS.',
    'High memory utilization (>={$QNAP.MEM.UTIL.WARN}% for 15m)':
        'Fires when even the lowest memory utilization over 15 minutes is at or above {$QNAP.MEM.UTIL.WARN}%. Check which applications and services use memory; the critical trigger fires at {$QNAP.MEM.UTIL.CRIT}%.',
    'Critical memory utilization (>={$QNAP.MEM.UTIL.CRIT}% for 15m)':
        'Fires when even the lowest memory utilization over 15 minutes is at or above {$QNAP.MEM.UTIL.CRIT}%. Check which applications and services use memory and stop or restart the faulty one before the NAS starts failing.',
    'Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): High temperature (>={$QNAP.ENC.TEMP.WARN}°C)':
        'Fires when the enclosure temperature stays at or above {$QNAP.ENC.TEMP.WARN}°C for 10 minutes. Check fans, airflow and the room temperature.',
    'Enclosure #{#SNMPINDEX} ({#ENC.MODEL}): Critical temperature (>={$QNAP.ENC.TEMP.CRIT}°C)':
        'Fires when the enclosure temperature stays at or above {$QNAP.ENC.TEMP.CRIT}°C for 5 minutes. Check fans, airflow and the room temperature immediately.',
    'FAN #{#FAN.IDX}: Alarm state':
        'Fires when the fan status reported by the NAS is anything other than normal (status <> 0). Check that the fan turns freely and is connected, and replace it if the alarm stays.',
    'PSU #{#PSU.IDX}: Faulty power supply':
        'Fires when the power supply status reported by the NAS is anything other than normal (status <> 0). Check the power cable, the outlet or UPS and the PSU itself, and replace it if needed.',
    'Disk #{#DISK.ID} ({#DISK.MODEL}): Faulty SMART state':
        'Fires when the S.M.A.R.T. state reported for the disk is anything other than normal (state <> 0). Check the SMART details of the disk and the RAID state, and plan a replacement.',
    'Disk #{#DISK.ID} ({#DISK.MODEL}): High temperature (>={$QNAP.HDD.TEMP.WARN}°C)':
        'Fires when the disk temperature stays at or above {$QNAP.HDD.TEMP.WARN}°C for 10 minutes. Check fans, airflow and the room temperature.',
    'Disk #{#DISK.ID} ({#DISK.MODEL}): Critical temperature (>={$QNAP.HDD.TEMP.CRIT}°C)':
        'Fires when the disk temperature stays at or above {$QNAP.HDD.TEMP.CRIT}°C for 5 minutes. Check fans and cooling immediately.',
    'SMART [{#SMART.DISK}] {#SMART.NAME}: Abnormal status ({ITEM.LASTVALUE1})':
        'Fires when the status of this detailed S.M.A.R.T. attribute is anything other than "Good". Check the attribute value and the other SMART attributes of the same disk, and plan a replacement if it keeps degrading.',
    'RAID #{#RAID.ID} ({#RAID.DEV}): Degraded or faulty state ({ITEM.LASTVALUE1})':
        'Fires when the RAID group status does not start with Ready or Synchronizing, for example degraded or failed. Check the failed disk, start a rebuild or replace the disk, and verify the backups; it can be closed manually.',
    'Pool #{#POOL.ID}: Low free space (<{$QNAP.POOL.FREE.WARN}%)':
        'Fires when the free space of the storage pool is below {$QNAP.POOL.FREE.WARN}%. Delete or move data, or extend the pool; the critical trigger fires below {$QNAP.POOL.FREE.CRIT}%.',
    'Pool #{#POOL.ID}: Critical free space (<{$QNAP.POOL.FREE.CRIT}%)':
        'Fires when the free space of the storage pool is below {$QNAP.POOL.FREE.CRIT}%. Free space or extend the pool right away to avoid write failures.',
    'Pool #{#POOL.ID}: Faulty state':
        'Fires when the storage pool status is negative (warning, not ready, error, detaching, removing or locked, see the value map). Check the pool, its disks and the QTS storage manager.',
    'Volume {#VOL.NAME}: Low free space (<{$QNAP.VOLUME.FREE.WARN}%)':
        'Fires when the free space of the volume is below {$QNAP.VOLUME.FREE.WARN}%. Delete or move data, or extend the volume; the critical trigger fires below {$QNAP.VOLUME.FREE.CRIT}%.',
    'Volume {#VOL.NAME}: Critical free space (<{$QNAP.VOLUME.FREE.CRIT}%)':
        'Fires when the free space of the volume is below {$QNAP.VOLUME.FREE.CRIT}%. Free space or extend the volume right away to avoid write failures.',
    'LUN #{#LUN.IDX}: Offline':
        'Fires when the iSCSI LUN status is negative, meaning the LUN is offline. Check the LUN and its iSCSI target in QTS, and the pool or volume that holds it.',
    'Interface {#IFNAME}: Link down':
        'Fires when the interface operational status becomes down (2) after a state change, only if {$QNAP.IFCONTROL} is 1 for this interface. Check the cable, the switch port and the peer; set {$QNAP.IFCONTROL:"<interface>"} to 0 to ignore a port that is normally unused.',
}


def apply_trigger_descriptions(export: dict) -> dict:
    """Add the description of every trigger and trigger prototype (matched by name)."""
    used: set[str] = set()

    def visit(obj: dict) -> None:
        for key in ("triggers", "trigger_prototypes"):
            for trg in obj.get(key, []):
                text = TRIGGER_DESCRIPTIONS.get(trg["name"])
                if text is not None:
                    trg["description"] = text
                    used.add(trg["name"])
        for sub in ("items", "item_prototypes", "discovery_rules"):
            for child in obj.get(sub, []):
                visit(child)

    for tpl in export["zabbix_export"]["templates"]:
        visit(tpl)
    unused = set(TRIGGER_DESCRIPTIONS) - used
    if unused:
        raise SystemExit(f"Unused trigger descriptions: {sorted(unused)}")
    return export


def build_export() -> dict:
    _seen_uuid_names.clear()
    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
            "templates": [
                {
                    "uuid": uid("template"),
                    "template": TEMPLATE,
                    "name": TEMPLATE_NAME,
                    "description": (
                        "Generic QNAP QTS NAS template exploiting QTS-MIB (NAS.mib, enterprises.55062), "
                        "QNAP Storage/System MIB (enterprises.24681), HOST-RESOURCES-MIB, IF-MIB 64-bit and ICMP ping.\n"
                        "Uses SNMP bulk walks with dependent items and dependent LLD (enclosures, CPU, RAM, fans, "
                        "PSUs, disks, detailed SMART attributes, RAID, pools, volumes, disk IOPS/latency, iSCSI LUNs, QPKG apps).\n"
                        f"Author: {AUTHOR} | License: MIT"
                    ),
                    "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                    "groups": [{"name": GROUP}],
                    "items": build_items(),
                    "discovery_rules": build_discovery_rules(),
                    "tags": tags(("class", "storage"), ("target", "qnap")),
                    "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                    "dashboards": build_dashboards(),
                    "valuemaps": build_valuemaps(),
                }
            ],
        }
    }


_PRIO = ["NOT_CLASSIFIED", "INFO", "WARNING", "AVERAGE", "HIGH", "DISASTER"]


def add_severity_dependencies(tpl: dict) -> None:
    """Make a lower-severity threshold trigger depend on the next higher one
    on the same item, so that crossing the critical threshold does not also
    leave the warning problem open (duplicate alerts)."""
    import re as _re

    def _items(node: dict) -> list[dict]:
        out = list(node.get("items", []))
        for rule in node.get("discovery_rules", []):
            out += rule.get("item_prototypes", [])
        return out

    for item in _items(tpl):
        for key in ("triggers", "trigger_prototypes"):
            trigs = item.get(key, [])
            groups: dict[str, list[dict]] = {}
            for t in trigs:
                e = t["expression"]
                keys = set(_re.findall(r"\((?:/[^/]+/)([^,()]+(?:\[[^\]]*\])?)", e))
                if len(keys) != 1 or not _re.match(r"^(min|max|avg|last)\(", e) or "{$" not in e:
                    continue
                if "recovery_expression" in t and not t.get("recovery_expression"):
                    continue
                groups.setdefault(next(iter(keys)), []).append(t)
            for grp in groups.values():
                grp.sort(key=lambda t: _PRIO.index(t["priority"]))
                for low, high in zip(grp, grp[1:]):
                    if _PRIO.index(low["priority"]) == _PRIO.index(high["priority"]) or low.get("dependencies"):
                        continue
                    d = {"name": high["name"], "expression": high["expression"]}
                    if "recovery_expression" in high:
                        d["recovery_expression"] = high["recovery_expression"]
                    low["dependencies"] = [d]


def render_yaml() -> str:
    exp = build_export()
    add_severity_dependencies(exp["zabbix_export"]["templates"][0])
    return yaml.safe_dump(apply_trigger_descriptions(exp), sort_keys=False, allow_unicode=True, width=120)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--macros-md", action="store_true")
    args = ap.parse_args()
    if args.macros_md:
        print("| Macro | Default | Description |\n| --- | --- | --- |")
        for m, v, d in MACROS:
            print(f"| `{m}` | `{v}` | {d} |")
        return 0
    content = render_yaml()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != content:
            print(f"FAIL: {OUTPUT} is out of date. Run tools/generate_template.py", file=sys.stderr)
            return 1
        print(f"OK: {OUTPUT.name} is up to date")
        return 0
    OUTPUT.write_text(content, encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(content)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
