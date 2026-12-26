#!/usr/bin/env python3
"""Generate the "XikeStor SKS8300 by SNMP" Zabbix template (export format 7.0).

This template COMPLEMENTS "RMON by SNMP": link both to the switch. RMON provides every per-port
traffic, packet and error rate; this template provides what RMON does not: availability, system
and inventory, CPU, memory and flash usage (private UNIPOE OIDs), link state, speed and duplex.
It never collects traffic counters.

The YAML export is generated, never edited by hand: every UUID is derived deterministically from
the object it identifies (UUIDv4 layout), so re-running the generator produces a byte-identical
file unless the definition below changes.

Usage:
    python3 tools/generate_template.py                 # writes template_xikestor_sks8300_snmp.yaml
    python3 tools/generate_template.py --check         # exit 1 if the file is stale
    python3 tools/generate_template.py --macros-md     # print the macro table (README)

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

TEMPLATE_VERSION = "7.0-2"          # <zabbix export version>-<template revision>
EXPORT_VERSION = "7.0"
TEMPLATE = "XikeStor SKS8300 by SNMP"
T = TEMPLATE
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"   # same UUID as the official Zabbix group
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("a3f2c1d4-8300-4b52-9208-5ce5b8300001")

ROOT = HERE.parent
OUTPUT = ROOT / "template_xikestor_sks8300_snmp.yaml"

# --------------------------------------------------------------------------
# Private OIDs of the UNIPOE firmware (IANA enterprise 52208, no public MIB).
# Identified by comparing synchronized SNMP walks with the switch CLI (see README).
# The names below are descriptive labels chosen for this template, not MIB object names.
# --------------------------------------------------------------------------
UNIPOE_SYSTEM = "1.3.6.1.4.1.52208.100.1.11"
PRIVATE_OIDS = {
    "unipoeSystem": UNIPOE_SYSTEM,
    "unipoeChipName": UNIPOE_SYSTEM + ".1.0",       # "RTL8390" (string reported by the firmware)
    "unipoeMemTotal": UNIPOE_SYSTEM + ".6.0",       # bytes
    "unipoeMemUsed": UNIPOE_SYSTEM + ".7.0",        # bytes
    "unipoeCpuBusy5s": UNIPOE_SYSTEM + ".10.0",     # % (same value as .13)
    "unipoeFlashInfo": UNIPOE_SYSTEM + ".12.0",     # multi-line "dir flash:" output
    "unipoeCpuBusy30s": UNIPOE_SYSTEM + ".14.0",    # %
    "unipoeCpuBusy1m": UNIPOE_SYSTEM + ".15.0",     # %
    "unipoeCpuBusy5m": UNIPOE_SYSTEM + ".16.0",     # %
}
# Every OID the template may poll (validate_template.py checks the YAML against this).
OIDS = {**sc.STD_OIDS, **PRIVATE_OIDS}

C = sc.Ctx(template=TEMPLATE, prefix="sks8300", macro="SKS8300", label="XikeStor SKS8300",
           namespace=UUID_NAMESPACE, oids=dict(PRIVATE_OIDS))

# Flash text parsing (Zabbix "Regular expression" preprocessing, PCRE; output "\1").
# Sample: "Drive : flash:\nSize:30.0M  Used:14.9M  Available:15.1M  Use:50%\n"
FLASH_REGEX = {
    "util": r"Use:\s*([0-9]+(?:\.[0-9]+)?)%",
    "total": r"Size:\s*([0-9]+(?:\.[0-9]+)?)M",
    "used": r"Used:\s*([0-9]+(?:\.[0-9]+)?)M",
    "free": r"Available:\s*([0-9]+(?:\.[0-9]+)?)M",
}
MIB_BYTES = "1048576"   # the firmware prints sizes in M (1024-based, like its "K" file listing)

# --------------------------------------------------------------------------
# User macros (common switch macros + device specific ones)
# --------------------------------------------------------------------------
_COMMON_OVERRIDES = {
    "INTERVAL.SLOW": "Polling interval of state data (interface states, uptime, availability).",
}
OWN_MACROS = [
    ("INTERVAL.PERF", "1m",
     "Polling interval of the private UNIPOE walk (CPU, memory, flash). The management CPU is a single "
     "800 MHz core: avoid going below 30s."),
    ("CPU.UTIL.CRIT", "90", "CPU utilization threshold (%), 1-minute average, held for 5 minutes."),
    ("MEMORY.UTIL.MAX", "90", "Memory utilization threshold (%), held for 5 minutes."),
    ("FLASH.UTIL.WARN", "90", "Flash utilization threshold (%). A firmware upgrade needs free flash space."),
]
MACROS = sorted(
    [(C.m(n), v, _COMMON_OVERRIDES.get(n, d)) for n, v, d in sc.COMMON_MACROS]
    + [(C.m(n), v, d) for n, v, d in OWN_MACROS]
)


# --------------------------------------------------------------------------
# Device-specific items (CPU, memory, flash)
# --------------------------------------------------------------------------
PERF_WALK_KEY = C.k("unipoe.walk")
CPU_KEYS = {p: C.k(f"cpu.util[{p}]") for p in ("5s", "30s", "1m", "5m")}
MEM_TOTAL_KEY = C.k("memory.total")
MEM_USED_KEY = C.k("memory.used")
MEM_UTIL_KEY = C.k("memory.util")
FLASH_KEYS = {n: C.k(f"flash.{n}") for n in ("total", "used", "free", "util")}
CHIP_KEY = C.k("chip.name")

JS_MEM_UTIL = rf"""// Used memory in %. Both values come from the same walk.
function read(oid) {{
    var m = new RegExp('(?:^|\\n)\\.?' + oid.replace(/\./g, '\\.') + ' = (?:[A-Za-z0-9-]+: )?(\\d+)').exec(value);
    if (!m) {{
        throw 'missing from the walk: ' + oid;
    }}
    return Number(m[1]);
}}
var total = read('{PRIVATE_OIDS["unipoeMemTotal"]}');
if (total <= 0) {{
    throw 'the total memory is 0';
}}
return read('{PRIVATE_OIDS["unipoeMemUsed"]}') * 100 / total;"""

PRIVATE_NOTE = "Private UNIPOE OID {oid} (no public MIB, identified against the CLI)."


def dep_item(key: str, name: str, oid_name: str, desc: str, component: str, *, value_type: str = "FLOAT",
             units: str | None = None, extra_pre: list[dict] | None = None, triggers: list[dict] | None = None,
             trends: bool = True) -> dict:
    o = C.oid(oid_name)
    it = {
        "uuid": C.u4(f"item:{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0",
        "history": C.m("HISTORY"), "trends": C.m("TRENDS") if trends else "0", "value_type": value_type,
        "description": f"{desc} {PRIVATE_NOTE.format(oid=o)}",
        "preprocessing": [sc.walk_value(o)] + (extra_pre or []),
        "master_item": {"key": PERF_WALK_KEY}, "tags": sc.tags(component),
    }
    if value_type == "UNSIGNED":
        it.pop("value_type")   # default value type
    if units:
        it["units"] = units
    if triggers:
        it["triggers"] = triggers
    return it


def cpu_items() -> list[dict]:
    periods = [("5s", "unipoeCpuBusy5s", "5 seconds"), ("30s", "unipoeCpuBusy30s", "30 seconds"),
               ("1m", "unipoeCpuBusy1m", "1 minute"), ("5m", "unipoeCpuBusy5m", "5 minutes")]
    out = []
    for p, oid_name, text in periods:
        trg = None
        if p == "1m":
            trg = [{
                "uuid": C.u4("trigger:cpu.util"),
                "expression": f"min(/{T}/{CPU_KEYS['1m']},5m)>{C.m('CPU.UTIL.CRIT')}",
                "name": f"{C.label}: High CPU utilization",
                "event_name": f"{C.label}: High CPU utilization (over {C.m('CPU.UTIL.CRIT')}% for 5m)",
                "opdata": "Current utilization: {ITEM.LASTVALUE1}", "priority": "WARNING",
                "description": "The 1-minute CPU utilization stayed above the threshold for 5 minutes. "
                               "The single-core management CPU also answers SNMP, the web UI and the CLI: "
                               "check the polling intervals of every template linked to the switch.",
                "tags": [{"tag": "scope", "value": "performance"}],
            }]
        out.append(dep_item(
            CPU_KEYS[p], f"CPU utilization ({text} average)", oid_name,
            f"Busy share of the management CPU over the last {text}, as computed by the switch "
            "(the CLI reports the idle share, which is 100 minus this value).",
            "cpu", units="%", triggers=trg))
    return out


def memory_items() -> list[dict]:
    return [
        dep_item(MEM_TOTAL_KEY, "Total memory", "unipoeMemTotal", "Total RAM of the switch, in bytes.",
                 "memory", value_type="UNSIGNED", units="B", extra_pre=[sc.heartbeat("6h")]),
        dep_item(MEM_USED_KEY, "Used memory", "unipoeMemUsed",
                 "Used RAM, in bytes (total minus the free bytes reported by the CLI).",
                 "memory", value_type="UNSIGNED", units="B"),
        {
            "uuid": C.u4(f"item:{MEM_UTIL_KEY}"), "name": "Memory utilization", "type": "DEPENDENT",
            "key": MEM_UTIL_KEY, "delay": "0", "history": C.m("HISTORY"),
            "trends": C.m("TRENDS"), "value_type": "FLOAT", "units": "%",
            "description": "Used memory as a percentage of the total memory (same value as the memory usage of the CLI). "
                           "Computed from the walk itself: no value when the walk fails.",
            "preprocessing": [{"type": "JAVASCRIPT", "parameters": [JS_MEM_UTIL]}],
            "master_item": {"key": PERF_WALK_KEY},
            "tags": sc.tags("memory"),
            "triggers": [{
                "uuid": C.u4("trigger:memory.util"),
                "expression": f"min(/{T}/{MEM_UTIL_KEY},5m)>{C.m('MEMORY.UTIL.MAX')}",
                "name": f"{C.label}: High memory utilization",
                "event_name": f"{C.label}: High memory utilization (>{C.m('MEMORY.UTIL.MAX')}% for 5m)",
                "opdata": "Used: {ITEM.LASTVALUE1}", "priority": "AVERAGE",
                "description": "Memory utilization stayed above the threshold for 5 minutes. "
                               "The switch may stop answering management requests or drop table entries.",
                "tags": [{"tag": "scope", "value": "capacity"}],
            }],
        },
    ]


def flash_items() -> list[dict]:
    def regex(n: str) -> dict:
        return {"type": "REGEX", "parameters": [FLASH_REGEX[n], "\\1"]}

    def size(n: str, name: str, what: str) -> dict:
        return dep_item(FLASH_KEYS[n], name, "unipoeFlashInfo",
                        f"{what} of the flash file system, parsed from the 'Size/Used/Available' line of the "
                        "flash information text (printed in M with one decimal, converted to bytes).",
                        "storage", value_type="UNSIGNED", units="B",
                        extra_pre=[regex(n), {"type": "MULTIPLIER", "parameters": [MIB_BYTES]}])

    util = dep_item(
        FLASH_KEYS["util"], "Flash utilization", "unipoeFlashInfo",
        "Used share of the flash file system, parsed from 'Use:NN%' in the flash information text.",
        "storage", units="%", extra_pre=[regex("util")], triggers=[{
            "uuid": C.u4("trigger:flash.util"),
            "expression": f"last(/{T}/{FLASH_KEYS['util']})>{C.m('FLASH.UTIL.WARN')}",
            "name": f"{C.label}: High flash utilization",
            "event_name": f"{C.label}: High flash utilization (>{C.m('FLASH.UTIL.WARN')}%)",
            "opdata": "Used: {ITEM.LASTVALUE1}", "priority": "WARNING",
            "description": "The flash file system is almost full: saving the configuration or uploading a "
                           "new firmware image may fail. Remove unneeded files from the flash with the CLI.",
            "tags": [{"tag": "scope", "value": "capacity"}],
        }])
    return [size("total", "Flash total size", "Total size"), size("used", "Flash used space", "Used space"),
            size("free", "Flash free space", "Free space"), util]


def perf_items() -> list[dict]:
    master = {
        "uuid": C.u4(f"item:{PERF_WALK_KEY}"), "name": "Get UNIPOE system data (CPU, memory, flash)",
        "type": "SNMP_AGENT", "snmp_oid": f"walk[{UNIPOE_SYSTEM}]", "key": PERF_WALK_KEY,
        "delay": C.m("INTERVAL.PERF"), "history": "0", "trends": "0", "value_type": "TEXT",
        "description": f"Master item: one SNMP walk of the private UNIPOE subtree {UNIPOE_SYSTEM} "
                       "(about 17 scalars). CPU, memory and flash items are dependent items of this walk.",
        "tags": sc.tags("raw"),
    }
    chip = dep_item(
        CHIP_KEY, "Switch chip (reported by the firmware)", "unipoeChipName",
        "Switch chip family string reported by the firmware. On the SKS8300-8X family it reads "
        "'RTL8390' although the hardware is a Realtek RTL9303: informational only.",
        "system", value_type="CHAR", extra_pre=[sc.heartbeat("12h")], trends=False)
    return [master, chip] + cpu_items() + memory_items() + flash_items()


GRAPH_COLORS = ["199C0D", "F63100", "2774A4", "F7941D"]


def graph(name: str, keys: list[str], **extra) -> dict:
    g = {"uuid": C.u4(f"graph:{name}"), "name": name}
    g.update(extra)
    g["graph_items"] = []
    for n, key in enumerate(keys):
        gi = {"sortorder": str(n)} if n else {}
        gi["color"] = GRAPH_COLORS[n % len(GRAPH_COLORS)]
        gi["item"] = {"host": T, "key": key}
        g["graph_items"].append(gi)
    return g


# --------------------------------------------------------------------------
# Template
# --------------------------------------------------------------------------
def build_template() -> dict:
    ent_master, ent_lld = sc.entity_lld(C)
    if_master, if_lld = sc.interface_lld(C)
    items = sc.availability_items(C) + sc.system_items(C) + perf_items() + [ent_master, if_master]
    items.sort(key=lambda x: x["key"])
    description = (
        "XikeStor SKS8300-8X family (8 x SFP+ 10G, Realtek RTL9303, UNIPOE firmware, sysObjectID "
        "1.3.6.1.4.1.52208.1.1.1.*): also sold as ONTi ONT-S508CL-8S, JT-COM JT-FG6700-8TFM and "
        "Hicomdata HK-ES3058-8P-L.\n"
        "COMPLEMENT of the \"RMON by SNMP\" template: link both to the switch. RMON provides every per-port "
        "traffic, packet and error rate; this template provides availability (ICMP, SNMP), system and "
        "chassis inventory (ENTITY-MIB), CPU, memory and flash usage (private UNIPOE OIDs), and per-port "
        "link state, admin state, speed and duplex. It collects no traffic counter.\n"
        "Not covered (not exposed by the firmware): temperature, fans, power supplies, PoE.\n\n"
        f"Author: {AUTHOR}\nLicense: MIT\nTemplate version: {TEMPLATE_VERSION}"
    )
    tpl = {
        "uuid": C.u4(f"template:{TEMPLATE}"),
        "template": TEMPLATE,
        "name": TEMPLATE,
        "description": description,
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": items,
        "discovery_rules": [ent_lld, if_lld],
        "tags": [{"tag": "class", "value": "network"}, {"tag": "target", "value": "xikestor"},
                 {"tag": "target", "value": "sks8300"}],
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "valuemaps": sc.valuemaps(C, sc.STD_VALUEMAPS),
    }
    graphs = [
        graph("CPU utilization", [CPU_KEYS[p] for p in ("5s", "30s", "1m", "5m")]),
        graph("Memory usage", [MEM_TOTAL_KEY, MEM_USED_KEY]),
        graph("Flash usage", [FLASH_KEYS["total"], FLASH_KEYS["used"]]),
    ]
    return {"zabbix_export": {
        "version": EXPORT_VERSION,
        "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
        "templates": [tpl],
        "graphs": graphs,
    }}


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
            print(f"{a.output} is stale: run tools/generate_template.py", file=sys.stderr)
            return 1
        print(f"{a.output} is up to date")
        return 0
    a.output.write_text(text, encoding="utf-8")
    print(f"written {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
