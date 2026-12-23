#!/usr/bin/env python3
"""Generate the "MikroTik RouterOS by SNMP (MIKROTIK-MIB)" Zabbix template (export format 7.0).

Compatible with Zabbix 7.0, 7.4 and 8.0. Uses SNMP bulk walks + dependent items/LLD so
any MikroTik device (hAP, RB5009, CRS, CCR, cAP, LTE...) gets full MIKROTIK-MIB coverage
with zero unsupported items for absent hardware features (SFP, PoE, VRRP, Netwatch, Wi-Fi...).

Usage:
    python3 tools/generate_template.py                 # writes template_mikrotik_mib_snmp.yaml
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
TEMPLATE = "MikroTik RouterOS MIKROTIK-MIB by SNMP"
TEMPLATE_NAME = "MikroTik RouterOS by SNMP (MIKROTIK-MIB)"
T = TEMPLATE
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("a4b82e10-9c74-4d62-8b3e-149880000001")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_mikrotik_mib_snmp.yaml"

# --------------------------------------------------------------------------
# OID Registry (MIKROTIK-MIB 1.3.6.1.4.1.14988 + RFC standard MIBs)
# --------------------------------------------------------------------------
MT = "1.3.6.1.4.1.14988.1.1"

OIDS = {
    # SNMPv2-MIB
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysObjectID": "1.3.6.1.2.1.1.2.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "sysContact": "1.3.6.1.2.1.1.4.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
    "sysLocation": "1.3.6.1.2.1.1.6.0",
    # IF-MIB
    "ifDescr": "1.3.6.1.2.1.2.2.1.2",
    "ifType": "1.3.6.1.2.1.2.2.1.3",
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
    # HOST-RESOURCES-MIB
    "hrStorageType": "1.3.6.1.2.1.25.2.3.1.2",
    "hrStorageDescr": "1.3.6.1.2.1.25.2.3.1.3",
    "hrStorageAllocationUnits": "1.3.6.1.2.1.25.2.3.1.4",
    "hrStorageSize": "1.3.6.1.2.1.25.2.3.1.5",
    "hrStorageUsed": "1.3.6.1.2.1.25.2.3.1.6",
    "hrProcessorLoad": "1.3.6.1.2.1.25.3.3.1.2",
    # MIKROTIK-MIB: Health & GaugeTable
    "mtxrHlProcessorFrequency": f"{MT}.3.14.0",
    "mtxrGaugeName": f"{MT}.3.100.1.2",
    "mtxrGaugeValue": f"{MT}.3.100.1.3",
    "mtxrGaugeUnit": f"{MT}.3.100.1.4",
    # MIKROTIK-MIB: License & System
    "mtxrLicSoftwareId": f"{MT}.4.1.0",
    "mtxrLicLevel": f"{MT}.4.3.0",
    "mtxrLicVersion": f"{MT}.4.4.0",
    "mtxrLicUpgradableTo": f"{MT}.4.5.0",
    "mtxrHotspotActiveUserCount": f"{MT}.5.2.0",
    "mtxrHotspotHostCount": f"{MT}.5.3.0",
    "mtxrDHCPLeaseCount": f"{MT}.6.1.0",
    "mtxrSerialNumber": f"{MT}.7.3.0",
    "mtxrFirmwareVersion": f"{MT}.7.4.0",
    "mtxrBuildTime": f"{MT}.7.6.0",
    "mtxrFirmwareUpgradeVersion": f"{MT}.7.7.0",
    "mtxrDisplayName": f"{MT}.7.8.0",
    "mtxrBoardName": f"{MT}.7.9.0",
    # Neighbors (MNDP/LLDP/CDP)
    "mtxrNeighborIpAddress": f"{MT}.11.1.1.2",
    "mtxrNeighborVersion": f"{MT}.11.1.1.4",
    "mtxrNeighborPlatform": f"{MT}.11.1.1.5",
    "mtxrNeighborIdentity": f"{MT}.11.1.1.6",
    # Interface Hardware Stats (64-bit)
    "mtxrIfStatsName": f"{MT}.14.1.1.2",
    "mtxrIfStatsDriverRxBytes": f"{MT}.14.1.1.11",
    "mtxrIfStatsDriverRxPkts": f"{MT}.14.1.1.12",
    "mtxrIfStatsDriverTxBytes": f"{MT}.14.1.1.13",
    "mtxrIfStatsDriverTxPkts": f"{MT}.14.1.1.14",
    "mtxrIfStatsRxTooShort": f"{MT}.14.1.1.33",
    "mtxrIfStatsRxTooLong": f"{MT}.14.1.1.41",
    # PoE-Out
    "mtxrPOEName": f"{MT}.15.1.1.2",
    "mtxrPOEStatus": f"{MT}.15.1.1.3",
    "mtxrPOEVoltage": f"{MT}.15.1.1.4",
    "mtxrPOECurrent": f"{MT}.15.1.1.5",
    "mtxrPOEPower": f"{MT}.15.1.1.6",
    # LTE Modem (the table has no name column: rows are indexed by ifIndex)
    "mtxrLTEModemSignalRSSI": f"{MT}.16.1.1.2",
    "mtxrLTEModemSignalRSRQ": f"{MT}.16.1.1.3",
    "mtxrLTEModemSignalRSRP": f"{MT}.16.1.1.4",
    "mtxrLTEModemSignalSINR": f"{MT}.16.1.1.7",
    # Partitions
    "mtxrPartitionName": f"{MT}.17.1.1.2",
    "mtxrPartitionSize": f"{MT}.17.1.1.3",
    "mtxrPartitionVersion": f"{MT}.17.1.1.4",
    "mtxrPartitionActive": f"{MT}.17.1.1.5",
    "mtxrPartitionRunning": f"{MT}.17.1.1.6",
    # Optical SFP / SFP+
    "mtxrOpticalName": f"{MT}.19.1.1.2",
    "mtxrOpticalRxLoss": f"{MT}.19.1.1.3",
    "mtxrOpticalTxFault": f"{MT}.19.1.1.4",
    "mtxrOpticalWavelength": f"{MT}.19.1.1.5",
    "mtxrOpticalTemperature": f"{MT}.19.1.1.6",
    "mtxrOpticalSupplyVoltage": f"{MT}.19.1.1.7",
    "mtxrOpticalTxBiasCurrent": f"{MT}.19.1.1.8",
    "mtxrOpticalTxPower": f"{MT}.19.1.1.9",
    "mtxrOpticalRxPower": f"{MT}.19.1.1.10",
    "mtxrOpticalVendorName": f"{MT}.19.1.1.11",
    "mtxrOpticalVendorSerial": f"{MT}.19.1.1.12",
    "mtxrOpticalModulePresent": f"{MT}.19.1.1.13",
    # IPsec (mtxrIPSec): number of IKE security associations (scalar)
    "mtxrIkeSACount": f"{MT}.20.1.0",
    # Wi-Fi Wave2 (wifi-qcom)
    "mtxrWifiCapsmanEnabled": f"{MT}.21.1.1.0",
    "mtxrCapEnabled": f"{MT}.21.2.1.0",
    "mtxrRemoteCapAddress": f"{MT}.21.3.1.2",
    "mtxrRemoteCapIdentity": f"{MT}.21.3.1.3",
    "mtxrRemoteCapVersion": f"{MT}.21.3.1.6",
    "mtxrRemoteCapState": f"{MT}.21.3.1.9",
    "mtxrWifiRegMac": f"{MT}.21.4.1.1",
    "mtxrWifiRegSsid": f"{MT}.21.4.1.3",
    "mtxrWifiRegSignal": f"{MT}.21.4.1.6",
    "mtxrWifiRegBand": f"{MT}.21.4.1.8",
    "mtxrWifiRegTxRate": f"{MT}.21.4.1.9",
    "mtxrWifiRegRxRate": f"{MT}.21.4.1.10",
    "mtxrWifiIfName": f"{MT}.21.5.1.2",
    "mtxrWifiIfSsid": f"{MT}.21.5.1.3",
    "mtxrWifiIfFreq": f"{MT}.21.5.1.4",
    "mtxrWifiIfChannel": f"{MT}.21.5.1.5",
    # Connection Tracking
    "mtxrCtTotalEntries": f"{MT}.22.1.0",
    "mtxrCtIP4Entries": f"{MT}.22.2.0",
    "mtxrCtIP6Entries": f"{MT}.22.3.0",
    # IP Pools
    "mtxrIpPoolName": f"{MT}.23.1.1.2",
    "mtxrIpPoolTotal": f"{MT}.23.1.1.3",
    "mtxrIpPoolUsed": f"{MT}.23.1.1.4",
    "mtxrIpPoolAvailable": f"{MT}.23.1.1.5",
    # Interfaces Extended (RouterOS 7)
    "mtxrIfName": f"{MT}.24.1.1.2",
    "mtxrIfFlags": f"{MT}.24.1.1.10",
    "mtxrIfLinkDowns": f"{MT}.24.1.1.13",
    # VRRP
    "mtxrVrrpName": f"{MT}.25.1.1.2",
    "mtxrVrrpVrId": f"{MT}.25.1.1.3",
    "mtxrVrrpPriority": f"{MT}.25.1.1.4",
    "mtxrVrrpState": f"{MT}.25.1.1.5",
    # Netwatch
    "mtxrNetwatchName": f"{MT}.26.1.1.2",
    "mtxrNetwatchHost": f"{MT}.26.1.1.3",
    "mtxrNetwatchStatus": f"{MT}.26.1.1.5",
    "mtxrNetwatchLossRate": f"{MT}.26.1.1.12",
    "mtxrNetwatchRttAvg": f"{MT}.26.1.1.13",
    # Simple Queues
    "mtxrQueueSimpleName": f"{MT}.2.1.1.2",
    "mtxrQueueSimpleBytesIn": f"{MT}.2.1.1.8",
    "mtxrQueueSimpleBytesOut": f"{MT}.2.1.1.9",
    "mtxrQueueSimpleDroppedIn": f"{MT}.2.1.1.14",
    "mtxrQueueSimpleDroppedOut": f"{MT}.2.1.1.15",
}

_seen_uuid_names: set[str] = set()


def uid(name: str) -> str:
    if name in _seen_uuid_names:
        raise SystemExit(f"duplicate UUID seed: {name}")
    _seen_uuid_names.add(name)
    raw = bytearray(uuid.uuid5(UUID_NAMESPACE, "zabbix-template-mikrotik-mib/" + name).bytes)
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
    ("{$MIKROTIK.INTERVAL.FAST}", "1s", "Fast SNMP bulk walk interval (interfaces 64-bit, CPU load, connection tracking, DHCP leases)."),
    ("{$MIKROTIK.INTERVAL.SLOW}", "30s", "Slow SNMP bulk walk interval (system, health sensors, PoE, SFP, Wi-Fi, IP pools, VRRP, Netwatch, queues, memory/storage)."),
    ("{$MIKROTIK.INTERVAL.IFSTATS}", "30s", "SNMP bulk walk interval for hardware interface error counters (mtxrInterfaceStatsTable)."),
    ("{$MIKROTIK.INTERVAL.ICMP}", "30s", "ICMP ping / loss / latency polling interval."),
    ("{$MIKROTIK.HISTORY.FAST}", "60d", "History retention for fast-changing metrics."),
    ("{$MIKROTIK.HISTORY.SLOW}", "60d", "History retention for slow-changing metrics."),
    ("{$MIKROTIK.TRENDS}", "1095d", "Trends retention period."),
    ("{$MIKROTIK.LLD.HEARTBEAT}", "1h", "Heartbeat for LLD unchanged-data discarding."),
    ("{$MIKROTIK.SNMP.TIMEOUT}", "5m", "SNMP unavailability trigger window."),
    ("{$MIKROTIK.ICMP.LOSS.WARN}", "20", "ICMP packet loss warning threshold (%)."),
    ("{$MIKROTIK.ICMP.RESP.WARN}", "0.15", "ICMP response time warning threshold (s)."),
    ("{$MIKROTIK.CPU.UTIL.WARN}", "90", "CPU core utilization warning threshold (%)."),
    ("{$MIKROTIK.MEM.UTIL.WARN}", "85", "Memory utilization warning threshold (%)."),
    ("{$MIKROTIK.MEM.UTIL.CRIT}", "95", "Memory utilization critical threshold (%)."),
    ("{$MIKROTIK.STORAGE.UTIL.WARN}", "85", "Flash/disk utilization warning threshold (%)."),
    ("{$MIKROTIK.STORAGE.UTIL.CRIT}", "95", "Flash/disk utilization critical threshold (%)."),
    ("{$MIKROTIK.TEMP.WARN}", "70", "Temperature sensor warning threshold (°C)."),
    ("{$MIKROTIK.TEMP.CRIT}", "85", "Temperature sensor critical threshold (°C)."),
    ("{$MIKROTIK.SFP.TEMP.WARN}", "65", "SFP/SFP+ module temperature warning threshold (°C)."),
    ("{$MIKROTIK.SFP.RX.LOW}", "-20", "SFP/SFP+ low optical RX power warning threshold (dBm)."),
    ("{$MIKROTIK.CT.WARN}", "50000", "Connection tracking active entries warning threshold."),
    ("{$MIKROTIK.IPPOOL.UTIL.WARN}", "85", "DHCP IP pool utilization warning threshold (%)."),
    ("{$MIKROTIK.IF.UTIL.WARN}", "90", "Interface bandwidth utilization warning threshold (%)."),
    ("{$MIKROTIK.IF.ERRORS.WARN}", "2", "Interface error rate warning threshold (errors/s)."),
    ("{$MIKROTIK.IFCONTROL}", "1", "Set to 0 (with interface context) to suppress link-down triggers on non-critical ports."),
    ("{$MIKROTIK.IF.NAME.MATCHES}", "^.*$", "Regex of interface names to discover."),
    ("{$MIKROTIK.IF.NAME.NOT_MATCHES}", "^(lo|dummy[0-9]*)$", "Regex of interface names to exclude from discovery."),
    ("{$MIKROTIK.STORAGE.MATCHES}", "^.*$", "Regex of storage descriptions to discover."),
    ("{$MIKROTIK.STORAGE.NOT_MATCHES}", "^$", "Regex of storage descriptions to exclude."),
]

FAST_MASTER = "mikrotik.fast.get"
SLOW_MASTER = "mikrotik.system.get"
SVC_MASTER = "mikrotik.services.get"
IFSTATS_MASTER = "mikrotik.ifstats.get"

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
    OIDS["hrProcessorLoad"],
    f"{MT}.22",       # mtxrCT
    OIDS["mtxrDHCPLeaseCount"],
]

SLOW_WALK_OIDS = [
    "1.3.6.1.2.1.1",        # SNMPv2-MIB system
    "1.3.6.1.2.1.25.2.3",   # hrStorageTable
    OIDS["ifName"],
    OIDS["ifDescr"],
    OIDS["ifAlias"],
    OIDS["ifType"],
    OIDS["ifAdminStatus"],
    OIDS["ifHighSpeed"],
    f"{MT}.3",              # mtxrHealth + mtxrGaugeTable
    f"{MT}.4",              # mtxrLicense
    f"{MT}.7",              # mtxrSystem
    f"{MT}.15.1",           # mtxrPOETable
    f"{MT}.17.1",           # mtxrPartitionTable
    f"{MT}.19.1",           # mtxrOpticalTable
]

SVC_WALK_OIDS = [
    f"{MT}.2",              # mtxrQueues
    f"{MT}.5",              # mtxrHotspot
    f"{MT}.11.1",           # mtxrNeighborTable
    f"{MT}.16.1",           # mtxrLTEModemTable
    f"{MT}.20.1",           # mtxrIkeSACount (scalar)
    f"{MT}.21",             # mtxrWifi (Wave2 / CAPsMAN / clients)
    f"{MT}.23.1",           # mtxrIpPoolTable
    f"{MT}.24.1",           # mtxrInterfaceTable
    f"{MT}.25.1",           # mtxrVrrpTable
    f"{MT}.26.1",           # mtxrNetwatchTable
]

# Only the columns used by items: the driver byte/packet counters duplicate IF-MIB 64-bit
# counters already polled by the fast walk.
IFSTATS_WALK_OIDS = [
    OIDS["mtxrIfStatsName"],
    OIDS["mtxrIfStatsRxTooShort"],
    OIDS["mtxrIfStatsRxTooLong"],
]

JS_GAUGE_DISCO = """
var rows = JSON.parse(value);
var out = [];
var units = {'1': '°C', '2': 'rpm', '3': 'V', '4': 'A', '5': 'W', '6': ''};
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (!r['{#GAUGE.NAME}']) continue;
    var u = String(r['{#GAUGE.UNIT.ID}'] || '6');
    r['{#GAUGE.UNIT}'] = units[u] !== undefined ? units[u] : '';
    r['{#GAUGE.TYPE}'] = u === '1' ? 'temperature' : (u === '2' ? 'fan' : (u === '3' ? 'voltage' : (u === '4' ? 'current' : (u === '5' ? 'power' : 'status'))));
    out.push(r);
}
return JSON.stringify(out);
""".strip()

JS_GAUGE_SCALE = """
var v = parseFloat(value);
if (isNaN(v)) throw 'NaN';
var u = '{#GAUGE.UNIT.ID}';
if (u === '3' || u === '4' || u === '5') return v * 0.1;
return v;
""".strip()

JS_IF_DISCO = """
var rows = JSON.parse(value);
var out = [];
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    var name = r['{#IFNAME}'] || r['{#IFDESCR}'] || ('if' + r['{#SNMPINDEX}']);
    r['{#IFNAME}'] = name;
    r['{#IFALIAS}'] = r['{#IFALIAS}'] || '';
    out.push(r);
}
return JSON.stringify(out);
""".strip()

JS_STORAGE_DISCO = """
var rows = JSON.parse(value);
var out = [];
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    var descr = r['{#STORAGE.DESCR}'] || '';
    if (!descr) continue;
    var t = r['{#STORAGE.TYPE}'] || '';
    r['{#STORAGE.KIND}'] = (t.indexOf('.25.2.1.2') !== -1 || descr.toLowerCase().indexOf('memory') !== -1) ? 'memory' : 'storage';
    r['{#STORAGE.UNIT}'] = r['{#STORAGE.UNIT}'] || '1024';
    out.push(r);
}
return JSON.stringify(out);
""".strip()

JS_OPTICAL_DISCO = """
var rows = JSON.parse(value);
var out = [];
for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (!r['{#SFP.NAME}']) continue;
    if (String(r['{#SFP.PRESENT}']) === '0') continue;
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
    history: str = "{$MIKROTIK.HISTORY.SLOW}",
    trends: str = "{$MIKROTIK.TRENDS}",
    extra_pre: list[dict] | None = None,
    discard_hb: str | None = None,
    item_tags: list[dict] | None = None,
    valuemap: str | None = None,
    inventory: str | None = None,
    triggers: list[dict] | None = None,
    desc: str = "",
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
    if desc:
        d["description"] = desc
    if triggers:
        d["triggers"] = triggers
    return d


