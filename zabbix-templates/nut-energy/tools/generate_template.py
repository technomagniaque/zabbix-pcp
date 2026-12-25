#!/usr/bin/env python3
"""Generate the "NUT Energy and Cost by Zabbix agent" template (export format 7.0).

Reads a versioned JSON contract file (default /run/nut-ipmi-web/energie.json)
using the native Zabbix agent keys vfs.file.contents and vfs.file.time (zero
fork per poll).

Usage:
    python3 tools/generate_template.py
    python3 tools/generate_template.py --check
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
TEMPLATE = "NUT Energy and Cost by Zabbix agent"
T = TEMPLATE
GROUP = "Templates/Power"
GROUP_UUID = "3dcd5bbe90534f9e8eb5c2d53756af63"
AUTHOR = "technomagniaque"
UUID_NAMESPACE = uuid.UUID("7f3b9c12-4e21-4a8d-9c55-2b1e8a4f6d10")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_nut_energy_zabbix_agent.yaml"

_seen: set[str] = set()


def uid(name: str) -> str:
    if name in _seen:
        raise SystemExit(f"duplicate UUID seed: {name}")
    _seen.add(name)
    raw = bytearray(uuid.uuid5(UUID_NAMESPACE, "zabbix-template-nut-energy/" + name).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


MACROS: list[tuple[str, str, str]] = [
    ("{$NUT.ENERGY.FILE}", "/run/nut-ipmi-web/energie.json",
     "Path of the JSON energy and cost contract file read by the Zabbix agent."),
    ("{$NUT.ENERGY.INTERVAL.FAST}", "1s",
     "Polling interval of the JSON contract file (tmpfs read via vfs.file.contents, no process spawned)."),
    ("{$NUT.ENERGY.INTERVAL.SLOW}", "30s",
     "Polling interval of vfs.file.time to monitor freshness of the JSON contract file."),
    ("{$NUT.ENERGY.HEARTBEAT}", "1m",
     "Discard unchanged with heartbeat period for fast-changing power/energy/cost items."),
    ("{$NUT.ENERGY.STALE.MAX}", "30",
     "Maximum age in seconds of the JSON contract file before raising a stale-data alert."),
    ("{$NUT.ENERGY.NODATA.TIME}", "1m",
     "Raise 'No data' when the JSON contract file has not been read for this period."),
    ("{$NUT.ENERGY.CURRENCY}", "$",
     "Currency unit displayed for cost metrics (default '$')."),
]
MACRO_NAMES = {m[0] for m in MACROS}


def M(name: str) -> str:
    assert name in MACRO_NAMES, name
    return name


def ref(key: str) -> str:
    return f"/{T}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def dep(trg: dict) -> dict:
    d = {"name": trg["name"], "expression": trg["expression"]}
    if "recovery_expression" in trg:
        d["recovery_expression"] = trg["recovery_expression"]
    return d


def jp(path: str, discard: bool = True) -> dict:
    step = {"type": "JSONPATH", "parameters": [path]}
    if discard:
        step["error_handler"] = "DISCARD_VALUE"
    return step


def not_null() -> dict:
    """The contract gives null for a value that is not available. JSONPATH returns it as text, which makes a numeric item unsupported."""
    return {"type": "NOT_MATCHES_REGEX", "parameters": ["^null$"], "error_handler": "DISCARD_VALUE"}


def hb() -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [M("{$NUT.ENERGY.HEARTBEAT}")]}


MASTER_KEY = 'vfs.file.contents["{$NUT.ENERGY.FILE}"]'
MTIME_KEY = 'vfs.file.time["{$NUT.ENERGY.FILE}",modify]'

I_MASTER = {
    "uuid": uid("item/master"),
    "name": "NUT Energy: Get contract data",
    "type": "ZABBIX_PASSIVE",
    "key": MASTER_KEY,
    "delay": M("{$NUT.ENERGY.INTERVAL.FAST}"),
    "history": "0",
    "trends": "0",
    "value_type": "TEXT",
    "description": "Master item: reads the JSON energy/cost contract file from tmpfs via vfs.file.contents.",
    "tags": tags(("component", "raw")),
}

I_MTIME = {
    "uuid": uid("item/mtime"),
    "name": "NUT Energy: Contract file modification time",
    "type": "ZABBIX_PASSIVE",
    "key": MTIME_KEY,
    "delay": M("{$NUT.ENERGY.INTERVAL.SLOW}"),
    "history": "7d",
    "trends": "0",
    "units": "unixtime",
    "description": "Last modification timestamp of {$NUT.ENERGY.FILE}, used to detect a stopped energy collector.",
    "tags": tags(("component", "application")),
}

I_OK = {
    "uuid": uid("item/ok"),
    "name": "NUT Energy: Collector status",
    "type": "DEPENDENT",
    "key": "nut.energy.ok",
    "delay": "0",
    "history": "7d",
    "trends": "0",
    "description": "1 when the energy contract reports ok=true, 0 otherwise.",
    "preprocessing": [
        jp("$.ok", discard=False),
        {"type": "BOOL_TO_DECIMAL", "parameters": [""]},
    ],
    "master_item": {"key": MASTER_KEY},
    "valuemap": {"name": "NUT Energy status"},
    "tags": tags(("component", "health")),
}

TR_NODATA = {
    "uuid": uid("trigger/nodata"),
    "expression": f"nodata({ref('nut.energy.ok')},{M('{$NUT.ENERGY.NODATA.TIME}')})=1",
    "name": "NUT Energy: No data from contract file",
    "opdata": "File: {$NUT.ENERGY.FILE}",
    "priority": "AVERAGE",
    "description": "The agent could not read {$NUT.ENERGY.FILE} for {$NUT.ENERGY.NODATA.TIME}. Check the energy service and file permissions.",
    "tags": tags(("scope", "availability")),
}
TR_STALE = {
    "uuid": uid("trigger/stale"),
    "expression": f"fuzzytime({ref(MTIME_KEY)},{M('{$NUT.ENERGY.STALE.MAX}')})=0",
    "name": "NUT Energy: Contract file is stale",
    "opdata": "Last modified: {ITEM.LASTVALUE1}",
    "priority": "WARNING",
    "description": "The JSON contract file has not been updated for more than {$NUT.ENERGY.STALE.MAX}s: energy and cost figures are frozen.",
    "dependencies": [dep(TR_NODATA)],
    "tags": tags(("scope", "availability")),
}
TR_ERR = {
    "uuid": uid("trigger/error"),
    "expression": f"last({ref('nut.energy.ok')})=0",
    "name": "NUT Energy: Calculation error",
    "opdata": "Status: {ITEM.LASTVALUE1}",
    "priority": "WARNING",
    "description": "The energy collector reports ok=false (missing UPS power or load reading).",
    "dependencies": [dep(TR_STALE), dep(TR_NODATA)],
    "tags": tags(("scope", "availability")),
}
I_OK["triggers"] = [TR_NODATA, TR_ERR]
I_MTIME["triggers"] = [TR_STALE]


def dep_num(seed: str, key: str, name: str, path: str, units: str, comp: str, desc: str,
            vt: str = "FLOAT", bool_to_dec: bool = False, vm: str | None = None, trends: str | None = None,
            nullable: bool = False) -> dict:
    pre = [jp(path)]
    if nullable:
        pre.append(not_null())
    if bool_to_dec:
        pre.append({"type": "BOOL_TO_DECIMAL", "parameters": [""]})
    pre.append(hb())
    it = {
        "uuid": uid("item/" + seed),
        "name": f"NUT Energy: {name}",
        "type": "DEPENDENT",
        "key": key,
        "delay": "0",
        "value_type": vt,
        "description": desc,
        "preprocessing": pre,
        "master_item": {"key": MASTER_KEY},
        "tags": tags(("component", comp)),
    }
    if units:
        it["units"] = units
    if vm:
        it["valuemap"] = {"name": vm}
    if trends is not None:
        it["trends"] = trends
    return it


METRICS = [
    dep_num("total_w", "nut.energy.power.total", "Total UPS power", "$.total_w", "W", "power",
            "Calibrated total UPS output power plus configured UPS losses (W)."),
    dep_num("sortie_w", "nut.energy.power.output", "Calibrated UPS output power", "$.sortie_w", "W", "power",
            "Calibrated UPS output power over the sliding window (W)."),
    dep_num("serveur_w", "nut.energy.power.server", "Reference server power", "$.serveur_w", "W", "power",
            "Reference server active power (W) over the sliding window.", nullable=True),
    dep_num("autres_w", "nut.energy.power.others", "Other devices power", "$.autres_w", "W", "power",
            "Estimated power consumed by other devices on the UPS (output minus reference server, W).", nullable=True),
    dep_num("total_u95_w", "nut.energy.power.uncertainty", "Power uncertainty (95%)", "$.total_u95_w", "W", "power",
            "95% confidence uncertainty on total UPS power (W)."),
    dep_num("brute_w", "nut.energy.power.raw", "Raw UPS power estimate", "$.onduleur_brute_w", "W", "power",
            "Raw uncalibrated UPS power reading (W)."),
    dep_num("calibre", "nut.energy.calibration.state", "Calibration state", "$.calibration.calibre", "", "health",
            "1 when linear regression calibration converged, 0 while uncalibrated.",
            vt="UNSIGNED", bool_to_dec=True, vm="NUT Energy calibration", trends="0"),
    dep_num("calib_pts", "nut.energy.calibration.points", "Calibration points", "$.calibration.points", "", "application",
            "Number of 1-minute samples accumulated for auto-calibration.", vt="UNSIGNED"),
    dep_num("calib_scale", "nut.energy.calibration.scale", "Calibration scale factor", "$.calibration.facteur_echelle", "", "application",
            "Regression scale factor between raw UPS estimate and reference server power."),
    dep_num("kwh_total_day", "nut.energy.kwh.total.day", "Energy today (total)", "$.compteurs.kwh.total_jour", "kWh", "power",
            "Total UPS energy integrated since midnight (kWh)."),
    dep_num("kwh_total_month", "nut.energy.kwh.total.month", "Energy this month (total)", "$.compteurs.kwh.total_mois", "kWh", "power",
            "Total UPS energy integrated since the start of the month (kWh)."),
    dep_num("kwh_total_cumul", "nut.energy.kwh.total.cumulative", "Energy cumulative (total)", "$.compteurs.kwh.total_cumul", "kWh", "power",
            "Cumulative total UPS energy since counters started (kWh)."),
    dep_num("kwh_srv_day", "nut.energy.kwh.server.day", "Energy today (server)", "$.compteurs.kwh.serveur_jour", "kWh", "power",
            "Reference server energy integrated since midnight (kWh)."),
    dep_num("kwh_oth_day", "nut.energy.kwh.others.day", "Energy today (other devices)", "$.compteurs.kwh.autres_jour", "kWh", "power",
            "Other devices energy integrated since midnight (kWh)."),
    dep_num("proj_kwh", "nut.energy.kwh.month.projected", "Projected monthly energy", "$.compteurs.projection_mois_kwh", "kWh", "power",
            "Projected full-month energy consumption based on monthly average power (kWh)."),
    dep_num("avg_day_w", "nut.energy.power.avg.day", "Average power today", "$.compteurs.puissance_moyenne_jour_w", "W", "power",
            "Average total UPS power today (W).", nullable=True),
    dep_num("avg_month_w", "nut.energy.power.avg.month", "Average power this month", "$.compteurs.puissance_moyenne_mois_w", "W", "power",
            "Average total UPS power this month (W)."),
    dep_num("gaps_s", "nut.energy.gaps", "Integration gaps", "$.compteurs.trous_s", "s", "health",
            "Total seconds skipped during integration due to missing readings (s)."),
    dep_num("cost_d1", "nut.energy.cost.day.tier1", "Cost today (tier 1)", "$.cout.jour_tranche1", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Estimated energy cost today at tier 1 rate (taxes included)."),
    dep_num("cost_d2", "nut.energy.cost.day.tier2", "Cost today (tier 2)", "$.cout.jour_tranche2", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Estimated energy cost today at tier 2 marginal rate (taxes included)."),
    dep_num("cost_m1", "nut.energy.cost.month.tier1", "Cost this month (tier 1)", "$.cout.mois_tranche1", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Estimated energy cost this month at tier 1 rate (taxes included)."),
    dep_num("cost_m2", "nut.energy.cost.month.tier2", "Cost this month (tier 2)", "$.cout.mois_tranche2", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Estimated energy cost this month at tier 2 marginal rate (taxes included)."),
    dep_num("cost_p1", "nut.energy.cost.projected.tier1", "Projected monthly cost (tier 1)", "$.cout.projection_mois_tranche1", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Projected monthly electricity cost at tier 1 rate (taxes included)."),
    dep_num("cost_p2", "nut.energy.cost.projected.tier2", "Projected monthly cost (tier 2)", "$.cout.projection_mois_tranche2", M("{$NUT.ENERGY.CURRENCY}"), "business",
            "Projected monthly electricity cost at tier 2 marginal rate (taxes included)."),
]

GRAPHS = [
    {
        "uuid": uid("graph/power"),
        "name": "NUT Energy: Power breakdown (W)",
        "graph_items": [
            {"color": "1A7C11", "item": {"host": T, "key": "nut.energy.power.total"}},
            {"color": "2774A4", "item": {"host": T, "key": "nut.energy.power.server"}},
            {"color": "F63100", "item": {"host": T, "key": "nut.energy.power.others"}},
        ],
    },
    {
        "uuid": uid("graph/energy"),
        "name": "NUT Energy: Daily and monthly consumption (kWh)",
        "graph_items": [
            {"color": "1A7C11", "item": {"host": T, "key": "nut.energy.kwh.total.day"}},
            {"color": "2774A4", "item": {"host": T, "key": "nut.energy.kwh.total.month"}},
            {"color": "A54F10", "item": {"host": T, "key": "nut.energy.kwh.month.projected"}},
        ],
    },
    {
        "uuid": uid("graph/cost"),
        "name": "NUT Energy: Projected monthly cost",
        "graph_items": [
            {"color": "1A7C11", "item": {"host": T, "key": "nut.energy.cost.projected.tier1"}},
            {"color": "F63100", "item": {"host": T, "key": "nut.energy.cost.projected.tier2"}},
        ],
    },
]


def build_template() -> dict:
    tpl = {
        "uuid": uid("template"),
        "template": T,
        "name": T,
        "description": (
            "Monitors calibrated UPS power breakdown (total, reference server, other devices), "
            "integrated energy (kWh) and tiered electricity cost from a versioned JSON contract file "
            "read natively by Zabbix agent (vfs.file.contents + vfs.file.time).\n\n"
            f"Author: {AUTHOR}\nLicense: MIT\nTemplate version: {TEMPLATE_VERSION}"
        ),
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": sorted([I_MASTER, I_MTIME, I_OK] + METRICS, key=lambda x: x["key"]),
        "tags": tags(("class", "power"), ("target", "nut"), ("target", "energy")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "valuemaps": [
            {"uuid": uid("valuemap/status"), "name": "NUT Energy status", "mappings": [
                {"value": "0", "newvalue": "Error"}, {"value": "1", "newvalue": "OK"}]},
            {"uuid": uid("valuemap/calibration"), "name": "NUT Energy calibration", "mappings": [
                {"value": "0", "newvalue": "Uncalibrated"}, {"value": "1", "newvalue": "Calibrated"}]},
        ],
    }
    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
            "templates": [tpl],
            "graphs": GRAPHS,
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
    return yaml.dump(build_template(), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096,
                     default_flow_style=False)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render()
    if a.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT} is stale", file=sys.stderr)
            return 1
        print(f"{OUTPUT} is up to date")
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"written {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
