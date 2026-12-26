#!/usr/bin/env python3
"""Generate the "Cisco SG300 by SNMP" Zabbix template (export format 7.0).

The template COMPLEMENTS "RMON by SNMP": RMON collects per-port traffic, packets and errors,
this template collects everything else (availability, system and inventory, CPU, fans, power
supplies, PoE, link state, speed and duplex). It never collects traffic or error counters.

Deterministic UUIDv4 generation: running twice produces a byte-identical YAML file.
Usage:
    python3 tools/generate_template.py              # write the YAML
    python3 tools/generate_template.py --check      # exit 1 if the YAML is stale
    python3 tools/generate_template.py --macros-md  # print the macro table (Markdown)

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import switch_common as sc  # noqa: E402

EXPORT_VERSION = "7.0"
TEMPLATE_VERSION = "7.0-2"
TEMPLATE = "Cisco SG300 by SNMP"
T = TEMPLATE
LABEL = "Cisco SG300"
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"  # official UUID of "Templates/Network devices"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("5a300c15-c0a1-4e5b-9d6f-300000000001")

ROOT = HERE.parent
OUTPUT = ROOT / "template_cisco_sg300_snmp.yaml"

# Vendor and RFC 3621 OIDs: name -> (OID, MIB module). Standard MIB-II / IF-MIB / ENTITY-MIB
# OIDs come from switch_common.STD_OIDS.
SG300_OIDS = {
    # CISCOSB-rndMng (rndMng = switch001.1 = 1.3.6.1.4.1.9.6.1.101.1)
    "rlCpuUtilEnable": ("1.3.6.1.4.1.9.6.1.101.1.6", "CISCOSB-rndMng"),
    "rlCpuUtilDuringLastSecond": ("1.3.6.1.4.1.9.6.1.101.1.7", "CISCOSB-rndMng"),
    "rlCpuUtilDuringLastMinute": ("1.3.6.1.4.1.9.6.1.101.1.8", "CISCOSB-rndMng"),
    "rlCpuUtilDuringLast5Minutes": ("1.3.6.1.4.1.9.6.1.101.1.9", "CISCOSB-rndMng"),
    # CISCOSB-HWENVIROMENT (rlEnv = switch001.83)
    "rlEnvPhysicalDescription": ("1.3.6.1.4.1.9.6.1.101.83.1", "CISCOSB-HWENVIROMENT"),
    "rlEnvMonFanStatusDescr": ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.2", "CISCOSB-HWENVIROMENT"),
    "rlEnvMonFanState": ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.3", "CISCOSB-HWENVIROMENT"),
    "rlEnvMonSupplyStatusDescr": ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.2", "CISCOSB-HWENVIROMENT"),
    "rlEnvMonSupplyState": ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.3", "CISCOSB-HWENVIROMENT"),
    "rlEnvMonSupplySource": ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.4", "CISCOSB-HWENVIROMENT"),
    # CISCOSB-POE-MIB (rlPoe = switch001.108)
    "rlPethPsePortOutputVoltage": ("1.3.6.1.4.1.9.6.1.101.108.1.1.3", "CISCOSB-POE-MIB"),
    "rlPethPsePortOutputCurrent": ("1.3.6.1.4.1.9.6.1.101.108.1.1.4", "CISCOSB-POE-MIB"),
    "rlPethPsePortOutputPower": ("1.3.6.1.4.1.9.6.1.101.108.1.1.5", "CISCOSB-POE-MIB"),
    # POWER-ETHERNET-MIB (RFC 3621)
    "pethPsePortAdminEnable": ("1.3.6.1.2.1.105.1.1.1.3", "POWER-ETHERNET-MIB"),
    "pethPsePortDetectionStatus": ("1.3.6.1.2.1.105.1.1.1.6", "POWER-ETHERNET-MIB"),
    "pethPsePortPowerClassifications": ("1.3.6.1.2.1.105.1.1.1.10", "POWER-ETHERNET-MIB"),
    "pethMainPsePower": ("1.3.6.1.2.1.105.1.3.1.1.2", "POWER-ETHERNET-MIB"),
    "pethMainPseOperStatus": ("1.3.6.1.2.1.105.1.3.1.1.3", "POWER-ETHERNET-MIB"),
    "pethMainPseConsumptionPower": ("1.3.6.1.2.1.105.1.3.1.1.4", "POWER-ETHERNET-MIB"),
    "pethMainPseUsageThreshold": ("1.3.6.1.2.1.105.1.3.1.1.5", "POWER-ETHERNET-MIB"),
}

C = sc.Ctx(template=TEMPLATE, prefix="sg300", macro="SG300", label=LABEL, namespace=UUID_NAMESPACE,
           oids={k: v[0] for k, v in SG300_OIDS.items()})

# Every OID the template may reference (used by the validator).
OIDS = {**sc.STD_OIDS, **C.oids}

MACROS = sorted(
    [(C.m(n), v, d) for n, v, d in sc.COMMON_MACROS]
    + [
        (C.m("CPU.UTIL.CRIT"), "90",
         "CPU utilization threshold, in %, of the 5-minute average (rlCpuUtilDuringLast5Minutes). SG300 switches "
         "commonly idle at 70-85 %: keep it high."),
        (C.m("CPU.UTIL.WINDOW"), "15m",
         "The 5-minute CPU average must stay above the threshold for this whole period to raise a problem, "
         "and below it for the same period to recover."),
        (C.m("FAN.STATE.NOT_MATCHES"), "^5$",
         "Fan states (RlEnvMonState) left out of the discovery. 5 = notPresent: fanless models report every fan "
         "slot as notPresent."),
        (C.m("PSU.STATE.NOT_MATCHES"), "^5$",
         "Power supply states (RlEnvMonState) left out of the discovery. 5 = notPresent (empty redundant slot). "
         "Set CHANGE_IF_NEEDED to monitor empty slots too."),
        (C.m("POE.IFNAME.MATCHES"), "^.*$", "PoE ports to discover (regular expression on the interface name)."),
        (C.m("POE.IFNAME.NOT_MATCHES"), "CHANGE_IF_NEEDED",
         "PoE ports to ignore (regular expression on the interface name)."),
        (C.m("POE.CONTROL"), "1",
         "'Stopped delivering power' trigger switch: 1 = enabled, 0 = disabled. Use it with the interface name "
         "as context to mute a port."),
        (C.m("POE.UTIL.WARN"), "90",
         "PoE budget usage threshold, in % of the PSE nominal power (pethMainPsePower)."),
    ],
    key=lambda x: x[0],
)

SG300_VALUEMAPS = {
    "CISCOSB-HWENVIROMENT::RlEnvMonState": {1: "normal", 2: "warning", 3: "critical", 4: "shutdown",
                                            5: "notPresent", 6: "notFunctioning"},
    "CISCOSB-HWENVIROMENT::rlEnvMonSupplySource": {1: "unknown", 2: "ac", 3: "dc", 4: "externalPowerSupply",
                                                   5: "internalRedundant"},
    "SNMPv2-TC::TruthValue": {1: "true", 2: "false"},
    "POWER-ETHERNET-MIB::pethMainPseOperStatus": {1: "on", 2: "off", 3: "faulty"},
    "POWER-ETHERNET-MIB::pethPsePortDetectionStatus": {1: "disabled", 2: "searching", 3: "deliveringPower",
                                                       4: "fault", 5: "test", 6: "otherFault"},
    "POWER-ETHERNET-MIB::pethPsePortPowerClassifications": {1: "class0", 2: "class1", 3: "class2", 4: "class3",
                                                            5: "class4"},
}

# --------------------------------------------------------------------------
# JavaScript preprocessing (ES5: Zabbix runs Duktape). Tested by tools/test_preprocessing.py.
# --------------------------------------------------------------------------
JS_POE_PORTS = r"""
// Input: "SNMP walk to JSON" of pethPsePortAdminEnable (index group.port) and IF-MIB ifName
// (index ifIndex). On Cisco Small Business switches pethPsePortIndex is the ifIndex of the port,
// so each PoE row is named after the matching ifName; a PoE port without a match keeps a
// "PoE <group>/<port>" name.
var rows = JSON.parse(value), names = {}, out = [], i, r, idx, parts;
for (i = 0; i < rows.length; i++) {
    r = rows[i];
    if (r['{#IF.NAME}'] !== undefined) {
        names[String(r['{#SNMPINDEX}'])] = String(r['{#IF.NAME}']);
    }
}
for (i = 0; i < rows.length; i++) {
    r = rows[i];
    if (r['{#POE.ADMIN}'] === undefined) {
        continue;
    }
    idx = String(r['{#SNMPINDEX}']);
    parts = idx.split('.');
    if (parts.length !== 2) {
        continue;
    }
    out.push({
        '{#SNMPINDEX}': idx,
        '{#PSE.GROUP}': parts[0],
        '{#IFINDEX}': parts[1],
        '{#IFNAME}': names[parts[1]] || ('PoE ' + parts[0] + '/' + parts[1])
    });
}
out.sort(function (a, b) {
    return (parseInt(a['{#PSE.GROUP}'], 10) - parseInt(b['{#PSE.GROUP}'], 10))
        || (parseInt(a['{#IFINDEX}'], 10) - parseInt(b['{#IFINDEX}'], 10));
});
return JSON.stringify(out);
""".strip()

# LLD macros produced by JS_POE_PORTS (checked by the validator and by the JavaScript test).
JS_POE_PORTS_MACROS = ["{#SNMPINDEX}", "{#PSE.GROUP}", "{#IFINDEX}", "{#IFNAME}"]

JS_POE_UTIL = r"""
// PoE budget usage in % = pethMainPseConsumptionPower / pethMainPsePower x 100 for PSE {#SNMPINDEX}.
// Input: the raw walk of the PoE master item. Returns 0 when the nominal power is 0.
var lines = value.split('\n'), want = '.{#SNMPINDEX}', power = null, used = null, i, m;
var re = /^\.?1\.3\.6\.1\.2\.1\.105\.1\.3\.1\.1\.([24])(\.\d+)\s*=\s*(?:[A-Za-z0-9-]+:\s*)?(\d+)/;
for (i = 0; i < lines.length; i++) {
    m = re.exec(lines[i]);
    if (m && m[2] === want) {
        if (m[1] === '2') {
            power = parseInt(m[3], 10);
        }
        else {
            used = parseInt(m[3], 10);
        }
    }
}
if (power === null || used === null) {
    throw 'pethMainPsePower or pethMainPseConsumptionPower missing for PSE {#SNMPINDEX}';
}
return power > 0 ? Math.round(used * 10000 / power) / 100 : 0;
""".strip()


def oid(name: str) -> str:
    return C.oid(name)


def ref(key: str) -> str:
    return f"/{T}/{key}"


def dependent(seed: str, name: str, key: str, master: str, steps: list[dict], desc: str, component: str,
              **extra) -> dict:
    it = {
        "uuid": C.u4(seed), "name": name, "type": "DEPENDENT", "key": key, "delay": "0",
        "history": C.m("HISTORY"), "description": desc, "preprocessing": steps,
        "master_item": {"key": master}, "tags": sc.tags(component),
    }
    it.update(extra)
    return it


def master(seed: str, name: str, key: str, oids: list[str], delay: str, desc: str) -> dict:
    return {
        "uuid": C.u4(seed), "name": name, "type": "SNMP_AGENT",
        "snmp_oid": "walk[" + ",".join(oids) + "]", "key": key, "delay": delay,
        "history": "0", "trends": "0", "value_type": "TEXT", "description": desc, "tags": sc.tags("raw"),
    }


# --------------------------------------------------------------------------
# CPU
# --------------------------------------------------------------------------
CPU_MASTER = C.k("cpu.get")
CPU_5M = C.k("cpu.util[rlCpuUtilDuringLast5Minutes]")


def cpu_items() -> list[dict]:
    items = [master("item:cpu.get", "Get CPU data", CPU_MASTER,
                    [oid("rlCpuUtilEnable"), oid("rlCpuUtilDuringLastSecond"), oid("rlCpuUtilDuringLastMinute"),
                     oid("rlCpuUtilDuringLast5Minutes")], C.m("INTERVAL.SLOW"),
                    "Master walk of CISCOSB-rndMng rlCpuUtilEnable and rlCpuUtilDuringLast* (one request).")]
    in_range = {"type": "IN_RANGE", "parameters": ["0", "100"], "error_handler": "DISCARD_VALUE"}
    for obj, label in (("rlCpuUtilDuringLastSecond", "1 second"), ("rlCpuUtilDuringLastMinute", "1 minute"),
                       ("rlCpuUtilDuringLast5Minutes", "5 minutes")):
        it = dependent(
            f"item:cpu.util.{obj}", f"CPU utilization ({label} average)", C.k(f"cpu.util[{obj}]"), CPU_MASTER,
            [sc.walk_value(f"{oid(obj)}.0"), dict(in_range)],
            f"MIB: CISCOSB-rndMng::{obj}. Device CPU utilization over the last {label}. The dummy value 101 "
            "(measurement disabled) is discarded.", "cpu",
            trends=C.m("TRENDS"), value_type="FLOAT", units="%")
        items.append(it)
    items[-1]["triggers"] = [{
        "uuid": C.u4("trigger:cpu.high"),
        "expression": f"min({ref(CPU_5M)},{C.m('CPU.UTIL.WINDOW')})>{C.m('CPU.UTIL.CRIT')}",
        "recovery_mode": "RECOVERY_EXPRESSION",
        "recovery_expression": f"max({ref(CPU_5M)},{C.m('CPU.UTIL.WINDOW')})<={C.m('CPU.UTIL.CRIT')}",
        "name": f"{LABEL}: High CPU utilization",
        "event_name": f"{LABEL}: High CPU utilization (over {C.m('CPU.UTIL.CRIT')}% for {C.m('CPU.UTIL.WINDOW')})",
        "opdata": "Current utilization: {ITEM.LASTVALUE1}", "priority": "WARNING",
        "description": "The 5-minute CPU average stayed above the threshold for the whole window. SG300 switches "
                       "run their management CPU high on their own (70-85 % is common when idle) and fast SNMP "
                       "polling raises it further: check the polling intervals of every template linked to the "
                       "switch (RMON included) before suspecting a fault. Recovers once the average stayed at or "
                       "below the threshold for a whole window.",
        "tags": [{"tag": "scope", "value": "performance"}],
    }]
    items.append(dependent(
        "item:cpu.measurement", "CPU utilization measurement", C.k("cpu.measurement[rlCpuUtilEnable]"), CPU_MASTER,
        [sc.walk_value(f"{oid('rlCpuUtilEnable')}.0"), sc.heartbeat("6h")],
        "MIB: CISCOSB-rndMng::rlCpuUtilEnable. When false, the device does not measure its CPU utilization and "
        "the CPU items get no data.", "cpu", trends="0", valuemap={"name": "SNMPv2-TC::TruthValue"},
        triggers=[{
            "uuid": C.u4("trigger:cpu.measurement"),
            "expression": f"last({ref(C.k('cpu.measurement[rlCpuUtilEnable]'))})=2",
            "name": f"{LABEL}: CPU utilization measurement is disabled", "opdata": "Enabled: {ITEM.LASTVALUE1}",
            "priority": "INFO",
            "description": "rlCpuUtilEnable is false, so the CPU items stay empty. Enable it on the switch "
                           "(CLI: 'service cpu-utilization').",
            "tags": [{"tag": "scope", "value": "notice"}],
        }]))
    return items


# --------------------------------------------------------------------------
# Environment: fans and power supplies (one walk of rlEnvPhysicalDescription)
# --------------------------------------------------------------------------
ENV_MASTER = C.k("env.get")


def state_triggers(kind: str, what: str, key: str, label_macro: str) -> list[dict]:
    k = ref(key)
    return [
        {
            "uuid": C.u4(f"trigproto:{kind}.crit"),
            "expression": f"last({k})=3 or last({k})=4",
            "name": f"{LABEL}: {what} {label_macro}: State is critical",
            "opdata": "Current state: {ITEM.LASTVALUE1}", "priority": "AVERAGE",
            "description": f"The switch reports the {what.lower()} as critical(3) or shutdown(4).",
            "tags": [{"tag": "scope", "value": "availability"}],
        },
        {
            "uuid": C.u4(f"trigproto:{kind}.warn"),
            "expression": f"last({k})=2 or last({k})=6",
            "name": f"{LABEL}: {what} {label_macro}: State is warning",
            "opdata": "Current state: {ITEM.LASTVALUE1}", "priority": "WARNING",
            "description": f"The switch reports the {what.lower()} as warning(2) or notFunctioning(6).",
            "tags": [{"tag": "scope", "value": "availability"}],
        },
    ]


def env_lld() -> tuple[dict, list[dict]]:
    mst = master("item:env.get", "Get environment data", ENV_MASTER, [oid("rlEnvPhysicalDescription")],
                 C.m("INTERVAL.SLOW"),
                 "Master walk of CISCOSB-HWENVIROMENT rlEnvPhysicalDescription: fan and power supply status "
                 "tables in one request (a model without power supply table simply returns no row for it).")
    fan_key = C.k("fan.status[{#SNMPINDEX}]")
    fans = {
        "uuid": C.u4("lld:fan"), "name": "Fan discovery", "type": "DEPENDENT", "key": C.k("fan.discovery"),
        "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers fans from CISCOSB-HWENVIROMENT rlEnvMonFanStatusTable. Fan slots reported as "
                       f"notPresent are skipped ({C.m('FAN.STATE.NOT_MATCHES')}), so fanless models discover none.",
        "filter": sc.lld_filter([{"macro": "{#FAN.STATE}", "value": C.m("FAN.STATE.NOT_MATCHES"),
                                  "operator": "NOT_MATCHES_REGEX"}]),
        "master_item": {"key": ENV_MASTER},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#FAN.DESCR}", oid("rlEnvMonFanStatusDescr"), "0",
                "{#FAN.STATE}", oid("rlEnvMonFanState"), "0"],
             # Absent table (e.g. no power supply table on the SG300-10P): empty discovery, not unsupported.
             "error_handler": "CUSTOM_VALUE", "error_handler_params": "[]"},
            sc.heartbeat(C.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": [dependent(
            "proto:fan.status", "Fan {#FAN.DESCR}: State", fan_key, ENV_MASTER,
            [sc.walk_value(f"{oid('rlEnvMonFanState')}.{{#SNMPINDEX}}"), sc.heartbeat("6h")],
            "MIB: CISCOSB-HWENVIROMENT::rlEnvMonFanState.", "fan", trends="0",
            valuemap={"name": "CISCOSB-HWENVIROMENT::RlEnvMonState"},
            tags=sc.tags("fan", [("fan", "{#FAN.DESCR}")]),
            trigger_prototypes=state_triggers("fan", "Fan", fan_key, "{#FAN.DESCR}"))],
    }
    psu_key = C.k("psu.status[{#SNMPINDEX}]")
    psus = {
        "uuid": C.u4("lld:psu"), "name": "Power supply discovery", "type": "DEPENDENT",
        "key": C.k("psu.discovery"), "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers power supplies from CISCOSB-HWENVIROMENT rlEnvMonSupplyStatusTable. Empty "
                       f"slots (notPresent) are skipped ({C.m('PSU.STATE.NOT_MATCHES')}). Some models, the "
                       "SG300-10P for example, do not implement the table: nothing is discovered there.",
        "filter": sc.lld_filter([{"macro": "{#PSU.STATE}", "value": C.m("PSU.STATE.NOT_MATCHES"),
                                  "operator": "NOT_MATCHES_REGEX"}]),
        "master_item": {"key": ENV_MASTER},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#PSU.DESCR}", oid("rlEnvMonSupplyStatusDescr"), "0",
                "{#PSU.STATE}", oid("rlEnvMonSupplyState"), "0"],
             # Absent table (e.g. no power supply table on the SG300-10P): empty discovery, not unsupported.
             "error_handler": "CUSTOM_VALUE", "error_handler_params": "[]"},
            sc.heartbeat(C.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": [
            dependent(
                "proto:psu.status", "Power supply {#PSU.DESCR}: State", psu_key, ENV_MASTER,
                [sc.walk_value(f"{oid('rlEnvMonSupplyState')}.{{#SNMPINDEX}}"), sc.heartbeat("6h")],
                "MIB: CISCOSB-HWENVIROMENT::rlEnvMonSupplyState.", "power", trends="0",
                valuemap={"name": "CISCOSB-HWENVIROMENT::RlEnvMonState"},
                tags=sc.tags("power", [("psu", "{#PSU.DESCR}")]),
                trigger_prototypes=state_triggers("psu", "Power supply", psu_key, "{#PSU.DESCR}")),
            dependent(
                "proto:psu.source", "Power supply {#PSU.DESCR}: Source", C.k("psu.source[{#SNMPINDEX}]"),
                ENV_MASTER,
                [sc.walk_value(f"{oid('rlEnvMonSupplySource')}.{{#SNMPINDEX}}"), sc.heartbeat("6h")],
                "MIB: CISCOSB-HWENVIROMENT::rlEnvMonSupplySource (ac, dc, external, internal redundant).",
                "power", trends="0", valuemap={"name": "CISCOSB-HWENVIROMENT::rlEnvMonSupplySource"},
                tags=sc.tags("power", [("psu", "{#PSU.DESCR}")])),
        ],
    }
    return mst, [fans, psus]


# --------------------------------------------------------------------------
# PoE (RFC 3621 POWER-ETHERNET-MIB + CISCOSB-POE-MIB)
# --------------------------------------------------------------------------
POE_MASTER = C.k("poe.get")
POE_RL_MASTER = C.k("poe.port.get")


def poe() -> tuple[list[dict], list[dict]]:
    masters = [
        master("item:poe.get", "Get PoE data", POE_MASTER,
               [oid("pethPsePortAdminEnable"), oid("pethPsePortDetectionStatus"),
                oid("pethPsePortPowerClassifications"), oid("pethMainPsePower"), oid("pethMainPseOperStatus"),
                oid("pethMainPseConsumptionPower"), oid("pethMainPseUsageThreshold"), oid("ifName")],
               C.m("INTERVAL.SLOW"),
               "Master walk of POWER-ETHERNET-MIB (RFC 3621) PSE and PSE port columns, plus IF-MIB ifName to "
               "name the PoE ports. On models without PoE, nothing is discovered: disable it there to save a request."),
        master("item:poe.port.get", "Get PoE port measurements", POE_RL_MASTER,
               [oid("rlPethPsePortOutputVoltage"), oid("rlPethPsePortOutputCurrent"),
                oid("rlPethPsePortOutputPower")], C.m("INTERVAL.SLOW"),
               "Master walk of CISCOSB-POE-MIB rlPethPsePortTable voltage, current and power columns."),
    ]

    def pse_item(seed, name, obj, desc, **extra):
        steps = [sc.walk_value(f"{oid(obj)}.{{#SNMPINDEX}}")]
        if "hb" in extra:
            steps.append(sc.heartbeat(extra.pop("hb")))
        return dependent(f"proto:{seed}", f"PoE PSE {{#SNMPINDEX}}: {name}", C.k(f"{seed}[{{#SNMPINDEX}}]"),
                         POE_MASTER, steps, f"MIB: POWER-ETHERNET-MIB::{obj}. {desc}", "power",
                         tags=sc.tags("power", [("pse", "{#SNMPINDEX}")]), **extra)

    status_key = C.k("poe.pse.status[{#SNMPINDEX}]")
    util_key = C.k("poe.pse.util[{#SNMPINDEX}]")
    pse_lld = {
        "uuid": C.u4("lld:poe.pse"), "name": "PoE PSE discovery", "type": "DEPENDENT",
        "key": C.k("poe.pse.discovery"), "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers the PoE power sourcing equipment groups (pethMainPseTable): one per switch "
                       "or stack unit with PoE.",
        "master_item": {"key": POE_MASTER},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": ["{#PSE.POWER}", oid("pethMainPsePower"), "0"],
             # Model without PoE: empty discovery, not unsupported.
             "error_handler": "CUSTOM_VALUE", "error_handler_params": "[]"},
            sc.heartbeat(C.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": [
            pse_item("poe.pse.power", "Nominal power", "pethMainPsePower",
                     "PoE power budget of the PSE, in watts.", units="W", trends="0", hb="6h"),
            pse_item("poe.pse.consumption", "Consumed power", "pethMainPseConsumptionPower",
                     "Power currently delivered by the PSE to all its ports, in watts.", units="W",
                     trends=C.m("TRENDS")),
            pse_item("poe.pse.threshold", "Usage threshold", "pethMainPseUsageThreshold",
                     "Usage threshold configured on the switch (it sends its own notification above it), in %.",
                     units="%", trends="0", hb="6h"),
            pse_item("poe.pse.status", "Operational status", "pethMainPseOperStatus",
                     "on(1), off(2) or faulty(3).", trends="0", hb="6h",
                     valuemap={"name": "POWER-ETHERNET-MIB::pethMainPseOperStatus"},
                     trigger_prototypes=[
                         {
                             "uuid": C.u4("trigproto:poe.pse.faulty"),
                             "expression": f"last({ref(status_key)})=3",
                             "name": f"{LABEL}: PoE PSE {{#SNMPINDEX}}: PSE is faulty",
                             "opdata": "Status: {ITEM.LASTVALUE1}", "priority": "AVERAGE",
                             "description": "pethMainPseOperStatus is faulty(3): the switch cannot deliver PoE.",
                             "tags": [{"tag": "scope", "value": "availability"}],
                         },
                         {
                             "uuid": C.u4("trigproto:poe.pse.off"),
                             "expression": f"last({ref(status_key)})=2",
                             "name": f"{LABEL}: PoE PSE {{#SNMPINDEX}}: PSE is off",
                             "opdata": "Status: {ITEM.LASTVALUE1}", "priority": "WARNING",
                             "description": "pethMainPseOperStatus is off(2): no port receives PoE.",
                             "tags": [{"tag": "scope", "value": "availability"}],
                         },
                     ]),
            dependent(
                "proto:poe.pse.util", "PoE PSE {#SNMPINDEX}: Power budget usage", util_key, POE_MASTER,
                [{"type": "JAVASCRIPT", "parameters": [JS_POE_UTIL]}],
                "Consumed power / nominal power x 100 (pethMainPseConsumptionPower / pethMainPsePower).",
                "power", trends=C.m("TRENDS"), value_type="FLOAT", units="%",
                tags=sc.tags("power", [("pse", "{#SNMPINDEX}")]),
                trigger_prototypes=[{
                    "uuid": C.u4("trigproto:poe.pse.util"),
                    "expression": f"min({ref(util_key)},5m)>{C.m('POE.UTIL.WARN')}",
                    "recovery_mode": "RECOVERY_EXPRESSION",
                    "recovery_expression": f"max({ref(util_key)},5m)<={C.m('POE.UTIL.WARN')}",
                    "name": f"{LABEL}: PoE PSE {{#SNMPINDEX}}: High power budget usage",
                    "event_name": f"{LABEL}: PoE PSE {{#SNMPINDEX}}: High power budget usage "
                                  f"(over {C.m('POE.UTIL.WARN')}% for 5m)",
                    "opdata": "Usage: {ITEM.LASTVALUE1}", "priority": "WARNING",
                    "description": "The PoE devices use most of the power budget: a new or more demanding "
                                   "device may not be powered.",
                    "tags": [{"tag": "scope", "value": "capacity"}],
                }]),
        ],
        "graph_prototypes": [{
            "uuid": C.u4("graph:poe.pse"), "name": f"{LABEL}: PoE PSE {{#SNMPINDEX}}: Power",
            "graph_items": [
                {"color": "199C0D", "item": {"host": T, "key": C.k("poe.pse.consumption[{#SNMPINDEX}]")}},
                {"sortorder": "1", "color": "F63100",
                 "item": {"host": T, "key": C.k("poe.pse.power[{#SNMPINDEX}]")}},
            ],
        }],
    }

    st_key = C.k("poe.port.status[{#IFNAME}]")
    ctl = C.m('POE.CONTROL:"{#IFNAME}"')
    fault_expr = f"last({ref(st_key)})=4"

    def port_item(seed, name, obj, mib, desc, mst, **extra):
        steps = [sc.walk_value(f"{oid(obj)}.{{#SNMPINDEX}}")]
        if "mult" in extra:
            steps.append({"type": "MULTIPLIER", "parameters": [extra.pop("mult")]})
        if "hb" in extra:
            steps.append(sc.heartbeat(extra.pop("hb")))
        return dependent(f"proto:{seed}", f"Interface {{#IFNAME}}: {name}", C.k(f"{seed}[{{#IFNAME}}]"), mst,
                         steps, f"MIB: {mib}::{obj}. {desc}", "power",
                         tags=sc.tags("power", [("interface", "{#IFNAME}")]), **extra)

    port_lld = {
        "uuid": C.u4("lld:poe.port"), "name": "PoE port discovery", "type": "DEPENDENT",
        "key": C.k("poe.port.discovery"), "delay": "0", "lifetime": "7d", "enabled_lifetime": "0",
        "description": "Discovers PoE ports (pethPsePortTable) and names them with IF-MIB ifName: on Cisco Small "
                       "Business switches pethPsePortIndex is the ifIndex of the port.",
        "filter": sc.lld_filter([
            {"macro": "{#IFNAME}", "value": C.m("POE.IFNAME.MATCHES")},
            {"macro": "{#IFNAME}", "value": C.m("POE.IFNAME.NOT_MATCHES"), "operator": "NOT_MATCHES_REGEX"},
        ]),
        "master_item": {"key": POE_MASTER},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#POE.ADMIN}", oid("pethPsePortAdminEnable"), "0",
                "{#IF.NAME}", oid("ifName"), "0"]},
            {"type": "JAVASCRIPT", "parameters": [JS_POE_PORTS]},
            sc.heartbeat(C.m("LLD.HEARTBEAT")),
        ],
        "item_prototypes": [
            port_item("poe.port.admin", "PoE enabled", "pethPsePortAdminEnable", "POWER-ETHERNET-MIB",
                      "true when PoE is enabled on the port.", POE_MASTER, trends="0", hb="6h",
                      valuemap={"name": "SNMPv2-TC::TruthValue"}),
            port_item("poe.port.status", "PoE detection status", "pethPsePortDetectionStatus",
                      "POWER-ETHERNET-MIB",
                      "disabled, searching, deliveringPower, fault, test or otherFault. Cisco SG300 firmwares "
                      "report otherFault(6) for most ports without a powered device: it is not alarmed.",
                      POE_MASTER, trends="0", hb="6h",
                      valuemap={"name": "POWER-ETHERNET-MIB::pethPsePortDetectionStatus"},
                      trigger_prototypes=[
                          {
                              "uuid": C.u4("trigproto:poe.port.fault"),
                              "expression": fault_expr,
                              "name": f"{LABEL}: Interface {{#IFNAME}}: PoE fault",
                              "opdata": "Detection status: {ITEM.LASTVALUE1}", "priority": "WARNING",
                              "description": "pethPsePortDetectionStatus is fault(4): the PSE detected a fault "
                                             "(short circuit, overload, invalid signature) on the port.",
                              "tags": [{"tag": "scope", "value": "availability"}],
                          },
                          {
                              "uuid": C.u4("trigproto:poe.port.stopped"),
                              "expression": f"{ctl}=1 and last({ref(st_key)})<>3 and last({ref(st_key)})<>1 "
                                            f"and last({ref(st_key)},#2)=3",
                              "recovery_mode": "RECOVERY_EXPRESSION",
                              "recovery_expression": f"last({ref(st_key)})=3 or {ctl}=0",
                              "name": f"{LABEL}: Interface {{#IFNAME}}: PoE stopped delivering power",
                              "opdata": "Detection status: {ITEM.LASTVALUE1}", "priority": "WARNING",
                              "manual_close": "YES",
                              "description": "The port was delivering power and stopped (the powered device was "
                                             "unplugged, failed or exceeded its class). Disabling PoE on the port "
                                             f"does not raise it. Set {C.m('POE.CONTROL')} with the interface "
                                             "context to 0 to mute a port.",
                              "dependencies": [{"name": f"{LABEL}: Interface {{#IFNAME}}: PoE fault",
                                                "expression": fault_expr}],
                              "tags": [{"tag": "scope", "value": "availability"}],
                          },
                      ]),
            port_item("poe.port.class", "PoE power class", "pethPsePortPowerClassifications",
                      "POWER-ETHERNET-MIB", "IEEE 802.3af/at class of the powered device (class0 to class4).",
                      POE_MASTER, trends="0", hb="6h",
                      valuemap={"name": "POWER-ETHERNET-MIB::pethPsePortPowerClassifications"}),
            port_item("poe.port.power", "PoE output power", "rlPethPsePortOutputPower", "CISCOSB-POE-MIB",
                      "Power delivered to the powered device (mW, converted to W).", POE_RL_MASTER,
                      trends=C.m("TRENDS"), value_type="FLOAT", units="W", mult="0.001"),
            port_item("poe.port.voltage", "PoE output voltage", "rlPethPsePortOutputVoltage", "CISCOSB-POE-MIB",
                      "Output voltage (mV, converted to V).", POE_RL_MASTER,
                      trends=C.m("TRENDS"), value_type="FLOAT", units="V", mult="0.001"),
            port_item("poe.port.current", "PoE output current", "rlPethPsePortOutputCurrent", "CISCOSB-POE-MIB",
                      "Output current (mA, converted to A).", POE_RL_MASTER,
                      trends=C.m("TRENDS"), value_type="FLOAT", units="A", mult="0.001"),
        ],
    }
    return masters, [pse_lld, port_lld]


# --------------------------------------------------------------------------
# Template
# --------------------------------------------------------------------------
DESCRIPTION = f"""Cisco Small Business SG300 / Sx300 series switches (CISCOSB MIBs, firmware 1.x) by SNMP.
COMPLEMENT of the "RMON by SNMP" template: link BOTH templates to the switch. RMON by SNMP collects per-port traffic, packets, broadcast/multicast and frame errors; this template collects everything else and never collects traffic or error counters: ICMP/SNMP availability, system and ENTITY-MIB inventory, CPU utilization (CISCOSB-rndMng), fan and power supply states (CISCOSB-HWENVIROMENT), PoE budget and per-port PoE status, power, voltage and current (RFC 3621 + CISCOSB-POE-MIB), link state, admin state, speed and duplex per port.
Replaces "Cisco IOS by SNMP", which does not fit these switches (they implement CISCOSB-MIB, not the Cisco IOS MIBs).

