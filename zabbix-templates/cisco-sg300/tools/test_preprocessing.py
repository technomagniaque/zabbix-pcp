#!/usr/bin/env python3
"""Preprocessing tests for template_cisco_sg300_snmp.yaml.

    python3 tools/test_preprocessing.py

Runs every JavaScript step of the template (ES5, as in the Duktape engine embedded in Zabbix)
with Node.js, or with the 'dukpy' module when Node.js is missing, on sample SNMP walks shaped
like those of a Cisco SG300-10P (firmware 1.4.11.5). Then it simulates each discovery rule
(Python model of "SNMP walk to JSON" + the JavaScript step + the LLD filter with the default
macros) and checks that every "SNMP walk value" step of every item and discovered prototype
finds its OID in the walk of its master item.

Exit code 0 when everything passes, 1 on failure, 0 with a warning when no JavaScript engine
is available (the JavaScript checks are then skipped).

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


# --------------------------------------------------------------------------
# Sample walks (Zabbix walk[] text format). Values from an SG300-10P; serial number replaced.
# --------------------------------------------------------------------------
def lines(pairs) -> str:
    return "\n".join(f".{o} = {v}" for o, v in pairs)


IFNAMES = [(49 + i, f"gi{i + 1}") for i in range(10)] + [(1000 + i, f"Po{i + 1}") for i in range(8)]

SAMPLE = {
    gen.C.k("cpu.get"): lines([
        ("1.3.6.1.4.1.9.6.1.101.1.6.0", "INTEGER: 1"),
        ("1.3.6.1.4.1.9.6.1.101.1.7.0", "INTEGER: 99"),
        ("1.3.6.1.4.1.9.6.1.101.1.8.0", "INTEGER: 84"),
        ("1.3.6.1.4.1.9.6.1.101.1.9.0", "INTEGER: 81"),
    ]),
    # SG300-10P: four fan slots, all notPresent(5), no power supply table.
    gen.C.k("env.get"): lines(
        [(f"1.3.6.1.4.1.9.6.1.101.83.1.1.1.1.{67109249 + i}", f"INTEGER: {67109249 + i}") for i in range(4)]
        + [(f"1.3.6.1.4.1.9.6.1.101.83.1.1.1.2.{67109249 + i}", f'STRING: "fan{i + 1}_unit1"') for i in range(4)]
        + [(f"1.3.6.1.4.1.9.6.1.101.83.1.1.1.3.{67109249 + i}", "INTEGER: 5") for i in range(4)]
    ),
    gen.C.k("poe.get"): lines(
        [(f"1.3.6.1.2.1.105.1.1.1.3.1.{p}", "INTEGER: 1") for p in range(49, 57)]
        + [(f"1.3.6.1.2.1.105.1.1.1.6.1.{p}", "INTEGER: " + {50: "3", 56: "2"}.get(p, "6")) for p in range(49, 57)]
        + [(f"1.3.6.1.2.1.105.1.1.1.10.1.{p}", "INTEGER: " + ("3" if p == 50 else "1")) for p in range(49, 57)]
        + [("1.3.6.1.2.1.105.1.3.1.1.2.1", "Gauge32: 62"), ("1.3.6.1.2.1.105.1.3.1.1.3.1", "INTEGER: 1"),
           ("1.3.6.1.2.1.105.1.3.1.1.4.1", "Gauge32: 3"), ("1.3.6.1.2.1.105.1.3.1.1.5.1", "INTEGER: 95")]
        + [(f"1.3.6.1.2.1.31.1.1.1.1.{i}", f'STRING: "{n}"') for i, n in IFNAMES]
    ),
    gen.C.k("poe.port.get"): lines(
        [(f"1.3.6.1.4.1.9.6.1.101.108.1.1.3.1.{p}", "INTEGER: " + ("53000" if p == 50 else "0")) for p in range(49, 57)]
        + [(f"1.3.6.1.4.1.9.6.1.101.108.1.1.4.1.{p}", "INTEGER: " + ("67" if p == 50 else "0")) for p in range(49, 57)]
        + [(f"1.3.6.1.4.1.9.6.1.101.108.1.1.5.1.{p}", "INTEGER: " + ("3500" if p == 50 else "0")) for p in range(49, 57)]
    ),
    gen.C.k("if.walk"): lines(
        [(f"1.3.6.1.2.1.31.1.1.1.1.{i}", f'STRING: "{n}"') for i, n in IFNAMES]
        + [(f"1.3.6.1.2.1.31.1.1.1.18.{i}", 'STRING: ""') for i, _ in IFNAMES]
        + [(f"1.3.6.1.2.1.2.2.1.3.{i}", "INTEGER: " + ("6" if i < 1000 else "161")) for i, _ in IFNAMES]
        + [(f"1.3.6.1.2.1.2.2.1.7.{i}", "INTEGER: 1") for i, _ in IFNAMES]
        + [(f"1.3.6.1.2.1.2.2.1.8.{i}", "INTEGER: " + ("1" if i in (50, 55, 57) else "2")) for i, _ in IFNAMES]
        + [(f"1.3.6.1.2.1.31.1.1.1.15.{i}", "Gauge32: 1000") for i, _ in IFNAMES]
        + [(f"1.3.6.1.2.1.10.7.2.1.19.{i}", "INTEGER: " + ("2" if i in (55, 57) else "3" if i < 1000 else "1"))
           for i, _ in IFNAMES]
    ),
    gen.C.k("entity.walk"): lines(
        [("1.3.6.1.2.1.47.1.1.1.1.2.67108992", 'STRING: "SG300-10P 10-Port Gigabit PoE Managed Switch"'),
         ("1.3.6.1.2.1.47.1.1.1.1.5.67108992", "INTEGER: 3"),
         ("1.3.6.1.2.1.47.1.1.1.1.7.67108992", 'STRING: "1"'),
         ("1.3.6.1.2.1.47.1.1.1.1.8.67108992", 'STRING: "V02"'),
         ("1.3.6.1.2.1.47.1.1.1.1.9.67108992", 'STRING: "1.3.5.06"'),
         ("1.3.6.1.2.1.47.1.1.1.1.10.67108992", 'STRING: "1.4.11.5"'),
         ("1.3.6.1.2.1.47.1.1.1.1.11.67108992", 'STRING: "SERIAL0000"'),
         ("1.3.6.1.2.1.47.1.1.1.1.13.67108992", 'STRING: "SRW2008P-K9"'),
         ("1.3.6.1.2.1.47.1.1.1.1.2.67109120", 'STRING: "gi1"'),
         ("1.3.6.1.2.1.47.1.1.1.1.5.67109120", "INTEGER: 10"),
         ("1.3.6.1.2.1.47.1.1.1.1.7.67109120", 'STRING: "gi1"')]
    ),
}

# Synthetic environment walk of a model with one fan and two power supply slots (one empty).
SAMPLE_ENV_FULL = lines([
    ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.2.67109249", 'STRING: "fan1_unit1"'),
    ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.3.67109249", "INTEGER: 1"),
    ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.2.67109250", 'STRING: "fan2_unit1"'),
    ("1.3.6.1.4.1.9.6.1.101.83.1.1.1.3.67109250", "INTEGER: 5"),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.2.67109185", 'STRING: "ps1_unit1"'),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.3.67109185", "INTEGER: 1"),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.4.67109185", "INTEGER: 2"),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.2.67109186", 'STRING: "ps2_unit1"'),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.3.67109186", "INTEGER: 5"),
    ("1.3.6.1.4.1.9.6.1.101.83.1.2.1.4.67109186", "INTEGER: 1"),
])


# --------------------------------------------------------------------------
# Models of the Zabbix preprocessing steps
# --------------------------------------------------------------------------
def parse_walk(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\.?(\S+) = (?:([A-Za-z0-9-]+): )?(.*)$", line)
        if m:
            o, typ, val = m.groups()
            if typ == "STRING" and val.startswith('"') and val.endswith('"'):
                val = val[1:-1]
            out[o] = val
    return out


def walk_to_json(text: str, params: list[str]) -> str:
    """Python model of "SNMP walk to JSON" (rows merged by index, in walk order)."""
    rows: dict[str, dict] = {}
    order: list[str] = []
    walked = parse_walk(text)
    for macro, prefix, _fmt in (params[i:i + 3] for i in range(0, len(params), 3)):
        for o, val in walked.items():
            if o.startswith(prefix + "."):
                idx = o[len(prefix) + 1:]
                if idx not in rows:
                    rows[idx] = {"{#SNMPINDEX}": idx}
                    order.append(idx)
                rows[idx][macro] = val
    return json.dumps([rows[i] for i in order])


def js_engine():
    node = shutil.which("node")
    if node:
        def run(script: str, value: str):
            prog = ("const value = require('fs').readFileSync(0, 'utf8');\n"
                    "const f = function (value) {\n" + script + "\n};\n"
                    "try { process.stdout.write(JSON.stringify({ok: f(value)})); }\n"
                    "catch (e) { process.stdout.write(JSON.stringify({error: String(e)})); }\n")
            res = subprocess.run([node, "-e", prog], input=value, capture_output=True, text=True, check=True)
            out = json.loads(res.stdout)
            if "error" in out:
                raise RuntimeError(out["error"])
            return out["ok"]
        return "node " + subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip(), run
    try:
        import dukpy
    except ImportError:
        return None, None

    def run(script: str, value: str):
        return dukpy.evaljs("var f = function (value) {\n" + script + "\n}; f(dukpy.value);", value=value)
    return "dukpy (Duktape)", run


def subst(s: str, row: dict) -> str:
    for k, v in row.items():
        s = s.replace(k, str(v))
    return s


def user_macro(name: str, defaults: dict[str, str]) -> str:
    return defaults[re.sub(r":.*\}$", "}", name)]


def lld_rows(rule: dict, master_text: str, run_js, defaults: dict[str, str]) -> list[dict]:
    value = master_text
    for st in rule["preprocessing"]:
        if st["type"] == "SNMP_WALK_TO_JSON":
            value = walk_to_json(value, st["parameters"])
        elif st["type"] == "JAVASCRIPT":
            if run_js is None:
                return []
            value = run_js(st["parameters"][0], value)
    rows = json.loads(value)
    kept = []
    for r in rows:
        ok = True
        for c in rule.get("filter", {}).get("conditions", []):
            regex = user_macro(c["value"], defaults) if c["value"].startswith("{$") else c["value"]
            hit = re.search(regex, str(r.get(c["macro"], ""))) is not None
            if (c.get("operator") == "NOT_MATCHES_REGEX") == hit:
                ok = False
        if ok:
            kept.append(r)
    return kept


def check_walk_values(obj: dict, row: dict, samples: dict[str, str], what: str) -> None:
    master = obj.get("master_item", {}).get("key")
    if master not in samples:
        return
    walked = parse_walk(samples[master])
    for st in obj.get("preprocessing", []):
        if st["type"] == "SNMP_WALK_VALUE":
            o = subst(st["parameters"][0], row)
            if o not in walked and not st.get("error_handler"):
                err(f"{what}: {o} not in the walk of {master}")


# --------------------------------------------------------------------------
# Tests
# --------------------------------------------------------------------------
def main() -> int:
    tpl = yaml.safe_load(gen.OUTPUT.read_text(encoding="utf-8"))["zabbix_export"]["templates"][0]
    defaults = {m["macro"]: m["value"] for m in tpl["macros"]}
    rules = {r["key"]: r for r in tpl["discovery_rules"]}
    engine, run_js = js_engine()
    if run_js is None:
        print("  WARNING: neither node nor dukpy available: JavaScript tests skipped")
    else:
        print(f"  JavaScript engine: {engine}")

    # 1. PoE port discovery: names from ifName, sorted, fallback name, empty walk.
    port_rule = rules[gen.C.k("poe.port.discovery")]
    if run_js:
        rows = lld_rows(port_rule, SAMPLE[gen.C.k("poe.get")], run_js, defaults)
        got = [(r["{#SNMPINDEX}"], r["{#IFNAME}"], r["{#PSE.GROUP}"], r["{#IFINDEX}"]) for r in rows]
        exp = [(f"1.{p}", f"gi{p - 48}", "1", str(p)) for p in range(49, 57)]
        if got != exp:
            err(f"PoE port discovery: {got} != {exp}")
        for r in rows:
            if sorted(r) != sorted(gen.JS_POE_PORTS_MACROS):
                err(f"PoE port discovery: row macros {sorted(r)} != {sorted(gen.JS_POE_PORTS_MACROS)}")
        js = port_rule["preprocessing"][1]["parameters"][0]
        odd = json.dumps([{"{#SNMPINDEX}": "2.7", "{#POE.ADMIN}": "1"},
                          {"{#SNMPINDEX}": "1.10", "{#POE.ADMIN}": "1"},
                          {"{#SNMPINDEX}": "1.9", "{#POE.ADMIN}": "2"},
                          {"{#SNMPINDEX}": "9", "{#IF.NAME}": "gi9"},
                          {"{#SNMPINDEX}": "5", "{#POE.ADMIN}": "1"}])
        got = [(r["{#SNMPINDEX}"], r["{#IFNAME}"]) for r in json.loads(run_js(js, odd))]
        if got != [("1.9", "gi9"), ("1.10", "PoE 1/10"), ("2.7", "PoE 2/7")]:
            err(f"PoE port discovery (numeric sort, fallback name, malformed index): {got}")
        if run_js(js, "[]") != "[]":
            err("PoE port discovery of an empty walk is not []")

        # 2. PoE budget usage.
        util = next(p for p in rules[gen.C.k("poe.pse.discovery")]["item_prototypes"]
                    if p["key"] == gen.C.k("poe.pse.util[{#SNMPINDEX}]"))
        js = util["preprocessing"][0]["parameters"][0]
        v = run_js(subst(js, {"{#SNMPINDEX}": "1"}), SAMPLE[gen.C.k("poe.get")])
        if abs(float(v) - 4.84) > 0.001:
            err(f"PoE budget usage = {v}, expected 4.84 (3 W / 62 W)")
        zero = SAMPLE[gen.C.k("poe.get")].replace("105.1.3.1.1.2.1 = Gauge32: 62", "105.1.3.1.1.2.1 = Gauge32: 0")
        if float(run_js(subst(js, {"{#SNMPINDEX}": "1"}), zero)) != 0:
            err("PoE budget usage with a nominal power of 0 is not 0")
        try:
            run_js(subst(js, {"{#SNMPINDEX}": "2"}), SAMPLE[gen.C.k("poe.get")])
            err("PoE budget usage of a missing PSE did not throw")
        except Exception:  # noqa: BLE001 - engine-specific exception types
            pass
        # Index 1 must not match a PSE 11 line.
        eleven = SAMPLE[gen.C.k("poe.get")].replace(".105.1.3.1.1.4.1 =", ".105.1.3.1.1.4.11 =")
        try:
            run_js(subst(js, {"{#SNMPINDEX}": "1"}), eleven)
            err("PoE budget usage of PSE 1 used the value of PSE 11")
        except Exception:  # noqa: BLE001
            pass

    # 3. Environment discovery: fanless SG300-10P discovers nothing; a full sample keeps the
    #    present fan and power supply only.
    fan_rule, psu_rule = rules[gen.C.k("fan.discovery")], rules[gen.C.k("psu.discovery")]
    if lld_rows(fan_rule, SAMPLE[gen.C.k("env.get")], run_js, defaults):
        err("fan discovery on a fanless SG300-10P is not empty")
    if lld_rows(psu_rule, SAMPLE[gen.C.k("env.get")], run_js, defaults):
        err("power supply discovery without rlEnvMonSupplyStatusTable is not empty")
    fans = lld_rows(fan_rule, SAMPLE_ENV_FULL, run_js, defaults)
    psus = lld_rows(psu_rule, SAMPLE_ENV_FULL, run_js, defaults)
    if [r["{#FAN.DESCR}"] for r in fans] != ["fan1_unit1"]:
        err(f"fan discovery: {fans}")
    if [r["{#PSU.DESCR}"] for r in psus] != ["ps1_unit1"]:
        err(f"power supply discovery: {psus}")

    # A model without PoE only answers with ifName: Zabbix makes "SNMP walk to JSON" fail when no row is found.
    step = rules[gen.C.k("poe.pse.discovery")]["preprocessing"][0]
    if (step.get("error_handler"), step.get("error_handler_params")) != ("CUSTOM_VALUE", "[]"):
        err("PoE PSE discovery is unsupported on a model without PoE")
    if run_js:
        no_poe = "\n".join(x for x in SAMPLE[gen.C.k("poe.get")].splitlines() if ".105.1." not in x)
        if lld_rows(port_rule, no_poe, run_js, defaults):
            err("PoE port discovery on a model without PoE is not empty")

    # 4. Interfaces: Ethernet ports only by default (LAGs have ifType 161).
    if_rows = lld_rows(rules[gen.C.k("if.discovery")], SAMPLE[gen.C.k("if.walk")], run_js, defaults)
    if [r["{#IFNAME}"] for r in if_rows] != [f"gi{i}" for i in range(1, 11)]:
        err(f"interface discovery: {[r['{#IFNAME}'] for r in if_rows]}")
    ent_rows = lld_rows(rules[gen.C.k("chassis.discovery")], SAMPLE[gen.C.k("entity.walk")], run_js, defaults)
    if [r["{#SNMPINDEX}"] for r in ent_rows] != ["67108992"]:
        err(f"chassis discovery: {ent_rows}")

    # 5. Every SNMP walk value step finds its OID in the walk of its master item.
    samples = dict(SAMPLE)
    n = 0
    for it in tpl["items"]:
        check_walk_values(it, {}, samples, f"item {it['key']}")
        n += 1
    env_full = dict(samples, **{gen.C.k("env.get"): SAMPLE_ENV_FULL})
    for key, rule in rules.items():
        smp = env_full if key in (gen.C.k("fan.discovery"), gen.C.k("psu.discovery")) else samples
        rows = lld_rows(rule, smp[rule["master_item"]["key"]], run_js, defaults)
        if not rows and run_js:
            err(f"{key}: no row discovered from the sample walk")
        for row in rows:
            for p in rule["item_prototypes"]:
                check_walk_values(p, row, smp, f"prototype {subst(p['key'], row)}")
                n += 1
    print(f"  SNMP walk value steps checked: {n} items / discovered items")

    if errors:
        for e in errors:
            print("ERROR:", e, file=sys.stderr)
        return 1
    print("OK: preprocessing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
