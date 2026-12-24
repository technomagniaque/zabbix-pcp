#!/usr/bin/env python3
"""Generate the "Dell iDRAC6 by SNMP" Zabbix template (export format 7.0).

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
TEMPLATE_VERSION = "7.0-1"
TEMPLATE = "Dell iDRAC6 by SNMP"
T = TEMPLATE
GROUP = "Templates/Server hardware"
GROUP_UUID = "e960332b3f6c46a1956486d4f3f99fce"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("a41e7f9c-120b-4c80-9e54-6d7a00001001")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_dell_idrac6_snmp.yaml"

OIDS = {
    "drsProductName": ("1.3.6.1.4.1.674.10892.2.1.1.1.0", "Dell-RAC-MIB"),
    "drsProductShortName": ("1.3.6.1.4.1.674.10892.2.1.1.2.0", "Dell-RAC-MIB"),
    "drsProductVersion": ("1.3.6.1.4.1.674.10892.2.1.1.5.0", "Dell-RAC-MIB"),
    "drsProductURL": ("1.3.6.1.4.1.674.10892.2.1.1.7.0", "Dell-RAC-MIB"),
    "drsProductChassisServiceTag": ("1.3.6.1.4.1.674.10892.2.1.1.11.0", "Dell-RAC-MIB"),
    "drsGlobalSystemStatus": ("1.3.6.1.4.1.674.10892.2.2.1.0", "Dell-RAC-MIB"),
    "sysDescr": ("1.3.6.1.2.1.1.1.0", "SNMPv2-MIB"),
    "sysObjectID": ("1.3.6.1.2.1.1.2.0", "SNMPv2-MIB"),
    "sysUpTime": ("1.3.6.1.2.1.1.3.0", "SNMPv2-MIB"),
    "sysContact": ("1.3.6.1.2.1.1.4.0", "SNMPv2-MIB"),
    "sysName": ("1.3.6.1.2.1.1.5.0", "SNMPv2-MIB"),
    "sysLocation": ("1.3.6.1.2.1.1.6.0", "SNMPv2-MIB"),
    "snmpEngineTime": ("1.3.6.1.6.3.10.2.1.3.0", "SNMP-FRAMEWORK-MIB"),
}

MACROS = [
    ("{$DELL.SNMP.HEALTH.STATUS.CRIT}", "5", "Critical overall status code in Dell-RAC-MIB::drsGlobalSystemStatus."),
    ("{$DELL.SNMP.HEALTH.STATUS.DISASTER}", "6", "Non-recoverable overall status code in Dell-RAC-MIB::drsGlobalSystemStatus."),
    ("{$DELL.SNMP.HEALTH.STATUS.WARN}", "4", "Warning (non-critical) overall status code in Dell-RAC-MIB::drsGlobalSystemStatus."),
    ("{$DELL.SNMP.TIMEOUT}", "5m", "Evaluation window for the SNMP agent availability trigger."),
    ("{$IDRAC6.HISTORY.SLOW}", "60d", "History retention period for iDRAC6 scalar metrics."),
    ("{$IDRAC6.INTERVAL.SLOW}", "30s", "Polling interval for iDRAC6 scalar metrics."),
    ("{$IDRAC6.TRENDS}", "1095d", "Trends retention period for numeric iDRAC6 items."),
]


def u4(name: str) -> str:
    b = bytearray(uuid.uuid5(UUID_NAMESPACE, name).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def heartbeat(period: str = "6h") -> list[dict]:
    return [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}]


def scalar_str(
    key: str,
    name: str,
    oid: str,
    desc: str,
    inv: str | None = None,
    hb: str = "12h",
    triggers: list[dict] | None = None,
) -> dict:
    item: dict = {
        "uuid": u4(f"item:{key}"),
        "name": name,
        "type": "SNMP_AGENT",
        "snmp_oid": f"get[{oid}]",
        "key": key,
        "delay": "{$IDRAC6.INTERVAL.SLOW}",
        "history": "{$IDRAC6.HISTORY.SLOW}",
        "value_type": "CHAR",
        "description": desc,
        "preprocessing": heartbeat(hb),
        "tags": [{"tag": "component", "value": "system"}],
    }
    if inv:
        item["inventory_link"] = inv
    if triggers:
        item["triggers"] = triggers
    return item


def build_template() -> dict:
    items = [
        scalar_str(
            "dell.server.contact[sysContact]",
            "System contact details",
            OIDS["sysContact"][0],
            "MIB: SNMPv2-MIB::sysContact. Contact information configured on the iDRAC6 node.",
            inv="CONTACT",
        ),
        scalar_str(
            "dell.server.descr[sysDescr]",
            "System description",
            OIDS["sysDescr"][0],
            "MIB: SNMPv2-MIB::sysDescr. Full system description reported by iDRAC6.",
        ),
        scalar_str(
            "dell.server.hw.firmware[racFirmwareVersion]",
            "Firmware version",
            OIDS["drsProductVersion"][0],
            "MIB: Dell-RAC-MIB::drsProductVersion. Remote access controller firmware version (iDRAC6).",
            hb="6h",
            triggers=[{
                "uuid": u4("trigger:firmware_changed"),
                "expression": f"change(/{T}/dell.server.hw.firmware[racFirmwareVersion])=1 and length(last(/{T}/dell.server.hw.firmware[racFirmwareVersion]))>0",
                "name": "Dell iDRAC6: Firmware has changed",
                "event_name": "Dell iDRAC6: Firmware has changed (new version: {ITEM.VALUE})",
                "opdata": "Version: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The iDRAC6 firmware version changed since the previous poll. Acknowledge to close manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        ),
        scalar_str(
            "dell.server.hw.model[systemModelName]",
            "Hardware model name",
            OIDS["drsProductName"][0],
            "MIB: Dell-RAC-MIB::drsProductName. Product name reported by iDRAC6.",
            inv="MODEL",
            hb="6h",
        ),
        scalar_str(
            "dell.server.hw.short_name[drsProductShortName]",
            "Product short name",
            OIDS["drsProductShortName"][0],
            "MIB: Dell-RAC-MIB::drsProductShortName. Short product identifier (e.g. iDRAC6).",
        ),
        scalar_str(
            "dell.server.hw.serialnumber[systemServiceTag]",
            "Hardware serial number",
            OIDS["drsProductChassisServiceTag"][0],
            "MIB: Dell-RAC-MIB::drsProductChassisServiceTag. Dell chassis Service Tag reported by iDRAC6.",
            inv="SERIALNO_A",
            hb="6h",
            triggers=[{
                "uuid": u4("trigger:serial_changed"),
                "expression": f"change(/{T}/dell.server.hw.serialnumber[systemServiceTag])=1 and length(last(/{T}/dell.server.hw.serialnumber[systemServiceTag]))>0",
                "name": "Dell iDRAC6: Device has been replaced",
                "opdata": "Service Tag: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The chassis Service Tag changed. Confirm whether hardware was replaced and acknowledge manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        ),
        scalar_str(
            "dell.server.hw.url[drsProductURL]",
            "iDRAC6 web URL",
            OIDS["drsProductURL"][0],
            "MIB: Dell-RAC-MIB::drsProductURL. Management HTTPS URL configured on iDRAC6.",
        ),
        {
            "uuid": u4("item:snmpEngineTime"),
            "name": "Uptime (network)",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['snmpEngineTime'][0]}]",
            "key": "dell.server.net.uptime[snmpEngineTime]",
            "delay": "{$IDRAC6.INTERVAL.SLOW}",
            "history": "{$IDRAC6.HISTORY.SLOW}",
            "trends": "{$IDRAC6.TRENDS}",
            "units": "uptime",
            "description": "MIB: SNMP-FRAMEWORK-MIB::snmpEngineTime. Time since the SNMP engine started.",
            "tags": [{"tag": "component", "value": "system"}],
            "triggers": [{
                "uuid": u4("trigger:uptime_reset"),
                "expression": f"last(/{T}/dell.server.net.uptime[snmpEngineTime])<10m",
                "name": "Dell iDRAC6: Controller has been restarted",
                "opdata": "Uptime: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The iDRAC6 SNMP engine started less than 10 minutes ago: the controller has restarted. The server itself keeps running.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
        {
            "uuid": u4("item:sysUpTime"),
            "name": "Uptime (SNMP agent)",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['sysUpTime'][0]}]",
            "key": "dell.server.hw.uptime[sysUpTime]",
            "delay": "{$IDRAC6.INTERVAL.SLOW}",
            "history": "{$IDRAC6.HISTORY.SLOW}",
            "trends": "{$IDRAC6.TRENDS}",
            "units": "uptime",
            "description": "MIB: SNMPv2-MIB::sysUpTime (centiseconds multiplied by 0.01 to seconds). It follows the clock of the iDRAC6 and jumps when that clock is set, so no trigger reads it.",
            "preprocessing": [{"type": "MULTIPLIER", "parameters": ["0.01"]}],
            "tags": [{"tag": "component", "value": "system"}],
        },
        scalar_str(
            "dell.server.location[sysLocation]",
            "System location",
            OIDS["sysLocation"][0],
            "MIB: SNMPv2-MIB::sysLocation. Physical location configured on iDRAC6.",
            inv="LOCATION",
        ),
        scalar_str(
            "dell.server.name[sysName]",
            "System name",
            OIDS["sysName"][0],
            "MIB: SNMPv2-MIB::sysName. Administratively assigned host name.",
            inv="NAME",
            hb="6h",
            triggers=[{
                "uuid": u4("trigger:name_changed"),
                "expression": f"last(/{T}/dell.server.name[sysName],#1)<>last(/{T}/dell.server.name[sysName],#2) and length(last(/{T}/dell.server.name[sysName]))>0",
                "name": "Dell iDRAC6: System name has changed",
                "event_name": "Dell iDRAC6: System name has changed (new name: {ITEM.VALUE})",
                "opdata": "Name: {ITEM.LASTVALUE1}",
                "priority": "INFO",
                "description": "The SNMP sysName changed. Acknowledge to close the problem manually.",
                "manual_close": "YES",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        ),
        scalar_str(
            "dell.server.objectid[sysObjectID]",
            "System object ID",
            OIDS["sysObjectID"][0],
            "MIB: SNMPv2-MIB::sysObjectID. Vendor enterprise OID identifying the iDRAC6 agent.",
        ),
        {
            "uuid": u4("item:globalSystemStatus"),
            "name": "Overall system health status",
            "type": "SNMP_AGENT",
            "snmp_oid": f"get[{OIDS['drsGlobalSystemStatus'][0]}]",
            "key": "dell.server.status[globalSystemStatus]",
            "delay": "{$IDRAC6.INTERVAL.SLOW}",
            "history": "{$IDRAC6.HISTORY.SLOW}",
            "trends": "{$IDRAC6.TRENDS}",
            "description": "MIB: Dell-RAC-MIB::drsGlobalSystemStatus (iDRAC6 rollup health status: 3=ok, 4=nonCritical, 5=critical, 6=nonRecoverable).",
            "valuemap": {"name": "IDRAC-MIB-SMIv2::ObjectStatusEnum"},
            "preprocessing": heartbeat("6h"),
            "tags": [{"tag": "component", "value": "health"}, {"tag": "component", "value": "system"}],
            "triggers": [
                {
                    "uuid": u4("trigger:health_disaster"),
                    "expression": f"last(/{T}/dell.server.status[globalSystemStatus])={{$DELL.SNMP.HEALTH.STATUS.DISASTER}}",
                    "name": "Dell iDRAC6: System is in unrecoverable state",
                    "opdata": "Current state: {ITEM.LASTVALUE1}",
                    "priority": "HIGH",
                    "description": "Dell-RAC-MIB global system status is nonRecoverable (6). Inspect iDRAC6 hardware logs immediately.",
                    "tags": [{"tag": "scope", "value": "availability"}],
                },
                {
                    "uuid": u4("trigger:health_crit"),
                    "expression": f"last(/{T}/dell.server.status[globalSystemStatus])={{$DELL.SNMP.HEALTH.STATUS.CRIT}}",
                    "name": "Dell iDRAC6: System status is in critical state",
                    "opdata": "Current state: {ITEM.LASTVALUE1}",
                    "priority": "AVERAGE",
                    "description": "Dell-RAC-MIB global system status is critical (5). Check hardware faults in iDRAC6.",
                    "tags": [{"tag": "scope", "value": "availability"}],
                },
                {
                    "uuid": u4("trigger:health_warn"),
                    "expression": f"last(/{T}/dell.server.status[globalSystemStatus])={{$DELL.SNMP.HEALTH.STATUS.WARN}}",
                    "name": "Dell iDRAC6: System status is in warning state",
                    "opdata": "Current state: {ITEM.LASTVALUE1}",
                    "priority": "WARNING",
                    "description": "Dell-RAC-MIB global system status is nonCritical (4). Review iDRAC6 warnings.",
                    "dependencies": [{
                        "name": "Dell iDRAC6: System status is in critical state",
                        "expression": f"last(/{T}/dell.server.status[globalSystemStatus])={{$DELL.SNMP.HEALTH.STATUS.CRIT}}",
                    }],
                    "tags": [{"tag": "scope", "value": "availability"}],
                },
            ],
        },
        {
            "uuid": u4("item:snmptrap.fallback"),
            "name": "SNMP traps (fallback)",
            "type": "SNMP_TRAP",
            "key": "snmptrap.fallback",
            "delay": "0",
            "history": "{$IDRAC6.HISTORY.SLOW}",
            "trends": "0",
            "value_type": "LOG",
            "description": "Collects unmatched SNMP traps received from the iDRAC6 controller.",
            "tags": [{"tag": "component", "value": "raw"}],
        },
        {
            "uuid": u4("item:snmp_available"),
            "name": "SNMP agent availability",
            "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]",
            "delay": "{$IDRAC6.INTERVAL.SLOW}",
            "history": "{$IDRAC6.HISTORY.SLOW}",
            "trends": "{$IDRAC6.TRENDS}",
            "description": "Availability of the SNMP interface on the iDRAC6 host (0=not available, 1=available, 2=unknown).",
            "valuemap": {"name": "zabbix.host.available"},
            "tags": [{"tag": "component", "value": "health"}],
            "triggers": [{
                "uuid": u4("trigger:snmp_unavailable"),
                "expression": f"max(/{T}/zabbix[host,snmp,available],{{$DELL.SNMP.TIMEOUT}})=0",
                "name": "Dell iDRAC6: No SNMP data collection",
                "opdata": "Current state: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": "SNMP polling to iDRAC6 has failed for {$DELL.SNMP.TIMEOUT}. Verify iDRAC6 network and SNMP community.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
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
                    "Zabbix template for Dell PowerEdge 11G iDRAC6 using the real Dell-RAC-MIB "
                    "(1.3.6.1.4.1.674.10892.2.*) and SNMPv2-MIB OIDs exposed out-of-band by iDRAC6, "
                    "instead of iDRAC7/8/9 (.5.*) OIDs."
                ),
                "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                "groups": [{"name": GROUP}],
                "items": items,
                "tags": [
                    {"tag": "class", "value": "hardware"},
                    {"tag": "target", "value": "dell"},
                    {"tag": "target", "value": "idrac6"},
                ],
                "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                "valuemaps": [
                    {
                        "uuid": u4("valuemap:ObjectStatusEnum"),
                        "name": "IDRAC-MIB-SMIv2::ObjectStatusEnum",
                        "mappings": [
                            {"value": "1", "newvalue": "other"},
                            {"value": "2", "newvalue": "unknown"},
                            {"value": "3", "newvalue": "ok"},
                            {"value": "4", "newvalue": "nonCritical"},
                            {"value": "5", "newvalue": "critical"},
                            {"value": "6", "newvalue": "nonRecoverable"},
                        ],
                    },
                    {
                        "uuid": u4("valuemap:zabbix.host.available"),
                        "name": "zabbix.host.available",
                        "mappings": [
                            {"value": "0", "newvalue": "not available"},
                            {"value": "1", "newvalue": "available"},
                            {"value": "2", "newvalue": "unknown"},
                        ],
                    },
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