Author: {AUTHOR}
Source: https://github.com/technomagniaque/zabbix-template-cisco-sg300
License: MIT
Template version: {TEMPLATE_VERSION}"""


def cpu_graph() -> dict:
    colors = ["2774A4", "F63100", "199C0D"]
    keys = ["cpu.util[rlCpuUtilDuringLastSecond]", "cpu.util[rlCpuUtilDuringLastMinute]",
            "cpu.util[rlCpuUtilDuringLast5Minutes]"]
    items = []
    for i, (col, k) in enumerate(zip(colors, keys)):
        gi = {"color": col, "item": {"host": T, "key": C.k(k)}}
        if i:
            gi = {"sortorder": str(i), **gi}
        items.append(gi)
    return {"uuid": C.u4("graph:cpu"), "name": f"{LABEL}: CPU utilization", "ymin_type_1": "FIXED",
            "ymax_type_1": "FIXED", "graph_items": items}


def build_template() -> dict:
    env_master, env_rules = env_lld()
    poe_masters, poe_rules = poe()
    ent_master, ent_rule = sc.entity_lld(C)
    if_master, if_rule = sc.interface_lld(C)
    items = (sc.availability_items(C) + sc.system_items(C) + cpu_items()
             + [env_master] + poe_masters + [ent_master, if_master])
    items.sort(key=lambda i: i["key"])
    rules = sorted([ent_rule, if_rule] + env_rules + poe_rules, key=lambda r: r["key"])
    maps = {**sc.STD_VALUEMAPS, **SG300_VALUEMAPS}
    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
            "templates": [{
                "uuid": C.u4("template"),
                "template": TEMPLATE,
                "name": TEMPLATE,
                "description": DESCRIPTION,
                "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
                "groups": [{"name": GROUP}],
                "items": items,
                "discovery_rules": rules,
                "tags": [
                    {"tag": "class", "value": "network"},
                    {"tag": "target", "value": "cisco"},
                    {"tag": "target", "value": "sg300"},
                ],
                "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
                "valuemaps": sc.valuemaps(C, maps),
            }],
            "graphs": [cpu_graph()],
        }
    }


# --------------------------------------------------------------------------
# YAML output
# --------------------------------------------------------------------------
class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str)


def render() -> str:
    return yaml.dump(build_template(), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096,
                     default_flow_style=False)


def macros_md() -> str:
    lines = ["| Macro | Default | Description |", "| --- | --- | --- |"]
    for m, v, d in MACROS:
        lines.append(f"| `{m}` | `{v}` | {d} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the YAML file is not up to date")
    ap.add_argument("--macros-md", action="store_true", help="print the macro table in Markdown")
    ap.add_argument("--output", type=Path, default=OUTPUT)
    a = ap.parse_args()
    if a.macros_md:
        print(macros_md())
        return 0
    text = render()
    if a.check:
        current = a.output.read_text(encoding="utf-8") if a.output.exists() else ""
        if current != text:
            print(f"{a.output.name} is stale: run tools/generate_template.py", file=sys.stderr)
            return 1
        print(f"OK: {a.output.name} is up to date")
        return 0
    a.output.write_text(text, encoding="utf-8")
    print(f"written {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
