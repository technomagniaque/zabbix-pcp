#!/usr/bin/env python3
"""Shared builders for the switch complement templates (Cisco SG300, XikeStor SKS8300).

These templates COMPLEMENT "RMON by SNMP": RMON provides per-port traffic, packet and error
rates; these templates provide everything RMON does not (availability, system and inventory,
CPU/memory, environment, PoE, link state, speed and duplex). They never collect traffic counters.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

# Standard MIB-II / IF-MIB / EtherLike-MIB / ENTITY-MIB OIDs shared by both templates.
STD_OIDS = {
    "sysDescr": "1.3.6.1.2.1.1.1.0",
    "sysObjectID": "1.3.6.1.2.1.1.2.0",
    "sysContact": "1.3.6.1.2.1.1.4.0",
    "sysName": "1.3.6.1.2.1.1.5.0",
    "sysLocation": "1.3.6.1.2.1.1.6.0",
    "sysUpTime": "1.3.6.1.2.1.1.3.0",
    "ifType": "1.3.6.1.2.1.2.2.1.3",
    "ifAdminStatus": "1.3.6.1.2.1.2.2.1.7",
    "ifOperStatus": "1.3.6.1.2.1.2.2.1.8",
    "ifName": "1.3.6.1.2.1.31.1.1.1.1",
    "ifHighSpeed": "1.3.6.1.2.1.31.1.1.1.15",
    "ifAlias": "1.3.6.1.2.1.31.1.1.1.18",
    "dot3StatsDuplexStatus": "1.3.6.1.2.1.10.7.2.1.19",
    "entPhysicalDescr": "1.3.6.1.2.1.47.1.1.1.1.2",
    "entPhysicalClass": "1.3.6.1.2.1.47.1.1.1.1.5",
    "entPhysicalName": "1.3.6.1.2.1.47.1.1.1.1.7",
    "entPhysicalHardwareRev": "1.3.6.1.2.1.47.1.1.1.1.8",
    "entPhysicalFirmwareRev": "1.3.6.1.2.1.47.1.1.1.1.9",
    "entPhysicalSoftwareRev": "1.3.6.1.2.1.47.1.1.1.1.10",
    "entPhysicalSerialNum": "1.3.6.1.2.1.47.1.1.1.1.11",
    "entPhysicalModelName": "1.3.6.1.2.1.47.1.1.1.1.13",
}

STD_VALUEMAPS = {
    "IF-MIB::ifOperStatus": {1: "up", 2: "down", 3: "testing", 4: "unknown", 5: "dormant", 6: "notPresent",
                             7: "lowerLayerDown"},
    "IF-MIB::ifAdminStatus": {1: "up", 2: "down", 3: "testing"},
    "EtherLike-MIB::dot3StatsDuplexStatus": {1: "unknown", 2: "halfDuplex", 3: "fullDuplex"},
    "Service state": {0: "Down", 1: "Up"},
    "zabbix.host.available": {0: "not available", 1: "available", 2: "unknown"},
}


@dataclass
class Ctx:
    """Template-wide naming context."""

    template: str          # Zabbix template name, e.g. "Cisco SG300 by SNMP"
    prefix: str            # item key prefix, e.g. "sg300"
    macro: str             # macro namespace, e.g. "SG300"
    label: str             # trigger name prefix, e.g. "Cisco SG300"
    namespace: uuid.UUID   # UUIDv5 namespace (deterministic output)
    oids: dict = field(default_factory=dict)

    def u4(self, name: str) -> str:
        b = bytearray(uuid.uuid5(self.namespace, name).bytes)
        b[6] = (b[6] & 0x0F) | 0x40
        b[8] = (b[8] & 0x3F) | 0x80
        return uuid.UUID(bytes=bytes(b)).hex

    def m(self, name: str) -> str:
        return "{$" + f"{self.macro}.{name}" + "}"

    def k(self, name: str) -> str:
        return f"{self.prefix}.{name}"

    def oid(self, name: str) -> str:
        return self.oids.get(name) or STD_OIDS[name]

    def ref(self, key: str) -> str:
        return f"/{self.template}/{key}"


def tags(component: str, extra: list[tuple[str, str]] | None = None) -> list[dict]:
    out = [{"tag": "component", "value": component}]
    for t, v in extra or []:
        out.append({"tag": t, "value": v})
    return out


def walk_value(oid: str, fmt: str = "0") -> dict:
    return {"type": "SNMP_WALK_VALUE", "parameters": [oid, fmt]}


def heartbeat(period: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}


def lld_filter(conditions: list[dict], evaltype: str = "AND") -> dict:
    """LLD filter with the formulaid letters (A, B, C...) that a Zabbix export always carries."""
    out = []
    for i, cond in enumerate(conditions):
        cond = dict(cond)
        cond["formulaid"] = chr(ord("A") + i)
        out.append(cond)
    return {"evaltype": evaltype, "conditions": out}


def valuemaps(c: Ctx, maps: dict) -> list[dict]:
    return [
        {"uuid": c.u4(f"vm:{name}"), "name": name,
         "mappings": [{"value": str(v), "newvalue": n} for v, n in sorted(m.items())]}
        for name, m in sorted(maps.items())
    ]


def availability_items(c: Ctx) -> list[dict]:
    """ICMP and SNMP availability. Trigger names keep the usual Zabbix wording
    ("Unavailable by ICMP ping", "No SNMP data collection") so that maps and actions can find them."""
    icmp_down = f"max({c.ref('icmpping')},#3)=0"
    loss = f"min({c.ref('icmppingloss')},5m)>{c.m('ICMP.LOSS.WARN')} and min({c.ref('icmppingloss')},5m)<100"
    return [
        {
            "uuid": c.u4("item:icmpping"), "name": "ICMP ping", "type": "SIMPLE", "key": "icmpping",
            "delay": c.m("INTERVAL.SLOW"), "history": c.m("HISTORY"), "trends": "0",
            "description": "ICMP reachability of the switch management address.",
            "valuemap": {"name": "Service state"}, "tags": tags("health"),
            "triggers": [{
                "uuid": c.u4("trigger:icmpping"), "expression": icmp_down,
                "name": f"{c.label}: Unavailable by ICMP ping", "opdata": "Ping: {ITEM.LASTVALUE1}",
                "priority": "HIGH",
                "description": "The switch did not answer 3 consecutive ICMP probes.",
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": c.u4("item:icmppingloss"), "name": "ICMP loss", "type": "SIMPLE", "key": "icmppingloss",
            "delay": c.m("INTERVAL.SLOW"), "history": c.m("HISTORY"), "trends": c.m("TRENDS"),
            "value_type": "FLOAT", "units": "%", "description": "Percentage of lost ICMP packets.",
            "tags": tags("health"),
            "triggers": [{
                "uuid": c.u4("trigger:icmploss"), "expression": loss,
                "name": f"{c.label}: High ICMP ping loss", "opdata": "Loss: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": f"ICMP loss above {c.m('ICMP.LOSS.WARN')}% for 5 minutes.",
                "dependencies": [{"name": f"{c.label}: Unavailable by ICMP ping", "expression": icmp_down}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
        {
            "uuid": c.u4("item:icmppingsec"), "name": "ICMP response time", "type": "SIMPLE",
            "key": "icmppingsec", "delay": c.m("INTERVAL.SLOW"), "history": c.m("HISTORY"),
            "trends": c.m("TRENDS"), "value_type": "FLOAT", "units": "s",
            "description": "Average ICMP round-trip time.", "tags": tags("health"),
            "triggers": [{
                "uuid": c.u4("trigger:icmpsec"),
                "expression": f"avg({c.ref('icmppingsec')},5m)>{c.m('ICMP.RESPONSE.TIME.WARN')}",
                "name": f"{c.label}: High ICMP ping response time", "opdata": "Latency: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": f"Average ICMP latency above {c.m('ICMP.RESPONSE.TIME.WARN')}s for 5 minutes.",
                "dependencies": [{"name": f"{c.label}: High ICMP ping loss", "expression": loss}],
                "tags": [{"tag": "scope", "value": "performance"}],
            }],
        },
        {
            "uuid": c.u4("item:snmp_available"), "name": "SNMP agent availability", "type": "INTERNAL",
            "key": "zabbix[host,snmp,available]", "delay": c.m("INTERVAL.SLOW"), "history": c.m("HISTORY"),
            "trends": "0", "description": "Availability of the SNMP agent (0 = not available, 1 = available).",
            "valuemap": {"name": "zabbix.host.available"}, "tags": tags("health"),
            "triggers": [{
                "uuid": c.u4("trigger:snmp_available"),
                "expression": f"max({c.ref('zabbix[host,snmp,available]')},{c.m('SNMP.TIMEOUT')})=0",
                "name": f"{c.label}: No SNMP data collection", "opdata": "State: {ITEM.LASTVALUE1}",
                "priority": "WARNING",
                "description": f"SNMP polling failed for {c.m('SNMP.TIMEOUT')}. Check the community and the ACL.",
                "dependencies": [{"name": f"{c.label}: Unavailable by ICMP ping", "expression": icmp_down}],
                "tags": [{"tag": "scope", "value": "availability"}],
            }],
        },
    ]


def system_items(c: Ctx) -> list[dict]:
    def scalar(key, name, oid_name, desc, inventory=None, value_type="CHAR", extra=None):
        it = {
            "uuid": c.u4(f"item:{key}"), "name": name, "type": "SNMP_AGENT",
            "snmp_oid": f"get[{c.oid(oid_name)}]", "key": c.k(key), "delay": c.m("INTERVAL.INVENTORY"),
            "history": c.m("HISTORY"), "value_type": value_type, "trends": "0",
            "description": desc, "preprocessing": [heartbeat("12h")], "tags": tags("system"),
        }
        if value_type != "CHAR":
            it.pop("preprocessing")
        if inventory:
            it["inventory_link"] = inventory
        if extra:
            it.update(extra)
        return it

    return [
        scalar("system.name", "System name", "sysName", "MIB: SNMPv2-MIB::sysName.", "NAME"),
        scalar("system.descr", "System description", "sysDescr", "MIB: SNMPv2-MIB::sysDescr.", "OS"),
        scalar("system.objectid", "System object ID", "sysObjectID", "MIB: SNMPv2-MIB::sysObjectID."),
        scalar("system.contact", "System contact", "sysContact", "MIB: SNMPv2-MIB::sysContact.", "CONTACT"),
        scalar("system.location", "System location", "sysLocation", "MIB: SNMPv2-MIB::sysLocation.", "LOCATION"),
        {
            "uuid": c.u4("item:system.uptime"), "name": "System uptime", "type": "SNMP_AGENT",
            "snmp_oid": f"get[{c.oid('sysUpTime')}]", "key": c.k("system.uptime"),
            "delay": c.m("INTERVAL.SLOW"), "history": c.m("HISTORY"), "trends": "0", "units": "uptime",
            "description": "MIB: SNMPv2-MIB::sysUpTime, in seconds (time since the SNMP agent started).",
            "preprocessing": [{"type": "MULTIPLIER", "parameters": ["0.01"]}], "tags": tags("system"),
            "triggers": [{
                "uuid": c.u4("trigger:uptime"), "expression": f"last({c.ref(c.k('system.uptime'))})<10m",
                "name": f"{c.label}: Device has been restarted", "opdata": "Uptime: {ITEM.LASTVALUE1}",
                "priority": "INFO", "manual_close": "YES",
                "description": "Uptime is under 10 minutes: the switch (or its SNMP agent) restarted.",
                "tags": [{"tag": "scope", "value": "notice"}],
            }],
        },
    ]


def entity_lld(c: Ctx) -> tuple[dict, dict]:
    """Chassis inventory from ENTITY-MIB (one entry per chassis / stack unit)."""
    cols = ["entPhysicalDescr", "entPhysicalClass", "entPhysicalName", "entPhysicalHardwareRev",
            "entPhysicalFirmwareRev", "entPhysicalSoftwareRev", "entPhysicalSerialNum", "entPhysicalModelName"]
    master = {
        "uuid": c.u4("item:entity.walk"), "name": "Get ENTITY-MIB data (inventory)", "type": "SNMP_AGENT",
        "snmp_oid": "walk[" + ",".join(c.oid(x) for x in cols) + "]", "key": c.k("entity.walk"),
        "delay": c.m("INTERVAL.INVENTORY"), "history": "0", "trends": "0", "value_type": "TEXT",
        "description": "Master walk of ENTITY-MIB entPhysicalTable columns used by the chassis discovery.",
        "tags": tags("raw"),
    }

    def proto(key, name, oid_name, inventory=None, trigger=None):
        p = {
            "uuid": c.u4(f"proto:{key}"), "name": f"Chassis {{#ENT.NAME}}: {name}", "type": "DEPENDENT",
            "key": c.k(f"{key}[{{#SNMPINDEX}}]"), "delay": "0", "history": c.m("HISTORY"), "trends": "0",
            "value_type": "CHAR",
            "description": f"MIB: ENTITY-MIB::{oid_name} of chassis {{#ENT.NAME}} ({{#ENT.DESCR}}).",
            "preprocessing": [walk_value(f"{c.oid(oid_name)}.{{#SNMPINDEX}}"), heartbeat("12h")],
            "master_item": {"key": c.k("entity.walk")}, "tags": tags("inventory"),
        }
        # `inventory` is kept in the signature for compatibility but not exported: Zabbix refuses
        # inventory_link on item prototypes (the host inventory is filled by sysName/sysDescr/... items).
        del inventory
        if trigger:
            p["trigger_prototypes"] = [trigger]
        return p

    sw_key = c.k("chassis.software[{#SNMPINDEX}]")
    lld = {
        "uuid": c.u4("lld:entity"), "name": "ENTITY-MIB chassis discovery", "type": "DEPENDENT",
        "key": c.k("chassis.discovery"), "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers chassis entries (entPhysicalClass = chassis(3)): one per switch or stack unit.",
        "filter": lld_filter([{"macro": "{#ENT.CLASS}", "value": "^3$"}]),
        "master_item": {"key": c.k("entity.walk")},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#ENT.NAME}", c.oid("entPhysicalName"), "0",
                "{#ENT.DESCR}", c.oid("entPhysicalDescr"), "0",
                "{#ENT.CLASS}", c.oid("entPhysicalClass"), "0"]},
            heartbeat(c.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": [
            proto("chassis.model", "Model", "entPhysicalModelName", "MODEL"),
            proto("chassis.serial", "Serial number", "entPhysicalSerialNum", "SERIALNO_A"),
            proto("chassis.hardware", "Hardware revision", "entPhysicalHardwareRev", "HARDWARE"),
            proto("chassis.firmware", "Boot / firmware revision", "entPhysicalFirmwareRev"),
            proto("chassis.software", "Software version", "entPhysicalSoftwareRev", "OS_SHORT", {
                "uuid": c.u4("trigproto:software"),
                "expression": f"change(/{c.template}/{sw_key})=1 and length(last(/{c.template}/{sw_key}))>0",
                "name": f"{c.label}: Chassis {{#ENT.NAME}}: Software version has changed",
                "event_name": f"{c.label}: Chassis {{#ENT.NAME}}: Software version changed ({{ITEM.VALUE}})",
                "opdata": "Version: {ITEM.LASTVALUE1}", "priority": "INFO", "manual_close": "YES",
                "description": "The software version changed, usually after a firmware upgrade.",
                "tags": [{"tag": "scope", "value": "notice"}],
            }),
        ],
    }
    return master, lld


def interface_lld(c: Ctx) -> tuple[dict, dict]:
    """Link state, admin state, speed, alias and duplex per port. No traffic counters (RMON has them)."""
    cols = ["ifName", "ifAlias", "ifType", "ifAdminStatus", "ifOperStatus", "ifHighSpeed", "dot3StatsDuplexStatus"]
    master = {
        "uuid": c.u4("item:if.walk"), "name": "Get interface state data", "type": "SNMP_AGENT",
        "snmp_oid": "walk[" + ",".join(c.oid(x) for x in cols) + "]", "key": c.k("if.walk"),
        "delay": c.m("INTERVAL.SLOW"), "history": "0", "trends": "0", "value_type": "TEXT",
        "description": "Master walk of IF-MIB names and states and EtherLike-MIB duplex. "
                       "Traffic and error counters are left to the RMON by SNMP template.",
        "tags": tags("raw"),
    }
    t = c.template
    oper = c.k("if.status[{#IFNAME}]")
    admin = c.k("if.admin[{#IFNAME}]")
    duplex = c.k("if.duplex[{#IFNAME}]")
    ifctl = c.m('IFCONTROL:"{#IFNAME}"')

    def proto(key, name, oid_name, desc, units=None, valuemap=None, value_type=None, triggers=None, hb="6h",
              multiplier=None, missing_value=None):
        walk = walk_value(f"{c.oid(oid_name)}.{{#SNMPINDEX}}")
        if missing_value is not None:
            # The agent may not expose this column for every port: report a value instead of
            # turning the item unsupported.
            walk["error_handler"] = "CUSTOM_VALUE"
            walk["error_handler_params"] = missing_value
        steps = [walk]
        if multiplier:
            steps.append({"type": "MULTIPLIER", "parameters": [multiplier]})
        if hb:
            steps.append(heartbeat(hb))
        p = {
            "uuid": c.u4(f"proto:{key}"), "name": f"Interface {{#IFNAME}}({{#IFALIAS}}): {name}",
            "type": "DEPENDENT", "key": c.k(f"{key}[{{#IFNAME}}]"), "delay": "0", "history": c.m("HISTORY"), "trends": "0",
            "description": desc,
            "preprocessing": steps,
            "master_item": {"key": c.k("if.walk")},
            "tags": tags("network", [("interface", "{#IFNAME}")]),
        }
        if units:
            p["units"] = units
        if valuemap:
            p["valuemap"] = {"name": valuemap}
        if value_type:
            p["value_type"] = value_type
        if triggers:
            p["trigger_prototypes"] = triggers
        return p

    # Half duplex: a port without link answers halfDuplex(2). When the link goes down or comes back, its new state and its new
    # duplex are not stored at the same instant, so an alert on the last values opened and closed within the same second. The duplex is stored at each
    # reading, so that several readings can be counted. The state is stored when it changes and every 6 hours, hence 13h.
    half = (f'count(/{t}/{duplex},5m,"eq","2")>=3 and count(/{t}/{duplex},5m,"ne","2")=0 and last(/{t}/{oper})=1'
            f' and count(/{t}/{oper},13h:now-5m)>0 and last(/{t}/{oper},#1:now-5m)=1 and count(/{t}/{oper},5m,"ne","1")=0')

    protos = [
        proto("if.status", "Operational status", "ifOperStatus", "MIB: IF-MIB::ifOperStatus.",
              valuemap="IF-MIB::ifOperStatus", triggers=[{
                  "uuid": c.u4("trigproto:linkdown"),
                  "expression": f"{ifctl}=1 and last(/{t}/{oper})=2 and (last(/{t}/{oper},#1)<>last(/{t}/{oper},#2))",
                  "recovery_mode": "RECOVERY_EXPRESSION",
                  "recovery_expression": f"last(/{t}/{oper})<>2 or {ifctl}=0",
                  "name": f"{c.label}: Interface {{#IFNAME}}({{#IFALIAS}}): Link down",
                  "opdata": "Current state: {ITEM.LASTVALUE1}", "priority": "AVERAGE", "manual_close": "YES",
                  "description": "The link went down (it fires on the change, so unused ports do not alarm). "
                                 f"Set {c.m('IFCONTROL')} with the interface context to 0 to mute a port.",
                  "tags": [{"tag": "scope", "value": "availability"}],
              }]),
        proto("if.admin", "Admin status", "ifAdminStatus", "MIB: IF-MIB::ifAdminStatus.",
              valuemap="IF-MIB::ifAdminStatus"),
        proto("if.speed", "Speed", "ifHighSpeed", "MIB: IF-MIB::ifHighSpeed (Mbit/s, converted to bit/s).",
              units="bps", multiplier="1000000"),
        proto("if.duplex", "Duplex status", "dot3StatsDuplexStatus",
              "MIB: EtherLike-MIB::dot3StatsDuplexStatus. Reported as unknown(1) when the agent has no "
              "dot3StatsTable entry for the port.",
              valuemap="EtherLike-MIB::dot3StatsDuplexStatus", missing_value="1", hb=None, triggers=[{
                  "uuid": c.u4("trigproto:halfduplex"),
                  "expression": half,
                  "name": f"{c.label}: Interface {{#IFNAME}}({{#IFALIAS}}): In half-duplex mode",
                  "opdata": "Duplex: {ITEM.LASTVALUE1}", "priority": "WARNING", "manual_close": "YES",
                  "description": "The port has been in half duplex for 5 minutes while the link is up: usually an "
                                 "auto-negotiation mismatch or a faulty cable. Down ports are ignored "
                                 "(some firmwares report half duplex for ports without link).",
                  "tags": [{"tag": "scope", "value": "performance"}],
              }]),
    ]
    lld = {
        "uuid": c.u4("lld:if"), "name": "Network interfaces discovery", "type": "DEPENDENT",
        "key": c.k("if.discovery"), "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers Ethernet ports (ifType filter) by IF-MIB::ifName and ifAlias.",
        "filter": lld_filter([
            {"macro": "{#IFTYPE}", "value": c.m("IF.TYPE.MATCHES")},
            {"macro": "{#IFNAME}", "value": c.m("IF.NAME.MATCHES")},
            {"macro": "{#IFNAME}", "value": c.m("IF.NAME.NOT_MATCHES"), "operator": "NOT_MATCHES_REGEX"},
        ]),
        "master_item": {"key": c.k("if.walk")},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#IFNAME}", c.oid("ifName"), "0",
                "{#IFALIAS}", c.oid("ifAlias"), "0",
                "{#IFTYPE}", c.oid("ifType"), "0"]},
            heartbeat(c.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": protos,
    }
    return master, lld


COMMON_MACROS = [
    ("HISTORY", "7d", "History storage period of the items."),
    ("TRENDS", "365d", "Trend storage period of the numeric items."),
    ("INTERVAL.SLOW", "1m", "Polling interval of state data (interfaces, environment, PoE, availability)."),
    ("INTERVAL.INVENTORY", "1h", "Polling interval of inventory data (system strings, ENTITY-MIB)."),
    ("LLD.HEARTBEAT", "1h", "Discovery data is processed only when it changes, or at least once per this period."),
    ("SNMP.TIMEOUT", "5m", "Window of the 'No SNMP data collection' trigger."),
    ("ICMP.LOSS.WARN", "20", "Warning threshold of the ICMP loss, in %."),
    ("ICMP.RESPONSE.TIME.WARN", "0.15", "Warning threshold of the ICMP response time, in seconds."),
    ("IFCONTROL", "1", "Link down trigger switch: 1 = enabled, 0 = disabled. Use it with the interface context."),
    ("IF.TYPE.MATCHES", "^6$", "ifType values to discover (6 = ethernetCsmacd)."),
    ("IF.NAME.MATCHES", "^.*$", "Interface names to discover."),
    ("IF.NAME.NOT_MATCHES", "^$", "Interface names to ignore."),
]
