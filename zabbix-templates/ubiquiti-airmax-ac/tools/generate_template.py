#!/usr/bin/env python3
"""Generate the "Ubiquiti airMAX AC by SNMP" Zabbix template (export format 7.0).

Deterministic UUIDv4 generation: running twice produces a byte-identical YAML file.
Covers strictly verified SNMPv1 OIDs exposed by Ubiquiti airOS 8 (airMAX AC, e.g. LiteBeam 5AC):
- SNMPv2-MIB (system metadata, uptime)
- FROGFOOT-RESOURCES-MIB (1.3.6.1.4.1.10002: memory and load averages)
- UBNT-AirMAX-MIB (1.3.6.1.4.1.41112.1.4: radio, per-chain RSSI, wireless stats, host CPU, station LLD with Counter64)
- IF-MIB ifTable (1.3.6.1.2.1.2.2: 32-bit interface counters safe against wrap at 1s polling)

Usage:
    python3 tools/generate_template.py
    python3 tools/generate_template.py --check
    python3 tools/generate_template.py --macros-md
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import yaml

EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-0"
TEMPLATE = "Ubiquiti airMAX AC by SNMP"
T = TEMPLATE
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("a19a50ac-4111-4280-9e54-6d7a00000001")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_ubiquiti_airmax_ac_snmp.yaml"

OIDS = {
    # SNMPv2-MIB
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysObjectID": "1.3.6.1.2.1.1.2.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "sysContact": "1.3.6.1.2.1.1.4.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
    "sysLocation": "1.3.6.1.2.1.1.6.0",
    # FROGFOOT-RESOURCES-MIB
    "memTotal": "1.3.6.1.4.1.10002.1.1.1.1.1.0",
    "memFree": "1.3.6.1.4.1.10002.1.1.1.1.2.0",
    "memBuffer": "1.3.6.1.4.1.10002.1.1.1.1.3.0",
    "memCache": "1.3.6.1.4.1.10002.1.1.1.1.4.0",
    "loadAvg1": "1.3.6.1.4.1.10002.1.1.1.4.2.1.3.1",
    "loadAvg5": "1.3.6.1.4.1.10002.1.1.1.4.2.1.3.2",
    "loadAvg15": "1.3.6.1.4.1.10002.1.1.1.4.2.1.3.3",
    # UBNT-AirMAX-MIB — ubntRadioEntry (.1)
    "ubntRadioMode": "1.3.6.1.4.1.41112.1.4.1.1.2.1",
    "ubntRadioFreq": "1.3.6.1.4.1.41112.1.4.1.1.4.1",
    "ubntRadioDfsEnabled": "1.3.6.1.4.1.41112.1.4.1.1.5.1",
    "ubntRadioTxPower": "1.3.6.1.4.1.41112.1.4.1.1.6.1",
    "ubntRadioChainmask": "1.3.6.1.4.1.41112.1.4.1.1.8.1",
    "ubntRadioAntenna": "1.3.6.1.4.1.41112.1.4.1.1.9.1",
    # UBNT-AirMAX-MIB — ubntRadioRssiEntry (chain 0 = .1.1, chain 1 = .1.2)
    "ubntRadioRssiChain0": "1.3.6.1.4.1.41112.1.4.2.1.2.1.1",
    "ubntRadioRssiChain1": "1.3.6.1.4.1.41112.1.4.2.1.2.1.2",
    # UBNT-AirMAX-MIB — ubntWlStatEntry (.1)
    "ubntWlStatSsid": "1.3.6.1.4.1.41112.1.4.5.1.2.1",
    "ubntWlStatApMac": "1.3.6.1.4.1.41112.1.4.5.1.4.1",
    "ubntWlStatSignal": "1.3.6.1.4.1.41112.1.4.5.1.5.1",
    "ubntWlStatRssi": "1.3.6.1.4.1.41112.1.4.5.1.6.1",
    "ubntWlStatCcq": "1.3.6.1.4.1.41112.1.4.5.1.7.1",
    "ubntWlStatNoiseFloor": "1.3.6.1.4.1.41112.1.4.5.1.8.1",
    "ubntWlStatTxRate": "1.3.6.1.4.1.41112.1.4.5.1.9.1",
    "ubntWlStatRxRate": "1.3.6.1.4.1.41112.1.4.5.1.10.1",
    "ubntWlStatSecurity": "1.3.6.1.4.1.41112.1.4.5.1.11.1",
    "ubntWlStatWdsEnabled": "1.3.6.1.4.1.41112.1.4.5.1.12.1",
    "ubntWlStatChanWidth": "1.3.6.1.4.1.41112.1.4.5.1.14.1",
    "ubntWlStatStaCount": "1.3.6.1.4.1.41112.1.4.5.1.15.1",
    # UBNT-AirMAX-MIB — ubntStaEntry (LLD base OIDs)
    "ubntStaName": "1.3.6.1.4.1.41112.1.4.7.1.2",
    "ubntStaSignal": "1.3.6.1.4.1.41112.1.4.7.1.3",
    "ubntStaNoiseFloor": "1.3.6.1.4.1.41112.1.4.7.1.4",
    "ubntStaLastIp": "1.3.6.1.4.1.41112.1.4.7.1.10",
    "ubntStaTxRate": "1.3.6.1.4.1.41112.1.4.7.1.11",
    "ubntStaRxRate": "1.3.6.1.4.1.41112.1.4.7.1.12",
    "ubntStaTxBytes": "1.3.6.1.4.1.41112.1.4.7.1.13",
    "ubntStaRxBytes": "1.3.6.1.4.1.41112.1.4.7.1.14",
    "ubntStaConnTime": "1.3.6.1.4.1.41112.1.4.7.1.15",
    "ubntStaLocalCINR": "1.3.6.1.4.1.41112.1.4.7.1.16",
    "ubntStaTxCapacity": "1.3.6.1.4.1.41112.1.4.7.1.17",
    "ubntStaRxCapacity": "1.3.6.1.4.1.41112.1.4.7.1.18",
    "ubntStaTxAirtime": "1.3.6.1.4.1.41112.1.4.7.1.19",
    "ubntStaRxAirtime": "1.3.6.1.4.1.41112.1.4.7.1.20",
    "ubntStaTxLatency": "1.3.6.1.4.1.41112.1.4.7.1.21",
    # UBNT-AirMAX-MIB — ubntHostInfo
    "ubntHostNetrole": "1.3.6.1.4.1.41112.1.4.8.2.0",
    "ubntHostCpuLoad": "1.3.6.1.4.1.41112.1.4.8.3.0",
    # Master walk subtrees (kept <= 512 chars per Zabbix snmp_oid limit)
    "walkRadioEntry": "1.3.6.1.4.1.41112.1.4.1.1",
    "walkRadioRssi": "1.3.6.1.4.1.41112.1.4.2.1.2",
    "walkWlStatEntry": "1.3.6.1.4.1.41112.1.4.5.1",
    "walkStaEntry": "1.3.6.1.4.1.41112.1.4.7.1",
    "walkHostNetrole": "1.3.6.1.4.1.41112.1.4.8.2",
    "walkHostCpuLoad": "1.3.6.1.4.1.41112.1.4.8.3",
    "walkFrogfootMem": "1.3.6.1.4.1.10002.1.1.1.1",
    "walkFrogfootLoad": "1.3.6.1.4.1.10002.1.1.1.4.2.1.3",
    # IF-MIB ifTable
    "ifDescr": "1.3.6.1.2.1.2.2.1.2",
    "ifType": "1.3.6.1.2.1.2.2.1.3",
    "ifMtu": "1.3.6.1.2.1.2.2.1.4",
    "ifSpeed": "1.3.6.1.2.1.2.2.1.5",
    "ifPhysAddress": "1.3.6.1.2.1.2.2.1.6",
    "ifAdminStatus": "1.3.6.1.2.1.2.2.1.7",
    "ifOperStatus": "1.3.6.1.2.1.2.2.1.8",
    "ifInOctets": "1.3.6.1.2.1.2.2.1.10",
    "ifInUcastPkts": "1.3.6.1.2.1.2.2.1.11",
    "ifInDiscards": "1.3.6.1.2.1.2.2.1.13",
    "ifInErrors": "1.3.6.1.2.1.2.2.1.14",
    "ifOutOctets": "1.3.6.1.2.1.2.2.1.16",
    "ifOutUcastPkts": "1.3.6.1.2.1.2.2.1.17",
    "ifOutDiscards": "1.3.6.1.2.1.2.2.1.19",
    "ifOutErrors": "1.3.6.1.2.1.2.2.1.20",
}

MACROS = [
    ("{$AIRMAX.CPU.UTIL.WARN}", "85", "Warning threshold for airMAX host CPU utilization percentage."),
    ("{$AIRMAX.HISTORY.FAST}", "60d", "History retention period for 1s fast radio and network metrics."),
    ("{$AIRMAX.HISTORY.SLOW}", "60d", "History retention period for 30s metadata, status, memory and ICMP metrics."),
    ("{$AIRMAX.ICMP.LOSS.WARN}", "20", "Warning threshold for ICMP packet loss percentage."),
    ("{$AIRMAX.ICMP.RESPONSE.TIME.WARN}", "0.15", "Warning threshold for ICMP response time in seconds."),
    ("{$AIRMAX.IF.ERRORS.WARN}", "2", "Warning threshold (errors/s over 5m) for interface error triggers."),
    ("{$AIRMAX.IF.MATCHES}", "^.*$", "Regex of interface names to include in IF-MIB discovery."),
    ("{$AIRMAX.IF.NOT_MATCHES}", "^(lo|gre0|teql0|sit0|airview1)$", "Regex of virtual/loopback interfaces excluded by default."),
    ("{$AIRMAX.IFCONTROL}", "1", "Enable Link down trigger on discovered interfaces (1=enabled, 0=disabled)."),
    ("{$AIRMAX.INTERVAL.FAST}", "1s", "Polling interval for fast radio/station and IF-MIB traffic counters."),
    ("{$AIRMAX.INTERVAL.SLOW}", "30s", "Polling interval for system metadata, CPU/memory, radio config and ICMP."),
    ("{$AIRMAX.MEMORY.UTIL.WARN}", "90", "Warning threshold for memory utilization percentage."),
    ("{$AIRMAX.SIGNAL.WARN}", "-72", "Warning threshold for weak wireless signal strength in dBm."),
    ("{$AIRMAX.SNMP.TIMEOUT}", "5m", "Evaluation window for the SNMP availability trigger."),
    ("{$AIRMAX.STA.MIN}", "1", "Minimum expected connected stations on the wireless link."),
    ("{$AIRMAX.TRENDS}", "1095d", "Trends retention period for numeric metrics."),
]


def u4(name: str) -> str:
    b = bytearray(uuid.uuid5(UUID_NAMESPACE, name).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def dep_walk(
    key: str,
    name: str,
    oid_key: str,
    master: str,
    desc: str,
    *,
    component: str = "wireless",
    history: str = "{$AIRMAX.HISTORY.FAST}",
    trends: str = "{$AIRMAX.TRENDS}",
    value_type: str | None = None,
    units: str = "",
    mult: str | None = None,
    discard_hb: str | None = None,
    valuemap: str | None = None,
    triggers: list[dict] | None = None,
) -> dict:
    prep: list[dict] = [{"type": "SNMP_WALK_VALUE", "parameters": [OIDS[oid_key], "0"]}]
    if mult:
        prep.append({"type": "MULTIPLIER", "parameters": [mult]})
    if discard_hb:
        prep.append({"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [discard_hb]})
    item: dict = {
        "uuid": u4(f"item:{key}"),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "history": history,
        "description": desc,
        "preprocessing": prep,
        "master_item": {"key": master},
        "tags": [{"tag": "component", "value": component}],
    }
    if value_type:
        item["value_type"] = value_type
    if value_type not in ("CHAR", "TEXT"):
        item["trends"] = trends
    if units:
        item["units"] = units
    if valuemap:
        item["valuemap"] = {"name": valuemap}
    if triggers:
        item["triggers"] = triggers
    return item


def build_template() -> dict:
    fast_radio_oids = [
        "walkRadioRssi",
        "walkWlStatEntry",
        "walkStaEntry",
        "walkHostCpuLoad",
    ]
    slow_radio_oids = [
        "walkRadioEntry",
        "walkWlStatEntry",
        "walkStaEntry",
        "walkHostNetrole",
        "walkFrogfootMem",
        "walkFrogfootLoad",
    ]

    items: list[dict] = [
        # System scalars (SNMPv2-MIB)
        {
            "uuid": u4("item:sysDescr"),
            "name": "System description",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysDescr']}]",
            "key": "airmax.system.descr",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysDescr. Kernel and airOS build banner.",
            "inventory_link": "OS",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:sysdescr"),
                "expression": f"change(/{T}/airmax.system.descr)=1 and length(last(/{T}/airmax.system.descr))>0",
                "name": "Ubiquiti airMAX: System description / firmware has changed",
                "event_name": "Ubiquiti airMAX: System description changed ({ITEM.VALUE})",
                "opdata": "Banner: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The airMAX sysDescr changed, typically after a firmware upgrade. Acknowledge to close manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysObjectID"),
            "name": "System object ID",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysObjectID']}]",
            "key": "airmax.system.objectid",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysObjectID. Enterprise hardware identifier.",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:sysUpTime"),
            "name": "System uptime",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysUpTime']}]",
            "key": "airmax.system.uptime",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "units": "uptime",
            "description": "MIB: SNMPv2-MIB::sysUpTime (centiseconds multiplied by 0.01 to seconds).",
            "preprocessing": [{"type": "MULTIPLIER", "parameters": ["0.01"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:uptime"),
                "expression": f"last(/{T}/airmax.system.uptime)<10m",
                "name": "Ubiquiti airMAX: Device has been restarted",
                "opdata": "Uptime: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "Device uptime is under 10 minutes, indicating a recent reboot or power interruption.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysContact"),
            "name": "System contact",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysContact']}]",
            "key": "airmax.system.contact",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysContact. Contact configured on the airMAX device.",
            "inventory_link": "CONTACT",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:sysName"),
            "name": "System name",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysName']}]",
            "key": "airmax.system.name",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysName. Administratively assigned device name.",
            "inventory_link": "NAME",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:sysname"),
                "expression": f"change(/{T}/airmax.system.name)=1 and length(last(/{T}/airmax.system.name))>0",
                "name": "Ubiquiti airMAX: System name has changed",
                "event_name": "Ubiquiti airMAX: System name changed ({ITEM.VALUE})",
                "opdata": "Name: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The configured SNMP sysName changed. Acknowledge to close manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysLocation"),
            "name": "System location",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysLocation']}]",
            "key": "airmax.system.location",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysLocation. Configured physical location.",
            "inventory_link": "LOCATION",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        # ICMP + SNMP availability
        {
            "uuid": u4("item:icmpping"),
            "name": "ICMP ping",
            "type": "SIMPLE",
            "key": "icmpping",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "{$AIRMAX.TRENDS}",
            "description": "ICMP reachability probe to the airMAX management IP.",
            "valuemap": {"name": "Service state"},
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmpping"),
                "expression": f"max(/{T}/icmpping,#3)=0",
                "name": "Ubiquiti airMAX: Unavailable by ICMP ping",
                "opdata": "Ping state: {ITEM.LASTVALUE1}",
                "priority": "HIGH",
                "description": "The airMAX radio did not respond to 3 consecutive ICMP probes. Check PoE, Ethernet cable and wireless link.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("item:icmppingloss"),
            "name": "ICMP loss",
            "type": "SIMPLE",
            "key": "icmppingloss",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "description": "Percentage of lost ICMP packets.",
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmploss"),
                "expression": f"min(/{T}/icmppingloss,5m)>{{$AIRMAX.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100",
                "name": "Ubiquiti airMAX: High ICMP ping loss",
                "opdata": "Loss: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "ICMP packet loss exceeded {$AIRMAX.ICMP.LOSS.WARN}% over 5 minutes.",
                "dependencies": [{"name": "Ubiquiti airMAX: Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("item:icmppingsec"),
            "name": "ICMP response time",
            "type": "SIMPLE",
            "key": "icmppingsec",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "s",
            "description": "Average ICMP round-trip latency.",
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmpsec"),
                "expression": f"avg(/{T}/icmppingsec,5m)>{{$AIRMAX.ICMP.RESPONSE.TIME.WARN}}",
                "name": "Ubiquiti airMAX: High ICMP ping response time",
                "opdata": "Latency: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "Average ICMP latency exceeded {$AIRMAX.ICMP.RESPONSE.TIME.WARN}s over 5 minutes.",
                "dependencies": [{"name": "Ubiquiti airMAX: High ICMP ping loss", "expression": f"min(/{T}/icmppingloss,5m)>{{$AIRMAX.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100"}],
                "tags": [{"tag": "scope", "value": "performance"}],
            }],
        },
        {
            "uuid": u4("item:snmp_available"),
            "name": "SNMP agent availability",
            "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "description": "Availability of the SNMP agent on the airMAX device (0=not available, 1=available, 2=unknown).",
            "valuemap": {"name": "zabbix.host.available"},
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:snmp_available"),
                "expression": f"max(/{T}/zabbix[host,snmp,available],{{$AIRMAX.SNMP.TIMEOUT}})=0",
                "name": "Ubiquiti airMAX: No SNMP data collection",
                "opdata": "Current state: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "SNMP polling failed for {$AIRMAX.SNMP.TIMEOUT}. Verify SNMPv1 community and reachability.",
                "dependencies": [{"name": "Ubiquiti airMAX: Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        # Master SNMP walk items (SNMPv1 compatible via GetNext)
        {
            "uuid": u4("item:radioFastWalk"),
            "name": "airMAX radio and stations fast walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in fast_radio_oids) + "]",
            "key": "airmax.radio.fast.walk",
            "delay": "{$AIRMAX.INTERVAL.FAST}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master SNMP walk for fast-changing UBNT-AirMAX-MIB wireless, station and CPU load metrics.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:radioSlowWalk"),
            "name": "airMAX config, stations discovery and system resources walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in slow_radio_oids) + "]",
            "key": "airmax.radio.slow.walk",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master SNMP walk for UBNT-AirMAX-MIB configuration, station inventory and FROGFOOT-RESOURCES-MIB memory/load.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:ifConfigWalk"),
            "name": "Interfaces config and discovery walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in ("ifDescr", "ifType", "ifMtu", "ifSpeed", "ifPhysAddress", "ifAdminStatus", "ifOperStatus")) + "]",
            "key": "airmax.net.if.config.walk",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master SNMP walk for IF-MIB interface descriptors, MTU, speed, MAC and admin/oper states.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:ifStatsWalk"),
            "name": "Interfaces counters walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in ("ifInOctets", "ifInUcastPkts", "ifInDiscards", "ifInErrors", "ifOutOctets", "ifOutUcastPkts", "ifOutDiscards", "ifOutErrors")) + "]",
            "key": "airmax.net.if.stats.walk",
            "delay": "{$AIRMAX.INTERVAL.FAST}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master SNMP walk at 1s for 32-bit IF-MIB byte, packet, discard and error counters.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        # Radio config (slow)
        dep_walk("airmax.radio.mode", "Radio operating mode", "ubntRadioMode", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioMode (1=sta, 2=ap, 3=aprepeater, 4=apwds).",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", discard_hb="6h", valuemap="UBNT::ubntRadioMode"),
        dep_walk("airmax.radio.frequency", "Radio frequency", "ubntRadioFreq", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioFreq. Operating center frequency in MHz.",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", units="MHz", discard_hb="6h"),
        dep_walk("airmax.radio.dfs", "Radio DFS enabled", "ubntRadioDfsEnabled", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioDfsEnabled (1=true, 2=false).",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", discard_hb="12h", valuemap="SNMPv2-TC::TruthValue"),
        dep_walk("airmax.radio.tx_power", "Radio TX power", "ubntRadioTxPower", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioTxPower. Conducted transmit power in dBm (can be negative on high-gain dishes).",
                 history="{$AIRMAX.HISTORY.SLOW}", value_type="FLOAT", units="dBm", discard_hb="1h"),
        dep_walk("airmax.radio.chainmask", "Radio chainmask", "ubntRadioChainmask", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioChainmask. Active MIMO chain bitmask (3 = 2x2).",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", discard_hb="12h"),
        dep_walk("airmax.radio.antenna", "Radio antenna gain / model", "ubntRadioAntenna", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioAntenna. Configured antenna gain/description.",
                 history="{$AIRMAX.HISTORY.SLOW}", value_type="CHAR", discard_hb="12h"),
        dep_walk("airmax.wl.ssid", "Wireless SSID", "ubntWlStatSsid", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatSsid. Configured wireless link SSID.",
                 history="{$AIRMAX.HISTORY.SLOW}", value_type="CHAR", discard_hb="6h"),
        dep_walk("airmax.wl.ap_mac", "Wireless AP MAC address", "ubntWlStatApMac", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatApMac. Associated Access Point MAC address.",
                 history="{$AIRMAX.HISTORY.SLOW}", value_type="CHAR", discard_hb="6h"),
        dep_walk("airmax.wl.security", "Wireless security mode", "ubntWlStatSecurity", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatSecurity. Wireless encryption mode (e.g. WPA2).",
                 history="{$AIRMAX.HISTORY.SLOW}", value_type="CHAR", discard_hb="12h"),
        dep_walk("airmax.wl.wds", "Wireless WDS enabled", "ubntWlStatWdsEnabled", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatWdsEnabled. Transparent L2 bridge WDS mode (1=true, 2=false).",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", discard_hb="12h", valuemap="SNMPv2-TC::TruthValue"),
        dep_walk("airmax.wl.channel_width", "Wireless channel width", "ubntWlStatChanWidth", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatChanWidth. Channel bandwidth in MHz.",
                 history="{$AIRMAX.HISTORY.SLOW}", trends="0", units="MHz", discard_hb="6h"),
        dep_walk("airmax.host.netrole", "Host network role", "ubntHostNetrole", "airmax.radio.slow.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntHostNetrole (0=unknown, 1=bridge, 2=router, 3=soho).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", trends="0", discard_hb="12h", valuemap="UBNT::ubntHostNetrole"),
        # Radio live metrics (fast)
        dep_walk("airmax.wl.signal", "Wireless signal strength", "ubntWlStatSignal", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatSignal. Current wireless signal strength in dBm.",
                 value_type="FLOAT", units="dBm",
                 triggers=[{
                     "uuid": u4("trigger:signal_weak"),
                     "expression": f"avg(/{T}/airmax.wl.signal,5m)<{{$AIRMAX.SIGNAL.WARN}}",
                     "name": "Ubiquiti airMAX: Weak wireless signal",
                     "opdata": "Signal: {ITEM.LASTVALUE1}",
                     "priority": "WARNING",
                     "description": "Average wireless signal fell below {$AIRMAX.SIGNAL.WARN} dBm over 5 minutes. Check alignment and Fresnel zone.",
                     "tags": [{"tag": "scope", "value": "performance"}],
                 }]),
        dep_walk("airmax.wl.noise_floor", "Wireless noise floor", "ubntWlStatNoiseFloor", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatNoiseFloor. Measured RF noise floor in dBm.",
                 value_type="FLOAT", units="dBm"),
        {
            "uuid": u4("item:airmax.wl.snr"),
            "name": "Wireless SNR (calculated)",
            "type": "CALCULATED",
            "key": "airmax.wl.snr",
            "delay": "{$AIRMAX.INTERVAL.FAST}",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "dB",
            "params": f"last(//{T}/airmax.wl.signal)-last(//{T}/airmax.wl.noise_floor)".replace(f"//{T}/", "//"),
            "description": "Calculated Signal-to-Noise Ratio (ubntWlStatSignal - ubntWlStatNoiseFloor) in dB.",
            "tags": [{"tag": "component", "value": "wireless"}],
        },
        dep_walk("airmax.wl.rssi", "Wireless RSSI", "ubntWlStatRssi", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatRssi. Combined RSSI indicator.",
                 value_type="FLOAT", units="dB"),
        dep_walk("airmax.radio.rssi.chain0", "Radio Chain 0 RSSI", "ubntRadioRssiChain0", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioRssi (.1.1). Chain 0 receive signal indicator.",
                 value_type="FLOAT", units="dB"),
        dep_walk("airmax.radio.rssi.chain1", "Radio Chain 1 RSSI", "ubntRadioRssiChain1", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntRadioRssi (.1.2). Chain 1 receive signal indicator.",
                 value_type="FLOAT", units="dB"),
        dep_walk("airmax.wl.ccq", "Wireless link quality / CINR index", "ubntWlStatCcq", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatCcq. Link quality / CINR value reported by airOS 8.",
                 value_type="FLOAT"),
        dep_walk("airmax.wl.tx_rate", "Wireless TX data rate", "ubntWlStatTxRate", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatTxRate. Current wireless modulation TX rate in bps.",
                 units="bps"),
        dep_walk("airmax.wl.rx_rate", "Wireless RX data rate", "ubntWlStatRxRate", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatRxRate. Current wireless modulation RX rate in bps.",
                 units="bps"),
        dep_walk("airmax.wl.sta_count", "Connected wireless stations", "ubntWlStatStaCount", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntWlStatStaCount. Number of associated peer stations.",
                 units="stations",
                 triggers=[{
                     "uuid": u4("trigger:sta_count_low"),
                     "expression": f"max(/{T}/airmax.wl.sta_count,2m)<{{$AIRMAX.STA.MIN}}",
                     "name": "Ubiquiti airMAX: Wireless link down (fewer than {$AIRMAX.STA.MIN} station)",
                     "opdata": "Stations: {ITEM.LASTVALUE1}",
                     "priority": "HIGH",
                     "description": "Connected station count stayed below {$AIRMAX.STA.MIN} for 2 minutes, indicating a PtP/PtMP wireless link drop.",
                     "dependencies": [{"name": "Ubiquiti airMAX: No SNMP data collection", "expression": f"max(/{T}/zabbix[host,snmp,available],{{$AIRMAX.SNMP.TIMEOUT}})=0"}],
                     "tags": [{"tag": "scope", "value": "availability"}],
                 }]),
        # CPU & Memory (UBNT + Frogfoot)
        dep_walk("airmax.cpu.util", "CPU utilization", "ubntHostCpuLoad", "airmax.radio.fast.walk",
                 "MIB: UBNT-AirMAX-MIB::ubntHostCpuLoad (hundredths of a percent multiplied by 0.01).",
                 component="system", value_type="FLOAT", units="%", mult="0.01",
                 triggers=[{
                     "uuid": u4("trigger:cpu_high"),
                     "expression": f"min(/{T}/airmax.cpu.util,5m)>{{$AIRMAX.CPU.UTIL.WARN}}",
                     "name": "Ubiquiti airMAX: High CPU utilization",
                     "opdata": "CPU: {ITEM.LASTVALUE1}",
                     "priority": "WARNING",
                     "description": "Host CPU utilization exceeded {$AIRMAX.CPU.UTIL.WARN}% continuously for 5 minutes.",
                     "tags": [{"tag": "scope", "value": "performance"}],
                 }]),
        dep_walk("airmax.cpu.load.1m", "Load average (1m)", "loadAvg1", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::loadValue.1 (Linux 1-minute load average * 100, multiplied by 0.01).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", value_type="FLOAT", mult="0.01"),
        dep_walk("airmax.cpu.load.5m", "Load average (5m)", "loadAvg5", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::loadValue.2 (Linux 5-minute load average * 100, multiplied by 0.01).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", value_type="FLOAT", mult="0.01"),
        dep_walk("airmax.cpu.load.15m", "Load average (15m)", "loadAvg15", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::loadValue.3 (Linux 15-minute load average * 100, multiplied by 0.01).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", value_type="FLOAT", mult="0.01"),
        dep_walk("airmax.memory.total", "Total memory", "memTotal", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::memTotal (KB multiplied by 1024 to bytes).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", units="B", mult="1024", discard_hb="6h"),
        dep_walk("airmax.memory.free", "Free memory", "memFree", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::memFree (KB multiplied by 1024 to bytes).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", units="B", mult="1024"),
        dep_walk("airmax.memory.buffers", "Buffers memory", "memBuffer", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::memBuffer (KB multiplied by 1024 to bytes).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", units="B", mult="1024"),
        dep_walk("airmax.memory.cached", "Cached memory", "memCache", "airmax.radio.slow.walk",
                 "MIB: FROGFOOT-RESOURCES-MIB::memCache (KB multiplied by 1024 to bytes).",
                 component="system", history="{$AIRMAX.HISTORY.SLOW}", units="B", mult="1024"),
        {
            "uuid": u4("item:airmax.memory.util"),
            "name": "Memory utilization",
            "type": "CALCULATED",
            "key": "airmax.memory.util",
            "delay": "{$AIRMAX.INTERVAL.SLOW}",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "params": "(last(//airmax.memory.total)-last(//airmax.memory.free)-last(//airmax.memory.buffers)-last(//airmax.memory.cached))/last(//airmax.memory.total)*100",
            "description": "Calculated used memory percentage excluding free, buffers and cache.",
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:mem_high"),
                "expression": f"min(/{T}/airmax.memory.util,5m)>{{$AIRMAX.MEMORY.UTIL.WARN}}",
                "name": "Ubiquiti airMAX: High memory utilization",
                "opdata": "Memory used: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "Memory utilization exceeded {$AIRMAX.MEMORY.UTIL.WARN}% for 5 minutes.",
                "tags": [{"tag": "scope", "value": "capacity"}],
            }],
        },
    ]

    # LLD 1: Associated stations (UBNT-AirMAX-MIB::ubntStaTable)
    sta_protos: list[dict] = [
        {
            "uuid": u4("staproto:signal"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Signal strength",
            "type": "DEPENDENT",
            "key": "airmax.sta.signal[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "dBm",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaSignal for peer {#STA.NAME} ({#STA.IP}).",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaSignal']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:noise"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Noise floor",
            "type": "DEPENDENT",
            "key": "airmax.sta.noise[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "dBm",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaNoiseFloor for peer {#STA.NAME} ({#STA.IP}).",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaNoiseFloor']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:cinr"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Local CINR",
            "type": "DEPENDENT",
            "key": "airmax.sta.cinr[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "dB",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaLocalCINR. Carrier-to-Interference-plus-Noise Ratio in dB.",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaLocalCINR']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:tx_rate"),
            "name": "Station {#STA.NAME} ({#STA.IP}): TX rate",
            "type": "DEPENDENT",
            "key": "airmax.sta.tx_rate[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaTxRate for peer {#STA.NAME} ({#STA.IP}).",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaTxRate']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:rx_rate"),
            "name": "Station {#STA.NAME} ({#STA.IP}): RX rate",
            "type": "DEPENDENT",
            "key": "airmax.sta.rx_rate[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaRxRate for peer {#STA.NAME} ({#STA.IP}).",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaRxRate']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:tx_cap"),
            "name": "Station {#STA.NAME} ({#STA.IP}): TX capacity",
            "type": "DEPENDENT",
            "key": "airmax.sta.tx_capacity[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaTxCapacity (Kbps multiplied by 1000 to bps).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaTxCapacity']}.{{#SNMPINDEX}}", "0"]},
                {"type": "MULTIPLIER", "parameters": ["1000"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:rx_cap"),
            "name": "Station {#STA.NAME} ({#STA.IP}): RX capacity",
            "type": "DEPENDENT",
            "key": "airmax.sta.rx_capacity[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaRxCapacity (Kbps multiplied by 1000 to bps).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaRxCapacity']}.{{#SNMPINDEX}}", "0"]},
                {"type": "MULTIPLIER", "parameters": ["1000"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:tx_bps"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Bits sent (Counter64)",
            "type": "DEPENDENT",
            "key": "airmax.sta.tx_bps[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaTxBytes (64-bit counter converted to bps).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaTxBytes']}.{{#SNMPINDEX}}", "0"]},
                {"type": "CHANGE_PER_SECOND", "parameters": [""]},
                {"type": "MULTIPLIER", "parameters": ["8"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:rx_bps"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Bits received (Counter64)",
            "type": "DEPENDENT",
            "key": "airmax.sta.rx_bps[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": "bps",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaRxBytes (64-bit counter converted to bps).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaRxBytes']}.{{#SNMPINDEX}}", "0"]},
                {"type": "CHANGE_PER_SECOND", "parameters": [""]},
                {"type": "MULTIPLIER", "parameters": ["8"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:tx_airtime"),
            "name": "Station {#STA.NAME} ({#STA.IP}): TX airtime",
            "type": "DEPENDENT",
            "key": "airmax.sta.tx_airtime[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaTxAirtime (tenths of a percent multiplied by 0.1).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaTxAirtime']}.{{#SNMPINDEX}}", "0"]},
                {"type": "MULTIPLIER", "parameters": ["0.1"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:rx_airtime"),
            "name": "Station {#STA.NAME} ({#STA.IP}): RX airtime",
            "type": "DEPENDENT",
            "key": "airmax.sta.rx_airtime[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaRxAirtime (tenths of a percent multiplied by 0.1).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaRxAirtime']}.{{#SNMPINDEX}}", "0"]},
                {"type": "MULTIPLIER", "parameters": ["0.1"]},
            ],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:tx_latency"),
            "name": "Station {#STA.NAME} ({#STA.IP}): TX latency",
            "type": "DEPENDENT",
            "key": "airmax.sta.tx_latency[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "value_type": "FLOAT",
            "units": "ms",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaTxLatency. Uplink radio latency in milliseconds.",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaTxLatency']}.{{#SNMPINDEX}}", "0"]}],
            "master_item": {"key": "airmax.radio.fast.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
        {
            "uuid": u4("staproto:conn_time"),
            "name": "Station {#STA.NAME} ({#STA.IP}): Connection uptime",
            "type": "DEPENDENT",
            "key": "airmax.sta.conn_time[{#SNMPINDEX}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "units": "uptime",
            "description": "MIB: UBNT-AirMAX-MIB::ubntStaConnTime (TimeTicks multiplied by 0.01 to seconds).",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ubntStaConnTime']}.{{#SNMPINDEX}}", "0"]},
                {"type": "MULTIPLIER", "parameters": ["0.01"]},
            ],
            "master_item": {"key": "airmax.radio.slow.walk"},
            "tags": [{"tag": "component", "value": "wireless"}, {"tag": "station", "value": "{#STA.IP}"}],
        },
    ]

    # LLD 2: Network interfaces (IF-MIB::ifTable)
    if_protos: list[dict] = [
        {
            "uuid": u4("proto:status"),
            "name": "Interface {#IFNAME}: Operational status",
            "type": "DEPENDENT",
            "key": "airmax.net.if.status[{#IFNAME}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "description": "MIB: IF-MIB::ifOperStatus for interface {#IFNAME}.",
            "valuemap": {"name": "IF-MIB::ifOperStatus"},
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifOperStatus']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
            "trigger_prototypes": [{
                "uuid": u4("trigproto:linkdown"),
                "expression": f"{{$AIRMAX.IFCONTROL:\"{{#IFNAME}}\"}}=1 and last(/{T}/airmax.net.if.status[{{#IFNAME}}])=2",
                "recovery_mode": "RECOVERY_EXPRESSION",
                "recovery_expression": f"last(/{T}/airmax.net.if.status[{{#IFNAME}}])<>2 or {{$AIRMAX.IFCONTROL:\"{{#IFNAME}}\"}}=0",
                "name": "Ubiquiti airMAX: Interface {#IFNAME}: Link down",
                "opdata": "State: {ITEM.LASTVALUE1}",
                "priority": "AVERAGE",
                "description": "Operational link state for {#IFNAME} is down (2). Mute with {$AIRMAX.IFCONTROL:\"{#IFNAME}\"}=0 if unused.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("proto:admin"),
            "name": "Interface {#IFNAME}: Admin status",
            "type": "DEPENDENT",
            "key": "airmax.net.if.admin[{#IFNAME}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "description": "MIB: IF-MIB::ifAdminStatus for interface {#IFNAME}.",
            "valuemap": {"name": "IF-MIB::ifAdminStatus"},
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifAdminStatus']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
        {
            "uuid": u4("proto:speed"),
            "name": "Interface {#IFNAME}: Speed",
            "type": "DEPENDENT",
            "key": "airmax.net.if.speed[{#IFNAME}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "units": "bps",
            "description": "MIB: IF-MIB::ifSpeed for interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifSpeed']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
            "trigger_prototypes": [{
                "uuid": u4("trigproto:speed"),
                "expression": f"change(/{T}/airmax.net.if.speed[{{#IFNAME}}])<0 and last(/{T}/airmax.net.if.speed[{{#IFNAME}}])>0 and last(/{T}/airmax.net.if.status[{{#IFNAME}}])=1",
                "name": "Ubiquiti airMAX: Interface {#IFNAME}: Ethernet speed degraded",
                "opdata": "Speed: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "Negotiated Ethernet speed dropped while link is up. Check PoE injector, cable and surge protector.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "performance"}],
            }],
        },
        {
            "uuid": u4("proto:mtu"),
            "name": "Interface {#IFNAME}: MTU",
            "type": "DEPENDENT",
            "key": "airmax.net.if.mtu[{#IFNAME}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "trends": "0",
            "units": "B",
            "description": "MIB: IF-MIB::ifMtu for interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifMtu']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]},
            ],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
        {
            "uuid": u4("proto:mac"),
            "name": "Interface {#IFNAME}: MAC address",
            "type": "DEPENDENT",
            "key": "airmax.net.if.mac[{#IFNAME}]",
            "history": "{$AIRMAX.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: IF-MIB::ifPhysAddress hardware address of interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifPhysAddress']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]},
            ],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
    ]

    for key_sfx, name_lbl, oid_key, units, mult, trig in [
        ("in", "Bits received", "ifInOctets", "bps", "8", None),
        ("out", "Bits sent", "ifOutOctets", "bps", "8", None),
        ("in.ucast", "Unicast packets in /s", "ifInUcastPkts", "pps", None, None),
        ("out.ucast", "Unicast packets out /s", "ifOutUcastPkts", "pps", None, None),
        ("in.discards", "Inbound discards /s", "ifInDiscards", "pps", None, None),
        ("out.discards", "Outbound discards /s", "ifOutDiscards", "pps", None, None),
        ("in.errors", "Inbound errors /s", "ifInErrors", "pps", None, {
            "uuid": u4("trigproto:in_errors"),
            "expression": f"min(/{T}/airmax.net.if.in.errors[{{#IFNAME}}],5m)>{{$AIRMAX.IF.ERRORS.WARN}}",
            "name": "Ubiquiti airMAX: Interface {#IFNAME}: High inbound error rate",
            "opdata": "Errors: {ITEM.LASTVALUE1}",
            "priority": "WARNING",
            "description": "Inbound packet errors exceeded {$AIRMAX.IF.ERRORS.WARN}/s for 5 minutes on {#IFNAME}.",
            "tags": [{"tag": "scope", "value": "error"}],
        }),
        ("out.errors", "Outbound errors /s", "ifOutErrors", "pps", None, {
            "uuid": u4("trigproto:out_errors"),
            "expression": f"min(/{T}/airmax.net.if.out.errors[{{#IFNAME}}],5m)>{{$AIRMAX.IF.ERRORS.WARN}}",
            "name": "Ubiquiti airMAX: Interface {#IFNAME}: High outbound error rate",
            "opdata": "Errors: {ITEM.LASTVALUE1}",
            "priority": "WARNING",
            "description": "Outbound packet errors exceeded {$AIRMAX.IF.ERRORS.WARN}/s for 5 minutes on {#IFNAME}.",
            "tags": [{"tag": "scope", "value": "error"}],
        }),
    ]:
        prep = [
            {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS[oid_key]}.{{#SNMPINDEX}}", "0"]},
            {"type": "CHANGE_PER_SECOND", "parameters": [""]},
        ]
        if mult:
            prep.append({"type": "MULTIPLIER", "parameters": [mult]})
        proto: dict = {
            "uuid": u4(f"proto:{key_sfx}"),
            "name": f"Interface {{#IFNAME}}: {name_lbl}",
            "type": "DEPENDENT",
            "key": f"airmax.net.if.{key_sfx}[{{#IFNAME}}]",
            "history": "{$AIRMAX.HISTORY.FAST}",
            "trends": "{$AIRMAX.TRENDS}",
            "units": units,
            "description": f"MIB: IF-MIB::{oid_key} rate for interface {{#IFNAME}}.",
            "preprocessing": prep,
            "master_item": {"key": "airmax.net.if.stats.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        }
        if trig:
            proto["trigger_prototypes"] = [trig]
        if_protos.append(proto)

    lld = [
        {
            "uuid": u4("lld:stations"),
            "name": "Associated wireless stations discovery (UBNT-AirMAX-MIB)",
            "type": "DEPENDENT",
            "key": "airmax.sta.discovery",
            "lifetime": "7d",
            "enabled_lifetime": "0",
            "description": "Discovers connected airMAX peer stations from UBNT-AirMAX-MIB::ubntStaTable.",
            "item_prototypes": sta_protos,
            "graph_prototypes": [
                {
                    "uuid": u4("graphproto:sta_traffic"),
                    "name": "Station {#STA.NAME} ({#STA.IP}): Radio traffic (Counter64)",
                    "graph_items": [
                        {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.sta.rx_bps[{#SNMPINDEX}]"}},
                        {"sortorder": "1", "drawtype": "GRADIENT_LINE", "color": "2774A4", "item": {"host": T, "key": "airmax.sta.tx_bps[{#SNMPINDEX}]"}},
                    ],
                },
                {
                    "uuid": u4("graphproto:sta_capacity"),
                    "name": "Station {#STA.NAME} ({#STA.IP}): Link capacity & modulation rate",
                    "graph_items": [
                        {"sortorder": "0", "color": "1A7C11", "item": {"host": T, "key": "airmax.sta.tx_capacity[{#SNMPINDEX}]"}},
                        {"sortorder": "1", "color": "2774A4", "item": {"host": T, "key": "airmax.sta.rx_capacity[{#SNMPINDEX}]"}},
                        {"sortorder": "2", "color": "F63100", "item": {"host": T, "key": "airmax.sta.tx_rate[{#SNMPINDEX}]"}},
                        {"sortorder": "3", "color": "A54F10", "item": {"host": T, "key": "airmax.sta.rx_rate[{#SNMPINDEX}]"}},
                    ],
                },
                {
                    "uuid": u4("graphproto:sta_signal"),
                    "name": "Station {#STA.NAME} ({#STA.IP}): Signal, noise floor & CINR",
                    "graph_items": [
                        {"sortorder": "0", "color": "1A7C11", "item": {"host": T, "key": "airmax.sta.signal[{#SNMPINDEX}]"}},
                        {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": "airmax.sta.noise[{#SNMPINDEX}]"}},
                        {"sortorder": "2", "color": "2774A4", "item": {"host": T, "key": "airmax.sta.cinr[{#SNMPINDEX}]"}},
                    ],
                },
                {
                    "uuid": u4("graphproto:sta_airtime"),
                    "name": "Station {#STA.NAME} ({#STA.IP}): TX / RX airtime",
                    "graph_items": [
                        {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "2774A4", "item": {"host": T, "key": "airmax.sta.tx_airtime[{#SNMPINDEX}]"}},
                        {"sortorder": "1", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.sta.rx_airtime[{#SNMPINDEX}]"}},
                    ],
                },
            ],
            "master_item": {"key": "airmax.radio.slow.walk"},
            "preprocessing": [
                {
                    "type": "SNMP_WALK_TO_JSON",
                    "parameters": [
                        "{#STA.NAME}", OIDS["ubntStaName"], "0",
                        "{#STA.IP}", OIDS["ubntStaLastIp"], "0",
                    ],
                },
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["1h"]},
            ],
        },
        {
            "uuid": u4("lld:interfaces"),
            "name": "Network interfaces discovery (IF-MIB)",
            "type": "DEPENDENT",
            "key": "airmax.net.if.discovery",
            "filter": {
                "evaltype": "AND",
                "conditions": [
                    {"macro": "{#IFNAME}", "value": "{$AIRMAX.IF.MATCHES}"},
                    {"macro": "{#IFNAME}", "value": "{$AIRMAX.IF.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX"},
                ],
            },
            "lifetime": "7d",
            "enabled_lifetime": "0",
            "description": "Discovers network and wireless interfaces exposed via IF-MIB::ifTable (eth0, ath0, br0, wifi0, wifi1).",
            "item_prototypes": if_protos,
            "graph_prototypes": [{
                "uuid": u4("graphproto:traffic"),
                "name": "Interface {#IFNAME}: Network traffic",
                "graph_items": [
                    {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.net.if.in[{#IFNAME}]"}},
                    {"sortorder": "1", "drawtype": "GRADIENT_LINE", "color": "2774A4", "item": {"host": T, "key": "airmax.net.if.out[{#IFNAME}]"}},
                ],
            }],
            "master_item": {"key": "airmax.net.if.config.walk"},
            "preprocessing": [
                {
                    "type": "SNMP_WALK_TO_JSON",
                    "parameters": [
                        "{#IFNAME}", OIDS["ifDescr"], "0",
                        "{#IFTYPE}", OIDS["ifType"], "0",
                        "{#IFADMINSTATUS}", OIDS["ifAdminStatus"], "0",
                        "{#IFOPERSTATUS}", OIDS["ifOperStatus"], "0",
                    ],
                },
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["1h"]},
            ],
        },
    ]

    graphs = [
        {
            "uuid": u4("graph:signal_noise"),
            "name": "Ubiquiti airMAX: Wireless signal, noise floor & SNR",
            "graph_items": [
                {"sortorder": "0", "color": "1A7C11", "item": {"host": T, "key": "airmax.wl.signal"}},
                {"sortorder": "1", "color": "F63100", "item": {"host": T, "key": "airmax.wl.noise_floor"}},
                {"sortorder": "2", "color": "2774A4", "item": {"host": T, "key": "airmax.wl.snr"}},
            ],
        },
        {
            "uuid": u4("graph:chains_rssi"),
            "name": "Ubiquiti airMAX: Per-chain RSSI (Chain 0 / Chain 1)",
            "graph_items": [
                {"sortorder": "0", "color": "1A7C11", "item": {"host": T, "key": "airmax.radio.rssi.chain0"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": T, "key": "airmax.radio.rssi.chain1"}},
                {"sortorder": "2", "color": "A54F10", "item": {"host": T, "key": "airmax.wl.rssi"}},
            ],
        },
        {
            "uuid": u4("graph:wireless_rates"),
            "name": "Ubiquiti airMAX: Wireless TX / RX modulation rates",
            "graph_items": [
                {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.wl.tx_rate"}},
                {"sortorder": "1", "drawtype": "GRADIENT_LINE", "color": "2774A4", "item": {"host": T, "key": "airmax.wl.rx_rate"}},
            ],
        },
        {
            "uuid": u4("graph:cpu"),
            "name": "Ubiquiti airMAX: CPU utilization & load averages",
            "graph_items": [
                {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.cpu.util"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": T, "key": "airmax.cpu.load.1m"}},
                {"sortorder": "2", "color": "F63100", "item": {"host": T, "key": "airmax.cpu.load.5m"}},
                {"sortorder": "3", "color": "A54F10", "item": {"host": T, "key": "airmax.cpu.load.15m"}},
            ],
        },
        {
            "uuid": u4("graph:memory"),
            "name": "Ubiquiti airMAX: Memory usage",
            "graph_items": [
                {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "airmax.memory.free"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": T, "key": "airmax.memory.buffers"}},
                {"sortorder": "2", "color": "A54F10", "item": {"host": T, "key": "airmax.memory.cached"}},
                {"sortorder": "3", "color": "F63100", "item": {"host": T, "key": "airmax.memory.total"}},
            ],
        },
    ]

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
            "templates": [{
                "uuid": u4("template"),
                "template": TEMPLATE,
                "name": TEMPLATE,
                "description": (
                    "SNMPv1 template for Ubiquiti airMAX AC devices running airOS 8 (e.g. LiteBeam 5AC, NanoBeam 5AC, PowerBeam 5AC). "
                    "Collects strictly verified OIDs from SNMPv2-MIB, FROGFOOT-RESOURCES-MIB (CPU/memory), UBNT-AirMAX-MIB "
                    "(radio frequency/power/mode, per-chain RSSI, signal/noise/SNR, TX/RX rates, associated station LLD with 64-bit byte counters, "
                    "capacity, airtime and CINR) and IF-MIB ifTable."
                ),
                "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                "groups": [{"name": GROUP}],
                "items": items,
                "discovery_rules": lld,
                "tags": [
                    {"tag": "class", "value": "network"},
                    {"tag": "target", "value": "ubiquiti"},
                    {"tag": "target", "value": "airmax-ac"},
                ],
                "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                "valuemaps": [
                    {"uuid": u4("vm:ifAdminStatus"), "name": "IF-MIB::ifAdminStatus", "mappings": [{"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"}]},
                    {"uuid": u4("vm:ifOperStatus"), "name": "IF-MIB::ifOperStatus", "mappings": [{"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"}, {"value": "4", "newvalue": "unknown"}, {"value": "5", "newvalue": "dormant"}, {"value": "6", "newvalue": "notPresent"}, {"value": "7", "newvalue": "lowerLayerDown"}]},
                    {"uuid": u4("vm:serviceState"), "name": "Service state", "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Up"}]},
                    {"uuid": u4("vm:available"), "name": "zabbix.host.available", "mappings": [{"value": "0", "newvalue": "not available"}, {"value": "1", "newvalue": "available"}, {"value": "2", "newvalue": "unknown"}]},
                    {"uuid": u4("vm:truthValue"), "name": "SNMPv2-TC::TruthValue", "mappings": [{"value": "1", "newvalue": "true"}, {"value": "2", "newvalue": "false"}]},
                    {"uuid": u4("vm:radioMode"), "name": "UBNT::ubntRadioMode", "mappings": [{"value": "1", "newvalue": "sta"}, {"value": "2", "newvalue": "ap"}, {"value": "3", "newvalue": "aprepeater"}, {"value": "4", "newvalue": "apwds"}]},
                    {"uuid": u4("vm:netrole"), "name": "UBNT::ubntHostNetrole", "mappings": [{"value": "0", "newvalue": "unknown"}, {"value": "1", "newvalue": "bridge"}, {"value": "2", "newvalue": "router"}, {"value": "3", "newvalue": "soho"}]},
                ],
            }],
            "graphs": graphs,
        }
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="Exit 1 if output YAML differs from generated template.")
    ap.add_argument("--macros-md", action="store_true", help="Print Markdown table of macros.")
    args = ap.parse_args()

    if args.macros_md:
        print("| Macro | Default | Description |\n| --- | --- | --- |")
        for m, v, d in MACROS:
            print(f"| `{m}` | `{v}` | {d} |")
        return 0

    rendered = yaml.safe_dump(build_template(), sort_keys=False, allow_unicode=True, width=120)
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != rendered:
            print(f"STALE: run {__file__} to regenerate {OUTPUT}", file=sys.stderr)
            return 1
        print(f"OK: {OUTPUT.name} is up to date")
        return 0

    OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