def build_items() -> list[dict]:
    items: list[dict] = [
        # Master SNMP bulk walks
        {
            "uuid": uid("item:" + FAST_MASTER),
            "name": "MikroTik: Fast SNMP walk (interfaces, CPU, conntrack, DHCP)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(FAST_WALK_OIDS) + "]",
            "key": FAST_MASTER,
            "delay": "{$MIKROTIK.INTERVAL.FAST}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "description": "Master SNMP bulk walk for high-frequency counters (IF-MIB 64-bit, hrProcessorLoad, mtxrCT, mtxrDHCP).",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item:" + SLOW_MASTER),
            "name": "MikroTik: System & hardware SNMP walk (health, PoE, SFP, storage)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(SLOW_WALK_OIDS) + "]",
            "key": SLOW_MASTER,
            "delay": "{$MIKROTIK.INTERVAL.SLOW}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "description": "Master SNMP bulk walk covering SNMPv2-MIB, HOST-RESOURCES storage, IF-MIB metadata, and MIKROTIK-MIB hardware tables.",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item:" + SVC_MASTER),
            "name": "MikroTik: Services SNMP walk (Wi-Fi, IP pools, VRRP, Netwatch, Queues, IPsec, LTE)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(SVC_WALK_OIDS) + "]",
            "key": SVC_MASTER,
            "delay": "{$MIKROTIK.INTERVAL.SLOW}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "description": "Master SNMP bulk walk covering MIKROTIK-MIB service tables (Wi-Fi Wave2, IP pools, VRRP, Netwatch, Neighbors, Queues, IPsec, Hotspot, LTE).",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item:" + IFSTATS_MASTER),
            "name": "MikroTik: Hardware interface stats walk (mtxrInterfaceStatsTable)",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(IFSTATS_WALK_OIDS) + "]",
            "key": IFSTATS_MASTER,
            "delay": "{$MIKROTIK.INTERVAL.IFSTATS}",
            "history": "0",
            "value_type": "TEXT",
            "trends": "0",
            "description": "Master SNMP bulk walk for 64-bit hardware interface counters (mtxrInterfaceStatsTable).",
            "tags": tags(("component", "raw")),
        },
        # ICMP & Availability
        {
            "uuid": uid("item:icmpping"),
            "name": "ICMP ping",
            "type": "SIMPLE",
            "key": "icmpping",
            "delay": "{$MIKROTIK.INTERVAL.ICMP}",
            "history": "{$MIKROTIK.HISTORY.SLOW}",
            "trends": "{$MIKROTIK.TRENDS}",
            "valuemap": {"name": "Service state"},
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [
                {
                    "uuid": uid("trg:icmpping"),
                    "expression": f"max(/{T}/icmpping,#3)=0",
                    "name": "Unavailable by ICMP ping",
                    "priority": "HIGH",
                    "description": "Last three ICMP ping attempts timed out.",
                }
            ],
        },
        {
            "uuid": uid("item:icmppingloss"),
            "name": "ICMP loss",
            "type": "SIMPLE",
            "key": "icmppingloss",
            "delay": "{$MIKROTIK.INTERVAL.ICMP}",
            "history": "{$MIKROTIK.HISTORY.SLOW}",
            "trends": "{$MIKROTIK.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [
                {
                    "uuid": uid("trg:icmppingloss"),
                    "expression": f"min(/{T}/icmppingloss,5m)>{{$MIKROTIK.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100",
                    "name": "High ICMP ping loss",
                    "priority": "WARNING",
                    "dependencies": [{"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                }
            ],
        },
        {
            "uuid": uid("item:icmppingsec"),
            "name": "ICMP response time",
            "type": "SIMPLE",
            "key": "icmppingsec",
            "delay": "{$MIKROTIK.INTERVAL.ICMP}",
            "history": "{$MIKROTIK.HISTORY.SLOW}",
            "trends": "{$MIKROTIK.TRENDS}",
            "value_type": "FLOAT",
            "units": "s",
            "tags": tags(("component", "health"), ("component", "network")),
            "triggers": [
                {
                    "uuid": uid("trg:icmppingsec"),
                    "expression": f"avg(/{T}/icmppingsec,5m)>{{$MIKROTIK.ICMP.RESP.WARN}}",
                    "name": "High ICMP ping response time",
                    "priority": "WARNING",
                    "dependencies": [
                        {"name": "High ICMP ping loss", "expression": f"min(/{T}/icmppingloss,5m)>{{$MIKROTIK.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100"},
                        {"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"},
                    ],
                }
            ],
        },
        {
            "uuid": uid("item:snmp.available"),
            "name": "SNMP agent availability",
            "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]",
            "delay": "{$MIKROTIK.INTERVAL.SLOW}",
            "history": "{$MIKROTIK.HISTORY.SLOW}",
            "trends": "{$MIKROTIK.TRENDS}",
            "valuemap": {"name": "zabbix.host.available"},
            "tags": tags(("component", "health")),
            "triggers": [
                {
                    "uuid": uid("trg:snmp.available"),
                    "expression": f"max(/{T}/zabbix[host,snmp,available],{{$MIKROTIK.SNMP.TIMEOUT}})=0",
                    "name": "No SNMP data collection",
                    "priority": "WARNING",
                    "dependencies": [{"name": "Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                }
            ],
        },
        # SNMPv2-MIB system
        dep_item(
            "mikrotik.system.uptime", "System uptime", SLOW_MASTER, OIDS["sysUpTime"],
            units="uptime", extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.01"]}],
            item_tags=tags(("component", "system")),
            triggers=[{
                "uuid": uid("trg:uptime"),
                "expression": f"last(/{T}/mikrotik.system.uptime)<10m",
                "name": "{HOST.NAME} has been restarted (uptime < 10m)",
                "priority": "WARNING",
                "manual_close": "YES",
                "dependencies": [{"name": "No SNMP data collection", "expression": f"max(/{T}/zabbix[host,snmp,available],{{$MIKROTIK.SNMP.TIMEOUT}})=0"}],
            }],
        ),
        dep_item("mikrotik.system.name", "System name", SLOW_MASTER, OIDS["sysName"], vtype="CHAR", discard_hb="1h", inventory="NAME"),
        dep_item("mikrotik.system.descr", "System description", SLOW_MASTER, OIDS["sysDescr"], vtype="CHAR", discard_hb="1d"),
        dep_item("mikrotik.system.contact", "System contact", SLOW_MASTER, OIDS["sysContact"], vtype="CHAR", discard_hb="1d", inventory="CONTACT"),
        dep_item("mikrotik.system.location", "System location", SLOW_MASTER, OIDS["sysLocation"], vtype="CHAR", discard_hb="1d", inventory="LOCATION"),
        # MIKROTIK-MIB: System & License
        dep_item("mikrotik.hw.model", "Hardware display name", SLOW_MASTER, OIDS["mtxrDisplayName"], vtype="CHAR", discard_hb="1d", inventory="MODEL"),
        dep_item("mikrotik.hw.board", "Hardware board name", SLOW_MASTER, OIDS["mtxrBoardName"], vtype="CHAR", discard_hb="1d", inventory="HARDWARE"),
        dep_item("mikrotik.hw.serial", "Hardware serial number", SLOW_MASTER, OIDS["mtxrSerialNumber"], vtype="CHAR", discard_hb="1d", inventory="SERIALNO_A"),
        dep_item("mikrotik.sw.version", "RouterOS version", SLOW_MASTER, OIDS["mtxrLicVersion"], vtype="CHAR", discard_hb="1h", inventory="OS"),
        dep_item("mikrotik.sw.build_time", "RouterOS build time", SLOW_MASTER, OIDS["mtxrBuildTime"], vtype="CHAR", discard_hb="1d"),
        dep_item("mikrotik.license.id", "License software ID", SLOW_MASTER, OIDS["mtxrLicSoftwareId"], vtype="CHAR", discard_hb="1d"),
        dep_item("mikrotik.license.level", "License level", SLOW_MASTER, OIDS["mtxrLicLevel"], discard_hb="1d"),
        dep_item("mikrotik.fw.current", "RouterBOOT firmware version (current)", SLOW_MASTER, OIDS["mtxrFirmwareVersion"], vtype="CHAR", discard_hb="1h", inventory="SOFTWARE"),
        dep_item("mikrotik.fw.upgrade", "RouterBOOT firmware version (available)", SLOW_MASTER, OIDS["mtxrFirmwareUpgradeVersion"], vtype="CHAR", discard_hb="1h"),
        dep_item("mikrotik.cpu.freq", "CPU frequency", SLOW_MASTER, OIDS["mtxrHlProcessorFrequency"], units="Hz", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1000000"]}], item_tags=tags(("component", "cpu"))),
        # Fast scalars: Conntrack & DHCP
        dep_item(
            "mikrotik.ct.total", "Connection tracking: Total entries", FAST_MASTER, OIDS["mtxrCtTotalEntries"],
            history="{$MIKROTIK.HISTORY.FAST}", item_tags=tags(("component", "network"), ("component", "firewall")),
            triggers=[{
                "uuid": uid("trg:ct.total"),
                "expression": f"min(/{T}/mikrotik.ct.total,5m)>{{$MIKROTIK.CT.WARN}}",
                "name": "High connection tracking table entries (>{$MIKROTIK.CT.WARN})",
                "opdata": "Current: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
            }],
        ),
        dep_item("mikrotik.ct.ipv4", "Connection tracking: IPv4 entries", FAST_MASTER, OIDS["mtxrCtIP4Entries"], history="{$MIKROTIK.HISTORY.FAST}", item_tags=tags(("component", "network"), ("component", "firewall"))),
        dep_item("mikrotik.ct.ipv6", "Connection tracking: IPv6 entries", FAST_MASTER, OIDS["mtxrCtIP6Entries"], history="{$MIKROTIK.HISTORY.FAST}", item_tags=tags(("component", "network"), ("component", "firewall"))),
        dep_item("mikrotik.dhcp.leases", "DHCP: Active leases", FAST_MASTER, OIDS["mtxrDHCPLeaseCount"], history="{$MIKROTIK.HISTORY.FAST}", item_tags=tags(("component", "dhcp"))),
        # Slow scalars: IPsec, Hotspot, Wi-Fi CAPsMAN/CAP
        dep_item("mikrotik.ipsec.tunnels", "IPsec: Active IKE SAs", SVC_MASTER, OIDS["mtxrIkeSACount"], item_tags=tags(("component", "ipsec")), desc="mtxrIkeSACount: number of IKE security associations."),
        dep_item("mikrotik.hotspot.active", "Hotspot: Active users", SVC_MASTER, OIDS["mtxrHotspotActiveUserCount"], item_tags=tags(("component", "hotspot"))),
        dep_item("mikrotik.hotspot.total", "Hotspot: Hosts", SVC_MASTER, OIDS["mtxrHotspotHostCount"], item_tags=tags(("component", "hotspot")), desc="mtxrHotspotHostCount: number of hosts known to the hotspot (authorized or not)."),
        dep_item("mikrotik.wifi.capsman.enabled", "Wi-Fi: CAPsMAN enabled", SVC_MASTER, OIDS["mtxrWifiCapsmanEnabled"], valuemap="TruthValue", discard_hb="1h", item_tags=tags(("component", "wifi"))),
        dep_item("mikrotik.wifi.cap.enabled", "Wi-Fi: CAP mode enabled", SVC_MASTER, OIDS["mtxrCapEnabled"], valuemap="TruthValue", discard_hb="1h", item_tags=tags(("component", "wifi"))),
    ]
    return items


def build_template_triggers() -> list[dict]:
    return [
        {
            "uuid": uid("trg:fw.upgrade"),
            "expression": f"last(/{T}/mikrotik.fw.current)<>last(/{T}/mikrotik.fw.upgrade) and length(last(/{T}/mikrotik.fw.upgrade))>0",
            "name": "RouterBOOT firmware upgrade available ({ITEM.VALUE1} -> {ITEM.VALUE2})",
            "priority": "INFO",
            "description": "RouterBOOT firmware differs from the installed RouterOS version. Run '/system routerboard upgrade' and reboot during a maintenance window.",
        }
    ]


def lld_rule(
    key: str,
    name: str,
    master: str,
    walk_map: list[str],
    item_protos: list[dict],
    *,
    js: str | None = None,
    filters: list[dict] | None = None,
    trigger_protos: list[dict] | None = None,
    graph_protos: list[dict] | None = None,
    desc: str = "",
) -> dict:
    pre: list[dict] = [{"type": "SNMP_WALK_TO_JSON", "parameters": walk_map, "error_handler": "DISCARD_VALUE"}]
    if js:
        pre.append({"type": "JAVASCRIPT", "parameters": [js]})
    pre.append({"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$MIKROTIK.LLD.HEARTBEAT}"]})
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
    if desc:
        r["description"] = desc
    if filters:
        r["filter"] = {"evaltype": "AND", "conditions": filters}
    if trigger_protos:
        r["trigger_prototypes"] = trigger_protos
    if graph_protos:
        r["graph_prototypes"] = graph_protos
    return r


def build_discovery_rules() -> list[dict]:
    rules: list[dict] = []

    # 1. CPU cores
    rules.append(lld_rule(
        "mikrotik.cpu.discovery", "CPU core discovery", FAST_MASTER,
        ["{#CPU.LOAD}", OIDS["hrProcessorLoad"], "0"],
        [
            dep_item(
                "mikrotik.cpu.util[{#SNMPINDEX}]", "CPU core #{#SNMPINDEX}: Utilization", FAST_MASTER,
                OIDS["hrProcessorLoad"] + ".{#SNMPINDEX}", units="%", history="{$MIKROTIK.HISTORY.FAST}",
                item_tags=tags(("component", "cpu")),
                triggers=[{
                    "uuid": uid("tp:cpu.util"),
                    "expression": f"min(/{T}/mikrotik.cpu.util[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.CPU.UTIL.WARN}}",
                    "name": "CPU core #{#SNMPINDEX}: High utilization (>{$MIKROTIK.CPU.UTIL.WARN}% for 5m)",
                    "priority": "WARNING",
                }],
            )
        ],
    ))

    # 2. Memory & Flash Storage
    rules.append(lld_rule(
        "mikrotik.storage.discovery", "Memory and storage discovery", SLOW_MASTER,
        [
            "{#STORAGE.DESCR}", OIDS["hrStorageDescr"], "0",
            "{#STORAGE.TYPE}", OIDS["hrStorageType"], "0",
            "{#STORAGE.UNIT}", OIDS["hrStorageAllocationUnits"], "0",
        ],
        [
            dep_item(
                "mikrotik.storage.total[{#SNMPINDEX}]", "{#STORAGE.DESCR}: Total size", SLOW_MASTER,
                OIDS["hrStorageSize"] + ".{#SNMPINDEX}", units="B",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["{#STORAGE.UNIT}"]}],
                item_tags=tags(("component", "{#STORAGE.KIND}")),
            ),
            dep_item(
                "mikrotik.storage.used[{#SNMPINDEX}]", "{#STORAGE.DESCR}: Used size", SLOW_MASTER,
                OIDS["hrStorageUsed"] + ".{#SNMPINDEX}", units="B",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["{#STORAGE.UNIT}"]}],
                item_tags=tags(("component", "{#STORAGE.KIND}")),
            ),
            {
                "uuid": uid("ip:storage.util"),
                "name": "{#STORAGE.DESCR}: Utilization",
                "type": "CALCULATED",
                "key": "mikrotik.storage.util[{#SNMPINDEX}]",
                "delay": "{$MIKROTIK.INTERVAL.SLOW}",
                "history": "{$MIKROTIK.HISTORY.SLOW}",
                "trends": "{$MIKROTIK.TRENDS}",
                "value_type": "FLOAT",
                "units": "%",
                "params": "last(//mikrotik.storage.used[{#SNMPINDEX}])/last(//mikrotik.storage.total[{#SNMPINDEX}])*100",
                "tags": tags(("component", "{#STORAGE.KIND}")),
                "trigger_prototypes": [
                    {
                        "uuid": uid("tp:storage.warn"),
                        "expression": f"min(/{T}/mikrotik.storage.util[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.STORAGE.UTIL.WARN}}",
                        "name": "{#STORAGE.DESCR}: High utilization (>{$MIKROTIK.STORAGE.UTIL.WARN}%)",
                        "opdata": "Current: {ITEM.LASTVALUE1}",
                        "priority": "WARNING",
                        "dependencies": [{
                            "name": "{#STORAGE.DESCR}: Critical utilization (>{$MIKROTIK.STORAGE.UTIL.CRIT}%)",
                            "expression": f"min(/{T}/mikrotik.storage.util[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.STORAGE.UTIL.CRIT}}",
                        }],
                    },
                    {
                        "uuid": uid("tp:storage.crit"),
                        "expression": f"min(/{T}/mikrotik.storage.util[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.STORAGE.UTIL.CRIT}}",
                        "name": "{#STORAGE.DESCR}: Critical utilization (>{$MIKROTIK.STORAGE.UTIL.CRIT}%)",
                        "opdata": "Current: {ITEM.LASTVALUE1}",
                        "priority": "HIGH",
                    },
                ],
            },
        ],
        js=JS_STORAGE_DISCO,
        filters=[
            {"macro": "{#STORAGE.DESCR}", "value": "{$MIKROTIK.STORAGE.MATCHES}", "formulaid": "A"},
            {"macro": "{#STORAGE.DESCR}", "value": "{$MIKROTIK.STORAGE.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
        ],
    ))

    # 3. Network Interfaces (IF-MIB 64-bit ifXTable)
    rules.append(lld_rule(
        "mikrotik.net.if.discovery", "Network interfaces discovery (IF-MIB 64-bit)", SLOW_MASTER,
        [
            "{#IFNAME}", OIDS["ifName"], "0",
            "{#IFDESCR}", OIDS["ifDescr"], "0",
            "{#IFALIAS}", OIDS["ifAlias"], "0",
            "{#IFADMIN}", OIDS["ifAdminStatus"], "0",
        ],
        [
            dep_item(
                "mikrotik.net.if.in[{#SNMPINDEX}]", "Interface {#IFNAME}: Bits received", FAST_MASTER,
                OIDS["ifHCInOctets"] + ".{#SNMPINDEX}", units="bps", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.out[{#SNMPINDEX}]", "Interface {#IFNAME}: Bits sent", FAST_MASTER,
                OIDS["ifHCOutOctets"] + ".{#SNMPINDEX}", units="bps", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.in.pkts[{#SNMPINDEX}]", "Interface {#IFNAME}: Packets received", FAST_MASTER,
                OIDS["ifHCInUcastPkts"] + ".{#SNMPINDEX}", units="pps", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.out.pkts[{#SNMPINDEX}]", "Interface {#IFNAME}: Packets sent", FAST_MASTER,
                OIDS["ifHCOutUcastPkts"] + ".{#SNMPINDEX}", units="pps", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.in.err[{#SNMPINDEX}]", "Interface {#IFNAME}: Inbound errors", FAST_MASTER,
                OIDS["ifInErrors"] + ".{#SNMPINDEX}", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.out.err[{#SNMPINDEX}]", "Interface {#IFNAME}: Outbound errors", FAST_MASTER,
                OIDS["ifOutErrors"] + ".{#SNMPINDEX}", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.in.discards[{#SNMPINDEX}]", "Interface {#IFNAME}: Inbound discards", FAST_MASTER,
                OIDS["ifInDiscards"] + ".{#SNMPINDEX}", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.out.discards[{#SNMPINDEX}]", "Interface {#IFNAME}: Outbound discards", FAST_MASTER,
                OIDS["ifOutDiscards"] + ".{#SNMPINDEX}", history="{$MIKROTIK.HISTORY.FAST}",
                extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}],
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
            dep_item(
                "mikrotik.net.if.status[{#SNMPINDEX}]", "Interface {#IFNAME}: Operational status", FAST_MASTER,
                OIDS["ifOperStatus"] + ".{#SNMPINDEX}", history="{$MIKROTIK.HISTORY.FAST}",
                valuemap="IF-MIB::ifOperStatus",
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
                triggers=[{
                    "uuid": uid("tp:if.down"),
                    "expression": (
                        f'{{$MIKROTIK.IFCONTROL:"{{#IFNAME}}"}} = 1 and '
                        f'(last(/{T}/mikrotik.net.if.status[{{#SNMPINDEX}}])=2 and '
                        f'(last(/{T}/mikrotik.net.if.status[{{#SNMPINDEX}}],#1)<>last(/{T}/mikrotik.net.if.status[{{#SNMPINDEX}}],#2))=1)'
                    ),
                    "recovery_mode": "RECOVERY_EXPRESSION",
                    "recovery_expression": f'last(/{T}/mikrotik.net.if.status[{{#SNMPINDEX}}])<>2 or {{$MIKROTIK.IFCONTROL:"{{#IFNAME}}"}} = 0',
                    "name": "Interface {#IFNAME}: Link down",
                    "priority": "AVERAGE",
                    "manual_close": "YES",
                }],
            ),
            dep_item(
                "mikrotik.net.if.speed[{#SNMPINDEX}]", "Interface {#IFNAME}: Speed", SLOW_MASTER,
                OIDS["ifHighSpeed"] + ".{#SNMPINDEX}", units="bps",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["1000000"]}],
                discard_hb="1h",
                item_tags=tags(("component", "network"), ("interface", "{#IFNAME}")),
            ),
        ],
        js=JS_IF_DISCO,
        filters=[
            {"macro": "{#IFNAME}", "value": "{$MIKROTIK.IF.NAME.MATCHES}", "formulaid": "A"},
            {"macro": "{#IFNAME}", "value": "{$MIKROTIK.IF.NAME.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
        ],
        graph_protos=[
            {
                "uuid": uid("gp:if.traffic"),
                "name": "Interface {#IFNAME}: Network traffic",
                "graph_items": [
                    {"drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "mikrotik.net.if.in[{#SNMPINDEX}]"}},
                    {"sortorder": "1", "drawtype": "BOLD_LINE", "color": "2774A4", "item": {"host": T, "key": "mikrotik.net.if.out[{#SNMPINDEX}]"}},
                ],
            }
        ],
    ))

    # 4. Health Sensors (mtxrGaugeTable - all modern RouterOS 7 sensors)
    rules.append(lld_rule(
        "mikrotik.health.gauge.discovery", "Health sensors discovery (mtxrGaugeTable)", SLOW_MASTER,
        [
            "{#GAUGE.NAME}", OIDS["mtxrGaugeName"], "0",
            "{#GAUGE.UNIT.ID}", OIDS["mtxrGaugeUnit"], "0",
        ],
        [
            dep_item(
                "mikrotik.health.gauge[{#SNMPINDEX}]", "Sensor {#GAUGE.NAME} ({#GAUGE.TYPE})", SLOW_MASTER,
                OIDS["mtxrGaugeValue"] + ".{#SNMPINDEX}", vtype="FLOAT", units="{#GAUGE.UNIT}",
                extra_pre=[{"type": "JAVASCRIPT", "parameters": [JS_GAUGE_SCALE]}],
                item_tags=tags(("component", "health"), ("sensor", "{#GAUGE.NAME}"), ("sensor_type", "{#GAUGE.TYPE}")),
            ),
        ],
        js=JS_GAUGE_DISCO,
        desc="Discovers all dynamic hardware gauges from mtxrGaugeTable (temperatures, fans, voltages, currents, power, PSU status).",
    ))
    # Add dedicated Temperature Sensor LLD filtered on unit=1 so triggers work cleanly without string-literal expression hacks
    rules.append(lld_rule(
        "mikrotik.health.temp.discovery", "Temperature sensors discovery (mtxrGaugeTable)", SLOW_MASTER,
        [
            "{#GAUGE.NAME}", OIDS["mtxrGaugeName"], "0",
            "{#GAUGE.UNIT.ID}", OIDS["mtxrGaugeUnit"], "0",
        ],
        [
            dep_item(
                "mikrotik.health.temp[{#SNMPINDEX}]", "Temperature: {#GAUGE.NAME}", SLOW_MASTER,
                OIDS["mtxrGaugeValue"] + ".{#SNMPINDEX}", vtype="FLOAT", units="°C",
                item_tags=tags(("component", "temperature"), ("sensor", "{#GAUGE.NAME}")),
                triggers=[
                    {
                        "uuid": uid("tp:temp.warn"),
                        "expression": f"min(/{T}/mikrotik.health.temp[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.TEMP.WARN}}",
                        "name": "{#GAUGE.NAME}: High temperature (>{$MIKROTIK.TEMP.WARN}°C)",
                        "opdata": "Current: {ITEM.LASTVALUE1}",
                        "priority": "WARNING",
                        "dependencies": [{
                            "name": "{#GAUGE.NAME}: Critical temperature (>{$MIKROTIK.TEMP.CRIT}°C)",
                            "expression": f"min(/{T}/mikrotik.health.temp[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.TEMP.CRIT}}",
                        }],
                    },
                    {
                        "uuid": uid("tp:temp.crit"),
                        "expression": f"min(/{T}/mikrotik.health.temp[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.TEMP.CRIT}}",
                        "name": "{#GAUGE.NAME}: Critical temperature (>{$MIKROTIK.TEMP.CRIT}°C)",
                        "opdata": "Current: {ITEM.LASTVALUE1}",
                        "priority": "HIGH",
                    },
                ],
            )
        ],
        filters=[{"macro": "{#GAUGE.UNIT.ID}", "value": "^1$", "formulaid": "A"}],
    ))
    # Replace generic gauge discovery filter to exclude temperature (unit=1) so no duplicate key/metric!
    rules[-2]["filter"] = {"evaltype": "AND", "conditions": [{"macro": "{#GAUGE.UNIT.ID}", "value": "^1$", "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]}

    # 5. PoE-Out Ports (mtxrPOETable)
    rules.append(lld_rule(
        "mikrotik.poe.discovery", "PoE-Out ports discovery (mtxrPOETable)", SLOW_MASTER,
        ["{#POE.NAME}", OIDS["mtxrPOEName"], "0"],
        [
            dep_item(
                "mikrotik.poe.status[{#SNMPINDEX}]", "PoE [{#POE.NAME}]: Status", SLOW_MASTER,
                OIDS["mtxrPOEStatus"] + ".{#SNMPINDEX}", valuemap="MIKROTIK-MIB::mtxrPOEStatus",
                item_tags=tags(("component", "poe"), ("interface", "{#POE.NAME}")),
                triggers=[{
                    "uuid": uid("tp:poe.fault"),
                    "expression": f"last(/{T}/mikrotik.poe.status[{{#SNMPINDEX}}])=4 or last(/{T}/mikrotik.poe.status[{{#SNMPINDEX}}])=5",
                    "name": "PoE [{#POE.NAME}]: Overload or short circuit",
                    "opdata": "State: {ITEM.LASTVALUE1}",
                    "priority": "HIGH",
                }],
            ),
            dep_item(
                "mikrotik.poe.voltage[{#SNMPINDEX}]", "PoE [{#POE.NAME}]: Voltage", SLOW_MASTER,
                OIDS["mtxrPOEVoltage"] + ".{#SNMPINDEX}", vtype="FLOAT", units="V",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.1"]}],
                item_tags=tags(("component", "poe"), ("interface", "{#POE.NAME}")),
            ),
            dep_item(
                "mikrotik.poe.current[{#SNMPINDEX}]", "PoE [{#POE.NAME}]: Current", SLOW_MASTER,
                OIDS["mtxrPOECurrent"] + ".{#SNMPINDEX}", vtype="FLOAT", units="A",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.001"]}],
                item_tags=tags(("component", "poe"), ("interface", "{#POE.NAME}")),
            ),
            dep_item(
                "mikrotik.poe.power[{#SNMPINDEX}]", "PoE [{#POE.NAME}]: Power", SLOW_MASTER,
                OIDS["mtxrPOEPower"] + ".{#SNMPINDEX}", vtype="FLOAT", units="W",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.1"]}],
                item_tags=tags(("component", "poe"), ("interface", "{#POE.NAME}")),
            ),
        ],
    ))

    # 6. Optical Transceivers SFP/SFP+ (mtxrOpticalTable)
    rules.append(lld_rule(
        "mikrotik.optical.discovery", "Optical SFP/SFP+ transceivers discovery (mtxrOpticalTable)", SLOW_MASTER,
        [
            "{#SFP.NAME}", OIDS["mtxrOpticalName"], "0",
            "{#SFP.PRESENT}", OIDS["mtxrOpticalModulePresent"], "0",
        ],
        [
            dep_item(
                "mikrotik.sfp.rxloss[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: RX Loss of Signal", SLOW_MASTER,
                OIDS["mtxrOpticalRxLoss"] + ".{#SNMPINDEX}", valuemap="BoolValue",
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
                triggers=[{
                    "uuid": uid("tp:sfp.rxloss"),
                    "expression": f"last(/{T}/mikrotik.sfp.rxloss[{{#SNMPINDEX}}])=1",
                    "name": "SFP [{#SFP.NAME}]: RX Loss of Signal (LOS)",
                    "priority": "HIGH",
                }],
            ),
            dep_item(
                "mikrotik.sfp.txfault[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: TX Fault", SLOW_MASTER,
                OIDS["mtxrOpticalTxFault"] + ".{#SNMPINDEX}", valuemap="BoolValue",
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
                triggers=[{
                    "uuid": uid("tp:sfp.txfault"),
                    "expression": f"last(/{T}/mikrotik.sfp.txfault[{{#SNMPINDEX}}])=1",
                    "name": "SFP [{#SFP.NAME}]: TX Fault",
                    "priority": "HIGH",
                }],
            ),
            dep_item(
                "mikrotik.sfp.rxpower[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: RX Power", SLOW_MASTER,
                OIDS["mtxrOpticalRxPower"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dBm",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.001"]}],
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
                triggers=[{
                    "uuid": uid("tp:sfp.rxlow"),
                    "expression": f"min(/{T}/mikrotik.sfp.rxpower[{{#SNMPINDEX}}],5m)<{{$MIKROTIK.SFP.RX.LOW}}",
                    "name": "SFP [{#SFP.NAME}]: Low RX optical power (<{$MIKROTIK.SFP.RX.LOW} dBm)",
                    "opdata": "Current: {ITEM.LASTVALUE1}",
                    "priority": "WARNING",
                }],
            ),
            dep_item(
                "mikrotik.sfp.txpower[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: TX Power", SLOW_MASTER,
                OIDS["mtxrOpticalTxPower"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dBm",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.001"]}],
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
            ),
            dep_item(
                "mikrotik.sfp.temp[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: Temperature", SLOW_MASTER,
                OIDS["mtxrOpticalTemperature"] + ".{#SNMPINDEX}", vtype="FLOAT", units="°C",
                item_tags=tags(("component", "optical"), ("component", "temperature"), ("interface", "{#SFP.NAME}")),
                triggers=[{
                    "uuid": uid("tp:sfp.temp"),
                    "expression": f"min(/{T}/mikrotik.sfp.temp[{{#SNMPINDEX}}],5m)>{{$MIKROTIK.SFP.TEMP.WARN}}",
                    "name": "SFP [{#SFP.NAME}]: High temperature (>{$MIKROTIK.SFP.TEMP.WARN}°C)",
                    "priority": "WARNING",
                }],
            ),
            dep_item(
                "mikrotik.sfp.voltage[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: Supply voltage", SLOW_MASTER,
                OIDS["mtxrOpticalSupplyVoltage"] + ".{#SNMPINDEX}", vtype="FLOAT", units="V",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.001"]}],
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
            ),
            dep_item(
                "mikrotik.sfp.vendor[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: Vendor", SLOW_MASTER,
                OIDS["mtxrOpticalVendorName"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d",
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
            ),
            dep_item(
                "mikrotik.sfp.serial[{#SNMPINDEX}]", "SFP [{#SFP.NAME}]: Serial number", SLOW_MASTER,
                OIDS["mtxrOpticalVendorSerial"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1d",
                item_tags=tags(("component", "optical"), ("interface", "{#SFP.NAME}")),
            ),
        ],
        js=JS_OPTICAL_DISCO,
    ))

    # 7. Wi-Fi Wave2 Interfaces (mtxrWifiInterfacesTable)
    rules.append(lld_rule(
        "mikrotik.wifi.if.discovery", "Wi-Fi Wave2 interfaces discovery (mtxrWifiInterfacesTable)", SVC_MASTER,
        ["{#WIFI.NAME}", OIDS["mtxrWifiIfName"], "0"],
        [
            dep_item("mikrotik.wifi.if.ssid[{#SNMPINDEX}]", "Wi-Fi [{#WIFI.NAME}]: SSID", SVC_MASTER, OIDS["mtxrWifiIfSsid"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "wifi"), ("interface", "{#WIFI.NAME}"))),
            dep_item("mikrotik.wifi.if.channel[{#SNMPINDEX}]", "Wi-Fi [{#WIFI.NAME}]: Current channel", SVC_MASTER, OIDS["mtxrWifiIfChannel"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "wifi"), ("interface", "{#WIFI.NAME}"))),
        ],
    ))

    # 8. Wi-Fi Wave2 Registered Clients (mtxrWifiRegistrationTable)
    rules.append(lld_rule(
        "mikrotik.wifi.client.discovery", "Wi-Fi Wave2 clients discovery (mtxrWifiRegistrationTable)", SVC_MASTER,
        [
            "{#CLIENT.SSID}", OIDS["mtxrWifiRegSsid"], "0",
            "{#CLIENT.BAND}", OIDS["mtxrWifiRegBand"], "0",
        ],
        [
            dep_item("mikrotik.wifi.client.signal[{#SNMPINDEX}]", "Wi-Fi client [{#SNMPINDEX}] ({#CLIENT.SSID}): Signal", SVC_MASTER, OIDS["mtxrWifiRegSignal"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dBm", item_tags=tags(("component", "wifi"))),
            dep_item("mikrotik.wifi.client.txrate[{#SNMPINDEX}]", "Wi-Fi client [{#SNMPINDEX}] ({#CLIENT.SSID}): TX rate", SVC_MASTER, OIDS["mtxrWifiRegTxRate"] + ".{#SNMPINDEX}", units="bps", item_tags=tags(("component", "wifi"))),
            dep_item("mikrotik.wifi.client.rxrate[{#SNMPINDEX}]", "Wi-Fi client [{#SNMPINDEX}] ({#CLIENT.SSID}): RX rate", SVC_MASTER, OIDS["mtxrWifiRegRxRate"] + ".{#SNMPINDEX}", units="bps", item_tags=tags(("component", "wifi"))),
        ],
    ))

    # 9. IP Pools (mtxrIpPoolTable)
    rules.append(lld_rule(
        "mikrotik.ippool.discovery", "DHCP IP pools discovery (mtxrIpPoolTable)", SVC_MASTER,
        ["{#POOL.NAME}", OIDS["mtxrIpPoolName"], "0"],
        [
            dep_item("mikrotik.ippool.total[{#SNMPINDEX}]", "IP pool [{#POOL.NAME}]: Total addresses", SVC_MASTER, OIDS["mtxrIpPoolTotal"] + ".{#SNMPINDEX}", item_tags=tags(("component", "dhcp"))),
            dep_item("mikrotik.ippool.used[{#SNMPINDEX}]", "IP pool [{#POOL.NAME}]: Used addresses", SVC_MASTER, OIDS["mtxrIpPoolUsed"] + ".{#SNMPINDEX}", item_tags=tags(("component", "dhcp"))),
            dep_item("mikrotik.ippool.avail[{#SNMPINDEX}]", "IP pool [{#POOL.NAME}]: Available addresses", SVC_MASTER, OIDS["mtxrIpPoolAvailable"] + ".{#SNMPINDEX}", item_tags=tags(("component", "dhcp"))),
            {
                "uuid": uid("ip:ippool.util"),
                "name": "IP pool [{#POOL.NAME}]: Utilization",
                "type": "CALCULATED",
                "key": "mikrotik.ippool.util[{#SNMPINDEX}]",
                "delay": "{$MIKROTIK.INTERVAL.SLOW}",
                "history": "{$MIKROTIK.HISTORY.SLOW}",
                "trends": "{$MIKROTIK.TRENDS}",
                "value_type": "FLOAT",
                "units": "%",
                "params": "last(//mikrotik.ippool.used[{#SNMPINDEX}])/last(//mikrotik.ippool.total[{#SNMPINDEX}])*100",
                "tags": tags(("component", "dhcp")),
                "trigger_prototypes": [{
                    "uuid": uid("tp:ippool.util"),
                    "expression": f"last(/{T}/mikrotik.ippool.util[{{#SNMPINDEX}}])>{{$MIKROTIK.IPPOOL.UTIL.WARN}}",
                    "name": "IP pool [{#POOL.NAME}]: High utilization (>{$MIKROTIK.IPPOOL.UTIL.WARN}%)",
                    "opdata": "Used: {ITEM.LASTVALUE1}",
                    "priority": "WARNING",
                }],
            },
        ],
    ))

    # 10. Partitions (mtxrPartitionTable)
    rules.append(lld_rule(
        "mikrotik.partition.discovery", "Flash partitions discovery (mtxrPartitionTable)", SLOW_MASTER,
        ["{#PART.NAME}", OIDS["mtxrPartitionName"], "0"],
        [
            dep_item("mikrotik.partition.size[{#SNMPINDEX}]", "Partition [{#PART.NAME}]: Size", SLOW_MASTER, OIDS["mtxrPartitionSize"] + ".{#SNMPINDEX}", units="B", extra_pre=[{"type": "MULTIPLIER", "parameters": ["1048576"]}], discard_hb="1d", item_tags=tags(("component", "storage"))),
            dep_item("mikrotik.partition.version[{#SNMPINDEX}]", "Partition [{#PART.NAME}]: Version", SLOW_MASTER, OIDS["mtxrPartitionVersion"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "storage"))),
            dep_item("mikrotik.partition.running[{#SNMPINDEX}]", "Partition [{#PART.NAME}]: Running", SLOW_MASTER, OIDS["mtxrPartitionRunning"] + ".{#SNMPINDEX}", valuemap="BoolValue", discard_hb="1h", item_tags=tags(("component", "storage"))),
        ],
    ))

    # 11. VRRP (mtxrVrrpTable)
    rules.append(lld_rule(
        "mikrotik.vrrp.discovery", "VRRP instances discovery (mtxrVrrpTable)", SVC_MASTER,
        ["{#VRRP.NAME}", OIDS["mtxrVrrpName"], "0"],
        [
            dep_item(
                "mikrotik.vrrp.state[{#SNMPINDEX}]", "VRRP [{#VRRP.NAME}]: State", SVC_MASTER,
                OIDS["mtxrVrrpState"] + ".{#SNMPINDEX}", valuemap="MIKROTIK-MIB::mtxrVrrpState",
                item_tags=tags(("component", "vrrp")),
                triggers=[
                    {
                        "uuid": uid("tp:vrrp.fail"),
                        "expression": f"last(/{T}/mikrotik.vrrp.state[{{#SNMPINDEX}}])=3",
                        "name": "VRRP [{#VRRP.NAME}]: Failed state",
                        "priority": "HIGH",
                    },
                    {
                        "uuid": uid("tp:vrrp.change"),
                        "expression": f"change(/{T}/mikrotik.vrrp.state[{{#SNMPINDEX}}])<>0",
                        "name": "VRRP [{#VRRP.NAME}]: State changed ({ITEM.LASTVALUE1})",
                        "priority": "WARNING",
                        "manual_close": "YES",
                    },
                ],
            ),
            dep_item("mikrotik.vrrp.priority[{#SNMPINDEX}]", "VRRP [{#VRRP.NAME}]: Priority", SVC_MASTER, OIDS["mtxrVrrpPriority"] + ".{#SNMPINDEX}", discard_hb="1h", item_tags=tags(("component", "vrrp"))),
        ],
    ))

    # 12. Netwatch (mtxrNetwatchTable)
    rules.append(lld_rule(
        "mikrotik.netwatch.discovery", "Netwatch probes discovery (mtxrNetwatchTable)", SVC_MASTER,
        [
            "{#NW.NAME}", OIDS["mtxrNetwatchName"], "0",
            "{#NW.HOST}", OIDS["mtxrNetwatchHost"], "0",
        ],
        [
            dep_item(
                "mikrotik.netwatch.status[{#SNMPINDEX}]", "Netwatch [{#NW.NAME} / {#NW.HOST}]: Status", SVC_MASTER,
                OIDS["mtxrNetwatchStatus"] + ".{#SNMPINDEX}", valuemap="MIKROTIK-MIB::mtxrNetwatchStatus",
                item_tags=tags(("component", "netwatch")),
                triggers=[{
                    "uuid": uid("tp:netwatch.down"),
                    "expression": f"last(/{T}/mikrotik.netwatch.status[{{#SNMPINDEX}}])=1",
                    "name": "Netwatch [{#NW.NAME} / {#NW.HOST}]: Probe DOWN",
                    "priority": "AVERAGE",
                }],
            ),
            dep_item(
                "mikrotik.netwatch.rtt[{#SNMPINDEX}]", "Netwatch [{#NW.NAME} / {#NW.HOST}]: RTT avg", SVC_MASTER,
                OIDS["mtxrNetwatchRttAvg"] + ".{#SNMPINDEX}", vtype="FLOAT", units="s",
                extra_pre=[{"type": "MULTIPLIER", "parameters": ["0.000001"]}],
                item_tags=tags(("component", "netwatch")),
            ),
        ],
    ))

    # 13. Neighbors MNDP/LLDP/CDP (mtxrNeighborTable)
    rules.append(lld_rule(
        "mikrotik.neighbor.discovery", "MNDP/LLDP/CDP neighbors discovery (mtxrNeighborTable)", SVC_MASTER,
        [
            "{#NEIGH.ID}", OIDS["mtxrNeighborIdentity"], "0",
            "{#NEIGH.IP}", OIDS["mtxrNeighborIpAddress"], "0",
        ],
        [
            dep_item("mikrotik.neighbor.platform[{#SNMPINDEX}]", "Neighbor [{#NEIGH.ID} / {#NEIGH.IP}]: Platform", SVC_MASTER, OIDS["mtxrNeighborPlatform"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "neighbor"))),
            dep_item("mikrotik.neighbor.version[{#SNMPINDEX}]", "Neighbor [{#NEIGH.ID} / {#NEIGH.IP}]: Version", SVC_MASTER, OIDS["mtxrNeighborVersion"] + ".{#SNMPINDEX}", vtype="CHAR", discard_hb="1h", item_tags=tags(("component", "neighbor"))),
        ],
    ))

    # 14. Simple Queues (mtxrQueueSimpleTable)
    rules.append(lld_rule(
        "mikrotik.queue.simple.discovery", "Simple queues discovery (mtxrQueueSimpleTable)", SVC_MASTER,
        ["{#QUEUE.NAME}", OIDS["mtxrQueueSimpleName"], "0"],
        [
            dep_item("mikrotik.queue.in[{#SNMPINDEX}]", "Queue [{#QUEUE.NAME}]: Bits in", SVC_MASTER, OIDS["mtxrQueueSimpleBytesIn"] + ".{#SNMPINDEX}", units="bps", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}], item_tags=tags(("component", "qos"))),
            dep_item("mikrotik.queue.out[{#SNMPINDEX}]", "Queue [{#QUEUE.NAME}]: Bits out", SVC_MASTER, OIDS["mtxrQueueSimpleBytesOut"] + ".{#SNMPINDEX}", units="bps", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}, {"type": "MULTIPLIER", "parameters": ["8"]}], item_tags=tags(("component", "qos"))),
            dep_item("mikrotik.queue.drop.in[{#SNMPINDEX}]", "Queue [{#QUEUE.NAME}]: Dropped in", SVC_MASTER, OIDS["mtxrQueueSimpleDroppedIn"] + ".{#SNMPINDEX}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "qos"))),
            dep_item("mikrotik.queue.drop.out[{#SNMPINDEX}]", "Queue [{#QUEUE.NAME}]: Dropped out", SVC_MASTER, OIDS["mtxrQueueSimpleDroppedOut"] + ".{#SNMPINDEX}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "qos"))),
        ],
    ))

    # 15. LTE Modems (mtxrLTEModemTable)
    rules.append(lld_rule(
        "mikrotik.lte.discovery", "LTE modems discovery (mtxrLTEModemTable)", SVC_MASTER,
        ["{#LTE.RSSI}", OIDS["mtxrLTEModemSignalRSSI"], "0"],
        [
            dep_item("mikrotik.lte.rssi[{#SNMPINDEX}]", "LTE [ifIndex {#SNMPINDEX}]: RSSI", SVC_MASTER, OIDS["mtxrLTEModemSignalRSSI"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dBm", item_tags=tags(("component", "lte"))),
            dep_item("mikrotik.lte.rsrp[{#SNMPINDEX}]", "LTE [ifIndex {#SNMPINDEX}]: RSRP", SVC_MASTER, OIDS["mtxrLTEModemSignalRSRP"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dBm", item_tags=tags(("component", "lte"))),
            dep_item("mikrotik.lte.rsrq[{#SNMPINDEX}]", "LTE [ifIndex {#SNMPINDEX}]: RSRQ", SVC_MASTER, OIDS["mtxrLTEModemSignalRSRQ"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dB", item_tags=tags(("component", "lte"))),
            dep_item("mikrotik.lte.sinr[{#SNMPINDEX}]", "LTE [ifIndex {#SNMPINDEX}]: SINR", SVC_MASTER, OIDS["mtxrLTEModemSignalSINR"] + ".{#SNMPINDEX}", vtype="FLOAT", units="dB", item_tags=tags(("component", "lte"))),
        ],
    ))

    # 16. Hardware interface stats (mtxrInterfaceStatsTable)
    rules.append(lld_rule(
        "mikrotik.ifstats.discovery", "Hardware interface stats discovery (mtxrInterfaceStatsTable)", IFSTATS_MASTER,
        ["{#IFNAME}", OIDS["mtxrIfStatsName"], "0"],
        [
            dep_item("mikrotik.ifstats.rx.tooshort[{#SNMPINDEX}]", "HW [{#IFNAME}]: RX frames too short", IFSTATS_MASTER, OIDS["mtxrIfStatsRxTooShort"] + ".{#SNMPINDEX}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
            dep_item("mikrotik.ifstats.rx.toolong[{#SNMPINDEX}]", "HW [{#IFNAME}]: RX frames too long", IFSTATS_MASTER, OIDS["mtxrIfStatsRxTooLong"] + ".{#SNMPINDEX}", extra_pre=[{"type": "CHANGE_PER_SECOND", "parameters": [""]}], item_tags=tags(("component", "network"), ("interface", "{#IFNAME}"))),
        ],
        filters=[
            {"macro": "{#IFNAME}", "value": "{$MIKROTIK.IF.NAME.MATCHES}", "formulaid": "A"},
            {"macro": "{#IFNAME}", "value": "{$MIKROTIK.IF.NAME.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
        ],
    ))

    return rules


def build_valuemaps() -> list[dict]:
    return [
        {"uuid": uid("vm:service"), "name": "Service state", "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Up"}]},
        {"uuid": uid("vm:avail"), "name": "zabbix.host.available", "mappings": [{"value": "0", "newvalue": "not available"}, {"value": "1", "newvalue": "available"}, {"value": "2", "newvalue": "unknown"}]},
        {"uuid": uid("vm:bool"), "name": "BoolValue", "mappings": [{"value": "0", "newvalue": "false"}, {"value": "1", "newvalue": "true"}]},
        {"uuid": uid("vm:truth"), "name": "TruthValue", "mappings": [{"value": "1", "newvalue": "true"}, {"value": "2", "newvalue": "false"}]},
        {"uuid": uid("vm:ifoper"), "name": "IF-MIB::ifOperStatus", "mappings": [
            {"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"},
            {"value": "4", "newvalue": "unknown"}, {"value": "5", "newvalue": "dormant"}, {"value": "6", "newvalue": "notPresent"}, {"value": "7", "newvalue": "lowerLayerDown"},
        ]},
        {"uuid": uid("vm:poe"), "name": "MIKROTIK-MIB::mtxrPOEStatus", "mappings": [
            {"value": "1", "newvalue": "disabled"}, {"value": "2", "newvalue": "waitingForLoad"},
            {"value": "3", "newvalue": "poweredOn"}, {"value": "4", "newvalue": "overload"},
            {"value": "5", "newvalue": "shortCircuit"}, {"value": "6", "newvalue": "voltageTooLow"}, {"value": "7", "newvalue": "currentTooLow"},
            {"value": "8", "newvalue": "powerReset"}, {"value": "9", "newvalue": "voltageTooHigh"}, {"value": "10", "newvalue": "controllerError"},
            {"value": "11", "newvalue": "controllerUpgrade"}, {"value": "12", "newvalue": "poeInDetected"}, {"value": "13", "newvalue": "noValidPsu"},
            {"value": "14", "newvalue": "controllerInit"}, {"value": "15", "newvalue": "lowVoltageTooLow"},
        ]},
        {"uuid": uid("vm:vrrp"), "name": "MIKROTIK-MIB::mtxrVrrpState", "mappings": [
            {"value": "0", "newvalue": "init"}, {"value": "1", "newvalue": "master"}, {"value": "2", "newvalue": "backup"}, {"value": "3", "newvalue": "fail"},
        ]},
        {"uuid": uid("vm:netwatch"), "name": "MIKROTIK-MIB::mtxrNetwatchStatus", "mappings": [
            {"value": "0", "newvalue": "unknown"}, {"value": "1", "newvalue": "down"}, {"value": "2", "newvalue": "up"},
        ]},
    ]


def build_dashboards() -> list[dict]:
    return [
        {
            "uuid": uid("dash:overview"),
            "name": "MikroTik RouterOS Overview",
            "pages": [
                {
                    "name": "System & Health",
                    "widgets": [
                        {
                            "type": "svggraph", "name": "Connection tracking (Total / IPv4 / IPv6)", "width": "12", "height": "5",
                            "fields": [
                                {"type": "INTEGER", "name": "ds.0.dataset_type", "value": "0"},
                                {"type": "STRING", "name": "ds.0.items.0", "value": "Connection tracking: Total entries"},
                                {"type": "STRING", "name": "ds.0.items.1", "value": "Connection tracking: IPv4 entries"},
                                {"type": "STRING", "name": "ds.0.items.2", "value": "Connection tracking: IPv6 entries"},
                                {"type": "STRING", "name": "ds.0.color.0", "value": "1A7C11"},
                                {"type": "STRING", "name": "ds.0.color.1", "value": "2774A4"},
                                {"type": "STRING", "name": "ds.0.color.2", "value": "F63100"},
                            ],
                        },
                        {
                            "type": "svggraph", "name": "DHCP active leases", "x": "12", "width": "12", "height": "5",
                            "fields": [
                                {"type": "INTEGER", "name": "ds.0.dataset_type", "value": "0"},
                                {"type": "STRING", "name": "ds.0.items.0", "value": "DHCP: Active leases"},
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
    'High ICMP ping loss':
        'Fires when the minimum ICMP packet loss over 5 minutes is above {$MIKROTIK.ICMP.LOSS.WARN}% but below 100%. Check the network path and link quality; total loss is reported by the unavailability trigger.',
    'High ICMP ping response time':
        'Fires when the average ICMP response time over 5 minutes is above {$MIKROTIK.ICMP.RESP.WARN} s. Check network congestion and the load of the router.',
    'No SNMP data collection':
        'Fires when Zabbix has had no successful SNMP data collection from the host during {$MIKROTIK.SNMP.TIMEOUT}. Check the SNMP service, community and allowed addresses on the router, and the network path.',
    '{HOST.NAME} has been restarted (uptime < 10m)':
        'Fires when the system uptime is below 10 minutes, meaning the router rebooted recently. Check whether the restart was planned and why it happened; it can be closed manually.',
    'High connection tracking table entries (>{$MIKROTIK.CT.WARN})':
        'Fires when even the lowest number of connection tracking entries over 5 minutes is above {$MIKROTIK.CT.WARN}. Check for scans, floods or a misbehaving client, and the connection tracking limits of the router.',
    'CPU core #{#SNMPINDEX}: High utilization (>{$MIKROTIK.CPU.UTIL.WARN}% for 5m)':
        'Fires when even the lowest utilization of this CPU core over 5 minutes is above {$MIKROTIK.CPU.UTIL.WARN}%. Check the traffic load, firewall or queue rules and running services.',
    '{#STORAGE.DESCR}: High utilization (>{$MIKROTIK.STORAGE.UTIL.WARN}%)':
        'Fires when even the lowest utilization of this memory or storage area over 5 minutes is above {$MIKROTIK.STORAGE.UTIL.WARN}%. Check files, logs and packages, or the services using memory; the critical trigger fires above {$MIKROTIK.STORAGE.UTIL.CRIT}%.',
    '{#STORAGE.DESCR}: Critical utilization (>{$MIKROTIK.STORAGE.UTIL.CRIT}%)':
        'Fires when even the lowest utilization of this memory or storage area over 5 minutes is above {$MIKROTIK.STORAGE.UTIL.CRIT}%. Free space or memory right away to avoid failures.',
    'Interface {#IFNAME}: Link down':
        'Fires when the interface operational status becomes down (2) after a state change, only if {$MIKROTIK.IFCONTROL} is 1 for this interface. Check the cable, the peer device and the port; set {$MIKROTIK.IFCONTROL:"<interface>"} to 0 to ignore a port that is normally unused.',
    '{#GAUGE.NAME}: High temperature (>{$MIKROTIK.TEMP.WARN}°C)':
        'Fires when even the lowest reading of this temperature sensor over 5 minutes is above {$MIKROTIK.TEMP.WARN}°C. Check airflow, fans and the room temperature.',
    '{#GAUGE.NAME}: Critical temperature (>{$MIKROTIK.TEMP.CRIT}°C)':
        'Fires when even the lowest reading of this temperature sensor over 5 minutes is above {$MIKROTIK.TEMP.CRIT}°C. Check cooling immediately to avoid damage or an automatic shutdown.',
    'PoE [{#POE.NAME}]: Overload or short circuit':
        'Fires when the PoE-Out port status is overload (4) or shortCircuit (5). Check the connected device and its cable, and the total PoE budget of the router.',
    'SFP [{#SFP.NAME}]: RX Loss of Signal (LOS)':
        'Fires when the SFP module reports loss of received signal. Check the fiber or DAC cable, its connectors and the transmitter at the other end.',
    'SFP [{#SFP.NAME}]: TX Fault':
        'Fires when the SFP module reports a transmitter fault. Reseat or replace the module and check that it is supported by the router.',
    'SFP [{#SFP.NAME}]: Low RX optical power (<{$MIKROTIK.SFP.RX.LOW} dBm)':
        'Fires when the lowest RX optical power over 5 minutes is below {$MIKROTIK.SFP.RX.LOW} dBm. Check for a dirty or bent fiber, a weak transmitter or a link that is too long.',
    'SFP [{#SFP.NAME}]: High temperature (>{$MIKROTIK.SFP.TEMP.WARN}°C)':
        'Fires when even the lowest SFP module temperature over 5 minutes is above {$MIKROTIK.SFP.TEMP.WARN}°C. Check airflow around the module and the room temperature.',
    'IP pool [{#POOL.NAME}]: High utilization (>{$MIKROTIK.IPPOOL.UTIL.WARN}%)':
        'Fires when the utilization of this IP pool is above {$MIKROTIK.IPPOOL.UTIL.WARN}%. Check the leases in use, clean up old ones or enlarge the pool.',
    'VRRP [{#VRRP.NAME}]: Failed state':
        'Fires when the VRRP instance state is fail (3). Check the underlying interface and the VRRP configuration of the router.',
    'VRRP [{#VRRP.NAME}]: State changed ({ITEM.LASTVALUE1})':
        'Fires when the VRRP instance state changes, for example master to backup. Check whether a failover happened and why; it can be closed manually.',
    'Netwatch [{#NW.NAME} / {#NW.HOST}]: Probe DOWN':
        'Fires when the Netwatch probe status is down (1). Check the probed host or service and the network path from the router.',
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
                        "Generic MikroTik RouterOS template exploiting the full MIKROTIK-MIB (enterprises.14988) "
                        "plus IF-MIB 64-bit, HOST-RESOURCES-MIB and ICMP ping.\n"
                        "Uses SNMP bulk walks with dependent items and dependent LLD so absent hardware features "
                        "(SFP, PoE, Wi-Fi Wave2, VRRP, Netwatch, LTE, IP pools, queues) produce zero unsupported items.\n"
                        f"Author: {AUTHOR} | License: MIT"
                    ),
                    "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                    "groups": [{"name": GROUP}],
                    "items": build_items(),
                    "discovery_rules": build_discovery_rules(),
                    "tags": tags(("class", "network"), ("target", "mikrotik")),
                    "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                    "dashboards": build_dashboards(),
                    "valuemaps": build_valuemaps(),
                }
            ],
            "triggers": build_template_triggers(),
        }
    }


def render_yaml() -> str:
    return yaml.safe_dump(apply_trigger_descriptions(build_export()), sort_keys=False, allow_unicode=True, width=120)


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
