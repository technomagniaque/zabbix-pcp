#!/usr/bin/env python3
"""Generate the "TP-Link EAP225-Outdoor by SNMP" Zabbix template (export format 7.0).

Deterministic UUIDv4 generation: running twice produces a byte-identical YAML file.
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
TEMPLATE = "TP-Link EAP225-Outdoor by SNMP"
T = TEMPLATE
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("e2250000-120b-4c80-9e54-6d7a00000001")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_tplink_eap225_outdoor_snmp.yaml"

OIDS = {
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysObjectID": "1.3.6.1.2.1.1.2.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "sysContact": "1.3.6.1.2.1.1.4.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
    "sysLocation": "1.3.6.1.2.1.1.6.0",
    "snmpEngineBoots": "1.3.6.1.6.3.10.2.1.2.0",
    "snmpEngineTime": "1.3.6.1.6.3.10.2.1.3.0",
    "eapClientCount": "1.3.6.1.4.1.11863.10.1.1.1.0",
    "eapExtraCount": "1.3.6.1.4.1.11863.10.1.2.1.0",
    "ifDescr": "1.3.6.1.2.1.2.2.1.2",
    "ifType": "1.3.6.1.2.1.2.2.1.3",
    "ifMtu": "1.3.6.1.2.1.2.2.1.4",
    "ifSpeed": "1.3.6.1.2.1.2.2.1.5",
    "ifPhysAddress": "1.3.6.1.2.1.2.2.1.6",
    "ifAdminStatus": "1.3.6.1.2.1.2.2.1.7",
    "ifOperStatus": "1.3.6.1.2.1.2.2.1.8",
    "ifInOctets": "1.3.6.1.2.1.2.2.1.10",
    "ifInUcastPkts": "1.3.6.1.2.1.2.2.1.11",
    "ifInNUcastPkts": "1.3.6.1.2.1.2.2.1.12",
    "ifInDiscards": "1.3.6.1.2.1.2.2.1.13",
    "ifInErrors": "1.3.6.1.2.1.2.2.1.14",
    "ifOutOctets": "1.3.6.1.2.1.2.2.1.16",
    "ifOutUcastPkts": "1.3.6.1.2.1.2.2.1.17",
    "ifOutNUcastPkts": "1.3.6.1.2.1.2.2.1.18",
    "ifOutDiscards": "1.3.6.1.2.1.2.2.1.19",
    "ifOutErrors": "1.3.6.1.2.1.2.2.1.20",
    "ipInReceives": "1.3.6.1.2.1.4.3.0",
    "ipInHdrErrors": "1.3.6.1.2.1.4.4.0",
    "ipInDiscards": "1.3.6.1.2.1.4.8.0",
    "ipOutRequests": "1.3.6.1.2.1.4.10.0",
    "tcpCurrEstab": "1.3.6.1.2.1.6.9.0",
    "tcpInSegs": "1.3.6.1.2.1.6.10.0",
    "tcpOutSegs": "1.3.6.1.2.1.6.11.0",
    "tcpRetransSegs": "1.3.6.1.2.1.6.12.0",
    "udpInDatagrams": "1.3.6.1.2.1.7.1.0",
    "udpInErrors": "1.3.6.1.2.1.7.3.0",
    "udpOutDatagrams": "1.3.6.1.2.1.7.4.0",
}

MACROS = [
    ("{$EAP225.HISTORY.FAST}", "60d", "History retention period for 1s fast network/protocol counters."),
    ("{$EAP225.HISTORY.SLOW}", "60d", "History retention period for 30s status, metadata and ICMP items."),
    ("{$EAP225.ICMP.LOSS.WARN}", "20", "Warning threshold for ICMP packet loss percentage."),
    ("{$EAP225.ICMP.RESPONSE.TIME.WARN}", "0.15", "Warning threshold for ICMP response time in seconds."),
    ("{$EAP225.IF.ERRORS.WARN}", "2", "Warning threshold (errors/s over 5m) for interface error triggers."),
    ("{$EAP225.IF.MATCHES}", "^.*$", "Regex of interface names to include in IF-MIB discovery."),
    ("{$EAP225.IF.NOT_MATCHES}", "^(lo|sit0)$", "Regex of loopback/tunnel interface names excluded by default."),
    ("{$EAP225.IFCONTROL}", "1", "Enable Link down trigger on discovered interfaces (1=enabled, 0=disabled)."),
    ("{$EAP225.INTERVAL.FAST}", "1s", "Polling interval for interface and IP/TCP/UDP counters (prevents 32-bit wrap at 1 Gbps)."),
    ("{$EAP225.INTERVAL.SLOW}", "30s", "Polling interval for system metadata, wireless client count and interface status."),
    ("{$EAP225.SNMP.TIMEOUT}", "5m", "Evaluation window for the SNMP availability trigger."),
    ("{$EAP225.TRENDS}", "1095d", "Trends retention period for numeric metrics."),
]


def u4(name: str) -> str:
    b = bytearray(uuid.uuid5(UUID_NAMESPACE, name).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def dep_counter(key: str, name: str, oid_key: str, master: str, desc: str, units: str = "pps", mult: str | None = None, triggers: list[dict] | None = None) -> dict:
    prep = [
        {"type": "SNMP_WALK_VALUE", "parameters": [OIDS[oid_key], "0"]},
        {"type": "CHANGE_PER_SECOND", "parameters": [""]},
    ]
    if mult:
        prep.append({"type": "MULTIPLIER", "parameters": [mult]})
    item: dict = {
        "uuid": u4(f"item:{key}"),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "history": "{$EAP225.HISTORY.FAST}",
        "trends": "{$EAP225.TRENDS}",
        "units": units,
        "description": desc,
        "preprocessing": prep,
        "master_item": {"key": master},
        "tags": [{"tag": "component", "value": "network"}],
    }
    if triggers:
        item["triggers"] = triggers
    return item


def build_template() -> dict:
    items = [
        {
            "uuid": u4("item:sysDescr"),
            "name": "System description",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysDescr']}]",
            "key": "eap.system.descr",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysDescr. Kernel and firmware banner of the EAP225-Outdoor.",
            "inventory_link": "OS",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:sysdescr"),
                "expression": f"change(/{T}/eap.system.descr)=1 and length(last(/{T}/eap.system.descr))>0",
                "name": "TP-Link EAP225: System description / firmware has changed",
                "event_name": "TP-Link EAP225: System description changed ({ITEM.VALUE})",
                "opdata": "Banner: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The EAP225 sysDescr changed, typically after a firmware upgrade. Acknowledge to close manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysObjectID"),
            "name": "System object ID",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysObjectID']}]",
            "key": "eap.system.objectid",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysObjectID. TP-Link EAP enterprise hardware identifier.",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:sysUpTime"),
            "name": "System uptime",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysUpTime']}]",
            "key": "eap.system.uptime",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "units": "uptime",
            "description": "MIB: SNMPv2-MIB::sysUpTime (centiseconds multiplied by 0.01 to seconds).",
            "preprocessing": [{"type": "MULTIPLIER", "parameters": ["0.01"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:uptime"),
                "expression": f"last(/{T}/eap.system.uptime)<10m",
                "name": "TP-Link EAP225: Device has been restarted",
                "opdata": "Uptime: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "Access point uptime is under 10 minutes, indicating a recent reboot or power interruption.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysContact"),
            "name": "System contact",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysContact']}]",
            "key": "eap.system.contact",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysContact. Contact configured on the access point.",
            "inventory_link": "CONTACT",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:sysName"),
            "name": "System name",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysName']}]",
            "key": "eap.system.name",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysName. Administratively assigned host name.",
            "inventory_link": "NAME",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]}],
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:sysname"),
                "expression": f"change(/{T}/eap.system.name)=1 and length(last(/{T}/eap.system.name))>0",
                "name": "TP-Link EAP225: System name has changed",
                "event_name": "TP-Link EAP225: System name changed ({ITEM.VALUE})",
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
            "key": "eap.system.location",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "value_type": "CHAR",
            "description": "MIB: SNMPv2-MIB::sysLocation. Configured physical location.",
            "inventory_link": "LOCATION",
            "preprocessing": [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:snmpEngineTime"),
            "name": "SNMP engine time",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['snmpEngineTime']}]",
            "key": "eap.snmp.engine_time",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "units": "uptime",
            "description": "MIB: SNMP-FRAMEWORK-MIB::snmpEngineTime. Seconds since SNMP engine initialized.",
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:snmpEngineBoots"),
            "name": "SNMP engine boots",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['snmpEngineBoots']}]",
            "key": "eap.snmp.engine_boots",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "description": "MIB: SNMP-FRAMEWORK-MIB::snmpEngineBoots. Count of SNMP engine re-initializations.",
            "tags": [{"tag": "component", "value": "system"}],
        },
        {
            "uuid": u4("item:wifiClients"),
            "name": "Wi-Fi connected clients count",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['eapClientCount']}]",
            "key": "eap.wifi.clients.count",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "units": "clients",
            "description": "TP-Link EAP enterprise OID 1.3.6.1.4.1.11863.10.1.1.1.0: total associated wireless stations.",
            "tags": [{"tag": "component", "value": "wireless"}],
        },
        {
            "uuid": u4("item:wifiExtra"),
            "name": "Wi-Fi secondary status counter",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['eapExtraCount']}]",
            "key": "eap.wifi.extra.count",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "description": "TP-Link EAP enterprise OID 1.3.6.1.4.1.11863.10.1.2.1.0 exposed by EAP225 firmware.",
            "tags": [{"tag": "component", "value": "wireless"}],
        },
        {
            "uuid": u4("item:icmpping"),
            "name": "ICMP ping",
            "type": "SIMPLE",
            "key": "icmpping",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "description": "ICMP reachability probe to the access point management IP.",
            "valuemap": {"name": "Service state"},
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmpping"),
                "expression": f"max(/{T}/icmpping,#3)=0",
                "name": "TP-Link EAP225: Unavailable by ICMP ping",
                "opdata": "Ping state: {ITEM.LASTVALUE1}",
                "priority": "HIGH",
                "description": "The access point did not respond to 3 consecutive ICMP probes. Check PoE/link and switch port.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("item:icmppingloss"),
            "name": "ICMP loss",
            "type": "SIMPLE",
            "key": "icmppingloss",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "value_type": "FLOAT",
            "units": "%",
            "description": "Percentage of lost ICMP packets.",
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmploss"),
                "expression": f"min(/{T}/icmppingloss,5m)>{{$EAP225.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100",
                "name": "TP-Link EAP225: High ICMP ping loss",
                "opdata": "Loss: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "ICMP packet loss exceeded {$EAP225.ICMP.LOSS.WARN}% over 5 minutes.",
                "dependencies": [{"name": "TP-Link EAP225: Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("item:icmppingsec"),
            "name": "ICMP response time",
            "type": "SIMPLE",
            "key": "icmppingsec",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "{$EAP225.TRENDS}",
            "value_type": "FLOAT",
            "units": "s",
            "description": "Average ICMP round-trip latency.",
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:icmpsec"),
                "expression": f"avg(/{T}/icmppingsec,5m)>{{$EAP225.ICMP.RESPONSE.TIME.WARN}}",
                "name": "TP-Link EAP225: High ICMP ping response time",
                "opdata": "Latency: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "Average ICMP latency exceeded {$EAP225.ICMP.RESPONSE.TIME.WARN}s over 5 minutes.",
                "dependencies": [{"name": "TP-Link EAP225: High ICMP ping loss", "expression": f"min(/{T}/icmppingloss,5m)>{{$EAP225.ICMP.LOSS.WARN}} and min(/{T}/icmppingloss,5m)<100"}],
                "tags": [{"tag": "scope", "value": "performance"}],
            }],
        },
        {
            "uuid": u4("item:snmp_available"),
            "name": "SNMP agent availability",
            "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "description": "Availability of the SNMP agent on the access point (0=not available, 1=available, 2=unknown).",
            "valuemap": {"name": "zabbix.host.available"},
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:snmp_available"),
                "expression": f"max(/{T}/zabbix[host,snmp,available],{{$EAP225.SNMP.TIMEOUT}})=0",
                "name": "TP-Link EAP225: No SNMP data collection",
                "opdata": "Current state: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "SNMP polling to EAP225 failed for {$EAP225.SNMP.TIMEOUT}. Verify SNMPv2 community and connectivity.",
                "dependencies": [{"name": "TP-Link EAP225: Unavailable by ICMP ping", "expression": f"max(/{T}/icmpping,#3)=0"}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("item:ifConfigWalk"),
            "name": "Interfaces config and discovery walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in ("ifDescr", "ifType", "ifMtu", "ifSpeed", "ifPhysAddress", "ifAdminStatus", "ifOperStatus")) + "]",
            "key": "eap.net.if.config.walk",
            "delay": "{$EAP225.INTERVAL.SLOW}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master bulk walk for IF-MIB interface descriptors, MTU, speed, MAC and admin/oper states.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:ifStatsWalk"),
            "name": "Interfaces counters walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in ("ifInOctets", "ifInUcastPkts", "ifInNUcastPkts", "ifInDiscards", "ifInErrors", "ifOutOctets", "ifOutUcastPkts", "ifOutNUcastPkts", "ifOutDiscards", "ifOutErrors")) + "]",
            "key": "eap.net.if.stats.walk",
            "delay": "{$EAP225.INTERVAL.FAST}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master bulk walk at 1s for 32-bit IF-MIB byte, packet, discard and error counters (safe against wrap at 1 Gbps).",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:protoWalk"),
            "name": "IP / TCP / UDP counters walk",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(OIDS[k] for k in ("ipInReceives", "ipInHdrErrors", "ipInDiscards", "ipOutRequests", "tcpCurrEstab", "tcpInSegs", "tcpOutSegs", "tcpRetransSegs", "udpInDatagrams", "udpInErrors", "udpOutDatagrams")) + "]",
            "key": "eap.net.proto.walk",
            "delay": "{$EAP225.INTERVAL.FAST}",
            "history": "0",
            "trends": "0",
            "value_type": "TEXT",
            "description": "Master bulk walk for MIB-II IP, TCP and UDP scalar counters.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        dep_counter("eap.ip.in_receives", "IP packets received /s", "ipInReceives", "eap.net.proto.walk", "MIB: IP-MIB::ipInReceives rate per second."),
        dep_counter("eap.ip.out_requests", "IP packets sent /s", "ipOutRequests", "eap.net.proto.walk", "MIB: IP-MIB::ipOutRequests rate per second."),
        dep_counter("eap.ip.in_hdr_errors", "IP header errors /s", "ipInHdrErrors", "eap.net.proto.walk", "MIB: IP-MIB::ipInHdrErrors rate per second."),
        dep_counter("eap.ip.in_discards", "IP input discards /s", "ipInDiscards", "eap.net.proto.walk", "MIB: IP-MIB::ipInDiscards rate per second."),
        {
            "uuid": u4("item:eap.tcp.curr_estab"),
            "name": "TCP established connections",
            "type": "DEPENDENT",
            "key": "eap.tcp.curr_estab",
            "history": "{$EAP225.HISTORY.FAST}",
            "trends": "{$EAP225.TRENDS}",
            "description": "MIB: TCP-MIB::tcpCurrEstab. Current TCP connections in ESTABLISHED/CLOSE-WAIT state.",
            "preprocessing": [{"type": "SNMP_WALK_VALUE", "parameters": [OIDS["tcpCurrEstab"], "0"]}],
            "master_item": {"key": "eap.net.proto.walk"},
            "tags": [{"tag": "component", "value": "network"}],
        },
        dep_counter("eap.tcp.in_segs", "TCP segments in /s", "tcpInSegs", "eap.net.proto.walk", "MIB: TCP-MIB::tcpInSegs rate per second."),
        dep_counter("eap.tcp.out_segs", "TCP segments out /s", "tcpOutSegs", "eap.net.proto.walk", "MIB: TCP-MIB::tcpOutSegs rate per second."),
        dep_counter("eap.tcp.retrans_segs", "TCP retransmitted segments /s", "tcpRetransSegs", "eap.net.proto.walk", "MIB: TCP-MIB::tcpRetransSegs rate per second."),
        dep_counter("eap.udp.in_datagrams", "UDP datagrams in /s", "udpInDatagrams", "eap.net.proto.walk", "MIB: UDP-MIB::udpInDatagrams rate per second."),
        dep_counter("eap.udp.out_datagrams", "UDP datagrams out /s", "udpOutDatagrams", "eap.net.proto.walk", "MIB: UDP-MIB::udpOutDatagrams rate per second."),
        dep_counter("eap.udp.in_errors", "UDP input errors /s", "udpInErrors", "eap.net.proto.walk", "MIB: UDP-MIB::udpInErrors rate per second."),
    ]

    if_protos = [
        {
            "uuid": u4("proto:status"),
            "name": "Interface {#IFNAME}: Operational status",
            "type": "DEPENDENT",
            "key": "eap.net.if.status[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "description": "MIB: IF-MIB::ifOperStatus for interface {#IFNAME}.",
            "valuemap": {"name": "IF-MIB::ifOperStatus"},
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifOperStatus']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
            "trigger_prototypes": [{
                "uuid": u4("trigproto:linkdown"),
                "expression": f"{{$EAP225.IFCONTROL:\"{{#IFNAME}}\"}}=1 and last(/{T}/eap.net.if.status[{{#IFNAME}}])=2",
                "recovery_mode": "RECOVERY_EXPRESSION",
                "recovery_expression": f"last(/{T}/eap.net.if.status[{{#IFNAME}}])<>2 or {{$EAP225.IFCONTROL:\"{{#IFNAME}}\"}}=0",
                "name": "TP-Link EAP225: Interface {#IFNAME}: Link down",
                "opdata": "State: {ITEM.LASTVALUE1}",
                "priority": "AVERAGE",
                "description": "Operational link state for {#IFNAME} is down (2). Check Ethernet/radio interface or mute with {$EAP225.IFCONTROL:\"{#IFNAME}\"}=0.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": u4("proto:admin"),
            "name": "Interface {#IFNAME}: Admin status",
            "type": "DEPENDENT",
            "key": "eap.net.if.admin[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "description": "MIB: IF-MIB::ifAdminStatus for interface {#IFNAME}.",
            "valuemap": {"name": "IF-MIB::ifAdminStatus"},
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifAdminStatus']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
        {
            "uuid": u4("proto:speed"),
            "name": "Interface {#IFNAME}: Speed",
            "type": "DEPENDENT",
            "key": "eap.net.if.speed[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "units": "bps",
            "description": "MIB: IF-MIB::ifSpeed for interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifSpeed']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
            "trigger_prototypes": [{
                "uuid": u4("trigproto:speed"),
                "expression": f"change(/{T}/eap.net.if.speed[{{#IFNAME}}])<0 and last(/{T}/eap.net.if.speed[{{#IFNAME}}])>0 and last(/{T}/eap.net.if.status[{{#IFNAME}}])=1",
                "name": "TP-Link EAP225: Interface {#IFNAME}: Ethernet speed degraded",
                "opdata": "Speed: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "Interface link speed negotiated lower than before while operational status is up. Check cable/PoE injector/switch port.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "performance"}],
            }],
        },
        {
            "uuid": u4("proto:mtu"),
            "name": "Interface {#IFNAME}: MTU",
            "type": "DEPENDENT",
            "key": "eap.net.if.mtu[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "units": "B",
            "description": "MIB: IF-MIB::ifMtu for interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifMtu']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
        {
            "uuid": u4("proto:type"),
            "name": "Interface {#IFNAME}: Type",
            "type": "DEPENDENT",
            "key": "eap.net.if.type[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "description": "MIB: IF-MIB::ifType IANA interface type code for {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifType']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
        {
            "uuid": u4("proto:mac"),
            "name": "Interface {#IFNAME}: MAC address",
            "type": "DEPENDENT",
            "key": "eap.net.if.mac[{#IFNAME}]",
            "history": "{$EAP225.HISTORY.SLOW}",
            "trends": "0",
            "value_type": "CHAR",
            "description": "MIB: IF-MIB::ifPhysAddress hardware address of interface {#IFNAME}.",
            "preprocessing": [
                {"type": "SNMP_WALK_VALUE", "parameters": [f"{OIDS['ifPhysAddress']}.{{#SNMPINDEX}}", "0"]},
                {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["12h"]},
            ],
            "master_item": {"key": "eap.net.if.config.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        },
    ]

    for key_sfx, name_lbl, oid_key, units, mult, trig in [
        ("in", "Bits received", "ifInOctets", "bps", "8", None),
        ("out", "Bits sent", "ifOutOctets", "bps", "8", None),
        ("in.ucast", "Unicast packets in /s", "ifInUcastPkts", "pps", None, None),
        ("out.ucast", "Unicast packets out /s", "ifOutUcastPkts", "pps", None, None),
        ("in.nucast", "Non-unicast packets in /s", "ifInNUcastPkts", "pps", None, None),
        ("out.nucast", "Non-unicast packets out /s", "ifOutNUcastPkts", "pps", None, None),
        ("in.discards", "Inbound discards /s", "ifInDiscards", "pps", None, None),
        ("out.discards", "Outbound discards /s", "ifOutDiscards", "pps", None, None),
        ("in.errors", "Inbound errors /s", "ifInErrors", "pps", None, {
            "uuid": u4("trigproto:in_errors"),
            "expression": f"min(/{T}/eap.net.if.in.errors[{{#IFNAME}}],5m)>{{$EAP225.IF.ERRORS.WARN}}",
            "name": "TP-Link EAP225: Interface {#IFNAME}: High inbound error rate",
            "opdata": "Errors: {ITEM.LASTVALUE1}",
            "priority": "WARNING",
            "description": "Inbound packet errors exceeded {$EAP225.IF.ERRORS.WARN}/s for 5 minutes on {#IFNAME}.",
            "tags": [{"tag": "scope", "value": "error"}],
        }),
        ("out.errors", "Outbound errors /s", "ifOutErrors", "pps", None, {
            "uuid": u4("trigproto:out_errors"),
            "expression": f"min(/{T}/eap.net.if.out.errors[{{#IFNAME}}],5m)>{{$EAP225.IF.ERRORS.WARN}}",
            "name": "TP-Link EAP225: Interface {#IFNAME}: High outbound error rate",
            "opdata": "Errors: {ITEM.LASTVALUE1}",
            "priority": "WARNING",
            "description": "Outbound packet errors exceeded {$EAP225.IF.ERRORS.WARN}/s for 5 minutes on {#IFNAME}.",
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
            "key": f"eap.net.if.{key_sfx}[{{#IFNAME}}]",
            "history": "{$EAP225.HISTORY.FAST}",
            "trends": "{$EAP225.TRENDS}",
            "units": units,
            "description": f"MIB: IF-MIB::{oid_key} rate for interface {{#IFNAME}}.",
            "preprocessing": prep,
            "master_item": {"key": "eap.net.if.stats.walk"},
            "tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#IFNAME}"}],
        }
        if trig:
            proto["trigger_prototypes"] = [trig]
        if_protos.append(proto)

    lld = [{
        "uuid": u4("lld:interfaces"),
        "name": "Network interfaces discovery (IF-MIB)",
        "type": "DEPENDENT",
        "key": "eap.net.if.discovery",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": "{#IFNAME}", "value": "{$EAP225.IF.MATCHES}"},
                {"macro": "{#IFNAME}", "value": "{$EAP225.IF.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX"},
            ],
        },
        "lifetime": "7d",
        "enabled_lifetime": "0",
        "description": "Discovers network and wireless interfaces exposed via IF-MIB::ifTable (eth0, br0, wifi0, wifi1, ath0, ath10).",
        "item_prototypes": if_protos,
        "graph_prototypes": [{
            "uuid": u4("graphproto:traffic"),
            "name": "Interface {#IFNAME}: Network traffic",
            "graph_items": [
                {"sortorder": "0", "drawtype": "GRADIENT_LINE", "color": "1A7C11", "item": {"host": T, "key": "eap.net.if.in[{#IFNAME}]"}},
                {"sortorder": "1", "drawtype": "GRADIENT_LINE", "color": "2774A4", "item": {"host": T, "key": "eap.net.if.out[{#IFNAME}]"}},
            ],
        }],
        "master_item": {"key": "eap.net.if.config.walk"},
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
    }]

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
            "templates": [{
                "uuid": u4("template"),
                "template": TEMPLATE,
                "name": TEMPLATE,
                "description": (
                    "Custom SNMP template for TP-Link EAP225-Outdoor using strictly the real OIDs exposed by firmware "
                    "5.2.3 (SNMPv2-MIB, TP-Link EAP 1.3.6.1.4.1.11863.10.*, IP/TCP/UDP counters, IF-MIB ifTable) "
                    "via bulk walks at 1s/30s."
                ),
                "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                "groups": [{"name": GROUP}],
                "items": items,
                "discovery_rules": lld,
                "tags": [
                    {"tag": "class", "value": "network"},
                    {"tag": "target", "value": "tp-link"},
                    {"tag": "target", "value": "eap225"},
                ],
                "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                "valuemaps": [
                    {"uuid": u4("vm:ifAdminStatus"), "name": "IF-MIB::ifAdminStatus", "mappings": [{"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"}]},
                    {"uuid": u4("vm:ifOperStatus"), "name": "IF-MIB::ifOperStatus", "mappings": [{"value": "1", "newvalue": "up"}, {"value": "2", "newvalue": "down"}, {"value": "3", "newvalue": "testing"}, {"value": "4", "newvalue": "unknown"}, {"value": "5", "newvalue": "dormant"}, {"value": "6", "newvalue": "notPresent"}, {"value": "7", "newvalue": "lowerLayerDown"}]},
                    {"uuid": u4("vm:serviceState"), "name": "Service state", "mappings": [{"value": "0", "newvalue": "Down"}, {"value": "1", "newvalue": "Up"}]},
                    {"uuid": u4("vm:available"), "name": "zabbix.host.available", "mappings": [{"value": "0", "newvalue": "not available"}, {"value": "1", "newvalue": "available"}, {"value": "2", "newvalue": "unknown"}]},
                ],
            }],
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
