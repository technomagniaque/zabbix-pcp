#!/usr/bin/env python3
"""Static checks and preprocessing tests for template_rmon_snmp.yaml.

    python3 tools/validate_template.py [--mib-dir DIR] [template.yaml]

Checks:
  1. YAML syntax, zabbix_export.version, one template.
  2. Every uuid is a 32-hex-digit UUIDv4 and unique in the file.
  3. Item keys unique; master items, graph items, trigger functions and dependencies resolve.
  4. Every user macro used is defined by the template; every LLD macro used by a prototype
     is produced by the discovery JavaScript.
  5. Every OID used is declared in tools/generate_template.py (OIDS); with --mib-dir, the
     declared OIDs are checked against RMON-MIB, HC-RMON-MIB and IF-MIB files.
  6. The JavaScript preprocessing steps run in Duktape (the engine embedded in Zabbix) on
     sample SNMP walks (needs the 'dukpy' module; skipped with a warning otherwise).
  7. The YAML file is identical to what tools/generate_template.py produces.

Exit status 0 when every check passes.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
LLD_MACRO_RE = re.compile(r"\{#([A-Z0-9_.]+)\}")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
OID_RE = re.compile(r"(?<![\d.])1\.3\.6\.1\.[\d.]*\d")

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def walk(node, path=""):
    if isinstance(node, dict):
        for k_, v in node.items():
            yield from walk(v, f"{path}/{k_}")
        yield path, node
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def check_structure(data: dict) -> dict:
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"zabbix_export.version is {zx.get('version')!r}, expected {gen.EXPORT_VERSION!r}")
    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        err(f"expected exactly one template, found {len(tpls)}")
        return {}
    tpl = tpls[0]

    # 2. UUIDs
    seen: dict[str, str] = {}
    for path, node in walk(zx):
        if "uuid" in node:
            u = str(node["uuid"])
            if not UUID_RE.match(u):
                err(f"{path}: invalid UUIDv4 {u!r}")
            if u in seen:
                err(f"{path}: duplicate uuid {u} (also {seen[u]})")
            seen[u] = path
    print(f"  uuids: {len(seen)} unique UUIDv4")

    # 3. keys and references
    name = tpl["template"]
    items = {i["key"]: i for i in tpl.get("items", [])}
    protos: dict[str, dict] = {}
    for rule in tpl.get("discovery_rules", []):
        for p in rule.get("item_prototypes", []):
            if p["key"] in protos or p["key"] in items:
                err(f"duplicate item key {p['key']}")
            protos[p["key"]] = p
    all_keys = set(items) | set(protos)
    if len(items) != len(tpl.get("items", [])):
        err("duplicate template item key")
    for path, node in walk(zx):
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in items:
            err(f"{path}: master item {mi.get('key')} is not a template item")
        it = node.get("item")
        if isinstance(it, dict) and "key" in it:
            if it.get("host") != name:
                err(f"{path}: graph item host {it.get('host')!r} != {name!r}")
            if it["key"] not in all_keys:
                err(f"{path}: graph item {it['key']} does not exist")
    triggers = []
    for i in tpl.get("items", []):
        triggers += [(t, False) for t in i.get("triggers", [])]
    for rule in tpl.get("discovery_rules", []):
        for p in rule.get("item_prototypes", []):
            triggers += [(t, True) for t in p.get("trigger_prototypes", [])]
        triggers += [(t, True) for t in rule.get("trigger_prototypes", [])]
    exprs = {}
    for t, is_proto in triggers:
        for field in ("expression", "recovery_expression"):
            e = t.get(field, "")
            for host, key in FUNC_REF_RE.findall(e):
                if host != name:
                    err(f"trigger {t['name']!r}: host {host!r} != {name!r}")
                if key not in all_keys:
                    err(f"trigger {t['name']!r}: item {key} does not exist")
                if key in protos and not is_proto:
                    err(f"trigger {t['name']!r} uses prototype {key}")
        exprs[(t["name"], t["expression"], t.get("recovery_expression", ""))] = t
    for t, _ in triggers:
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"], d.get("recovery_expression", "")) not in exprs:
                err(f"trigger {t['name']!r}: dependency {d['name']!r} not found")
    print(f"  items: {len(items)}, item prototypes: {len(protos)}, triggers + prototypes: {len(triggers)}")
    return tpl


def check_macros(tpl: dict) -> None:
    defined = {m["macro"] for m in tpl.get("macros", [])}
    used = set()
    for s_ in strings(tpl):
        for m in USER_MACRO_RE.findall(s_):
            used.add("{$" + m + "}")
    for m in sorted(used - defined):
        err(f"user macro {m} is used but not defined in the template")
    for m in sorted(defined - used):
        print(f"  note: macro {m} is defined but only documented (not referenced)")
    produced = set(LLD_MACRO_RE.findall(gen.JS_DISCOVERY.split("var row = {", 1)[1]))
    produced |= {"SNMPINDEX"}
    cols = re.search(r"var COLS = \{(.*?)\};", gen.JS_DISCOVERY, re.S).group(1)
    produced |= {"RMON.OID." + c for c in re.findall(r"'([A-Z0-9]+)':", cols)}
    for rule in tpl.get("discovery_rules", []):
        for sect in ("item_prototypes", "trigger_prototypes", "graph_prototypes"):
            for s_ in strings(rule.get(sect, [])):
                for m in LLD_MACRO_RE.findall(s_):
                    if m not in produced:
                        err(f"LLD macro {{#{m}}} used in {sect} is not produced by the discovery script")
        for c in rule.get("filter", {}).get("conditions", []):
            if LLD_MACRO_RE.findall(c["macro"])[0] not in produced:
                err(f"filter macro {c['macro']} is not produced")
    print(f"  user macros: {len(used)} used / {len(defined)} defined; LLD macros produced: {len(produced)}")


def check_oids(tpl: dict, mib_dir: Path | None) -> None:
    declared = {v[0] for v in gen.OIDS.values()}
    roots = declared | {gen.ETHER_STATS_ENTRY, gen.ETHER_STATS_HC_ENTRY}
    found = set()
    for s_ in strings(tpl):
        for o in OID_RE.findall(s_):
            found.add(o)
            if o not in roots and not any(o.startswith(d + ".") for d in declared):
                err(f"OID {o} is not declared in OIDS")
    print(f"  OIDs referenced: {len(found)}, all declared")
    if not mib_dir:
        return
    mibs = {}
    for f in mib_dir.iterdir():
        mibs[f.name] = f.read_text(errors="replace")
    text = "\n".join(mibs.values())
    defs2: dict[str, tuple[str, str]] = {}
    for m in re.finditer(r"^\s*([a-z][\w-]*)\s+(?:OBJECT-TYPE|MODULE-IDENTITY|OBJECT-IDENTITY)\b", text, re.M):
        a_ = re.compile(r"::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}").search(text, m.end())
        if a_:
            defs2.setdefault(m.group(1), (a_.group(1), a_.group(2)))
    for nm, parent, arc in re.findall(r"^\s*([a-z][\w-]*)\s+OBJECT IDENTIFIER\s*::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}",
                                      text, re.M):
        defs2.setdefault(nm, (parent, arc))
    base = {"mib-2": "1.3.6.1.2.1", "interfaces": "1.3.6.1.2.1.2", "rmon": "1.3.6.1.2.1.16"}

    def resolve(nm, depth=0):
        if nm in base:
            return base[nm]
        if nm not in defs2 or depth > 20:
            return None
        parent, arc = defs2[nm]
        p = resolve(parent, depth + 1)
        return f"{p}.{arc}" if p else None

    for nm, (o, mib, syntax) in gen.OIDS.items():
        r = resolve(nm)
        if r is None:
            err(f"{nm}: not found in the MIB files of {mib_dir}")
        elif r != o:
            err(f"{nm}: declared {o}, MIB says {r}")
        m = re.search(rf"^\s*{nm}\s+OBJECT-TYPE\s+SYNTAX\s+([\w ]+?)\s*(?:\(|\n)", text, re.M)
        if m and syntax.split()[0] not in m.group(1):
            err(f"{nm}: declared syntax {syntax}, MIB says {m.group(1)}")
    print(f"  OIDs checked against MIB files in {mib_dir}: {len(gen.OIDS)}")


# --------------------------------------------------------------------------
# Preprocessing tests (Duktape)
# --------------------------------------------------------------------------
def walk_to_json(text: str, params: list[str]) -> str:
    """Python model of Zabbix "SNMP walk to JSON" (src/libs/zbxpreproc/preproc_snmp.c)."""
    triplets = [params[i:i + 3] for i in range(0, len(params), 3)]
    rows: dict[str, dict] = {}
    order: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^(\S+) = (?:([A-Za-z0-9-]+): )?(.*)$", line)
        if not m:
            continue
        o, typ, val = m.groups()
        if typ == "STRING" and val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        for macro, prefix, _fmt in triplets:
            p = prefix if prefix.startswith(".") else "." + prefix
            if o.startswith(p + "."):
                idx = o[len(p) + 1:]
                if idx not in rows:
                    rows[idx] = {"{#SNMPINDEX}": idx}
                    order.append(idx)
                rows[idx][macro] = val
    return json.dumps([rows[i] for i in order])


def run_js(script: str, value: str):
    import dukpy
    wrapper = "var f = function (value) {\n" + script + "\n}; f(dukpy.value);"
    return dukpy.evaljs(wrapper, value=value)


SAMPLE_DISCO_HC = "\n".join([
    ".1.3.6.1.2.1.16.1.1.1.2.1 = OID: .1.3.6.1.2.1.2.2.1.1.3",
    ".1.3.6.1.2.1.16.1.1.1.2.2 = OID: .1.3.6.1.2.1.2.2.1.1.1",
    ".1.3.6.1.2.1.16.1.1.1.2.7 = OID: .1.3.6.1.4.1.9999.1",
    ".1.3.6.1.2.1.16.1.1.1.20.1 = STRING: \"monitor\"",
    ".1.3.6.1.2.1.16.1.1.1.20.2 = STRING: \"monitor\"",
    ".1.3.6.1.2.1.16.1.1.1.20.7 = STRING: \"\"",
    ".1.3.6.1.2.1.16.1.1.1.21.1 = INTEGER: 1",
    ".1.3.6.1.2.1.16.1.1.1.21.2 = INTEGER: 1",
    ".1.3.6.1.2.1.16.1.1.1.21.7 = INTEGER: 4",
    ".1.3.6.1.2.1.16.1.7.1.4.1 = Counter64: 123456789012",
    ".1.3.6.1.2.1.31.1.1.1.1.1 = STRING: \"Ethernet1\"",
    ".1.3.6.1.2.1.31.1.1.1.1.3 = STRING: \"Ethernet3\"",
    ".1.3.6.1.2.1.2.2.1.2.1 = STRING: \"port 1\"",
    ".1.3.6.1.2.1.2.2.1.2.3 = STRING: \"port 3\"",
    ".1.3.6.1.2.1.31.1.1.1.18.3 = STRING: \"uplink\"",
    ".1.3.6.1.2.1.31.1.1.1.15.1 = Gauge32: 0",
    ".1.3.6.1.2.1.31.1.1.1.15.3 = Gauge32: 10000",
    ".1.3.6.1.2.1.2.2.1.5.1 = Gauge32: 100000000",
    ".1.3.6.1.2.1.2.2.1.5.3 = Gauge32: 4294967295",
])

SAMPLE_STATS = "\n".join(
    [f".1.3.6.1.2.1.16.1.1.1.{c}.1 = Counter32: {c * 10}" for c in range(3, 20)]
    + [".1.3.6.1.2.1.16.1.1.1.2.1 = OID: .1.3.6.1.2.1.2.2.1.1.3",
       ".1.3.6.1.2.1.16.1.1.1.20.1 = STRING: \"monitor\"",
       ".1.3.6.1.2.1.16.1.1.1.21.1 = INTEGER: 1"]
    + [f".1.3.6.1.2.1.16.1.1.1.{c}.2 = Counter32: {c}" for c in range(3, 20)]
    + [".1.3.6.1.2.1.16.1.7.1.4.1 = Counter64: 18446744073709551615"]
)


def check_preprocessing(tpl: dict) -> None:
    try:
        import dukpy  # noqa: F401
    except ImportError:
        print("  WARNING: dukpy not installed (pip install dukpy): JavaScript tests skipped")
        return
    rule = tpl["discovery_rules"][0]
    steps = rule["preprocessing"]
    lld_in = walk_to_json(SAMPLE_DISCO_HC, steps[0]["parameters"])
    out = json.loads(run_js(steps[1]["parameters"][0], lld_in))
    byidx = {r["{#SNMPINDEX}"]: r for r in out}
    exp = {
        "1": {"{#IFNAME}": "Ethernet3", "{#IFINDEX}": "3", "{#IFALIAS}": "uplink", "{#IFSPEED}": "10000000000",
              "{#RMON.COUNTER.BITS}": "64", "{#RMON.OID.OCTETS}": "1.3.6.1.2.1.16.1.7.1.4.1",
              "{#RMON.OID.PKTS}": "1.3.6.1.2.1.16.1.7.1.2.1", "{#RMON.OID.P1024}": "1.3.6.1.2.1.16.1.7.1.16.1",
              "{#RMON.STATUS}": "1", "{#RMON.OWNER}": "monitor"},
        "2": {"{#IFNAME}": "Ethernet1", "{#IFINDEX}": "1", "{#IFSPEED}": "100000000",
              "{#RMON.COUNTER.BITS}": "32", "{#RMON.OID.OCTETS}": "1.3.6.1.2.1.16.1.1.1.4.2",
              "{#RMON.OID.PKTS}": "1.3.6.1.2.1.16.1.1.1.5.2", "{#RMON.OID.P64}": "1.3.6.1.2.1.16.1.1.1.14.2"},
        "7": {"{#IFNAME}": "etherStats.7", "{#IFINDEX}": "", "{#IFSPEED}": "0",
              "{#IFSPEED.LIMIT}": "999999999999999", "{#RMON.STATUS}": "4"},
    }
    if [r["{#SNMPINDEX}"] for r in out] != ["1", "2", "7"]:
        err(f"discovery: unexpected rows {[r['{#SNMPINDEX}'] for r in out]}")
    for idx, fields in exp.items():
        for f, v in fields.items():
            got = byidx.get(idx, {}).get(f)
            if got != v:
                err(f"discovery row {idx}: {f} = {got!r}, expected {v!r}")
    # Same data without HC-RMON: every row falls back to 32-bit counters.
    no_hc = "\n".join(line for line in SAMPLE_DISCO_HC.splitlines() if ".16.1.7.1." not in line)
    out2 = json.loads(run_js(steps[1]["parameters"][0], walk_to_json(no_hc, steps[0]["parameters"])))
    if any(r["{#RMON.COUNTER.BITS}"] != "32" for r in out2):
        err("discovery without HC-RMON: some row is not 32-bit")
    # Empty walk => "SNMP walk to JSON" gives [] => no row.
    if run_js(steps[1]["parameters"][0], "[]") != "[]":
        err("discovery of an empty walk is not []")

    entries = next(i for i in tpl["items"] if i["key"] == gen.ENTRIES_KEY)
    n = run_js(entries["preprocessing"][0]["parameters"][0], SAMPLE_STATS)
    if int(n) != 2:
        err(f"entries count = {n}, expected 2")
    if int(run_js(entries["preprocessing"][0]["parameters"][0], "")) != 0:
        err("entries count of an empty walk is not 0")

    protos = {p["key"]: p for p in rule["item_prototypes"]}
    js_err = protos["rmon.ether.errors.rate[{#SNMPINDEX}]"]["preprocessing"][0]["parameters"][0]
    for idx, expected in (("1", 80 + 90 + 110 + 120), ("2", 8 + 9 + 11 + 12)):
        got = run_js(js_err.replace("{#SNMPINDEX}", idx), SAMPLE_STATS)
        if int(got) != expected:
            err(f"errors sum for entry {idx} = {got}, expected {expected}")
    try:
        run_js(js_err.replace("{#SNMPINDEX}", "9"), SAMPLE_STATS)
        err("errors sum for a missing entry did not throw")
    except Exception:  # noqa: BLE001 - dukpy raises JSRuntimeError
        pass
    print("  JavaScript (Duktape): discovery, entries count and error sum OK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template", nargs="?", type=Path, default=gen.OUTPUT)
    ap.add_argument("--mib-dir", type=Path, help="directory with RMON-MIB, HC-RMON-MIB and IF-MIB files")
    a = ap.parse_args()
    print(f"checking {a.template}")
    data = yaml.safe_load(a.template.read_text(encoding="utf-8"))
    tpl = check_structure(data)
    if tpl:
        check_macros(tpl)
        check_oids(tpl, a.mib_dir)
        check_preprocessing(tpl)
    if a.template.resolve() == gen.OUTPUT.resolve():
        r = subprocess.run([sys.executable, str(HERE / "generate_template.py"), "--check"],
                           capture_output=True, text=True)
        if r.returncode:
            err(r.stderr.strip())
        else:
            print("  generator: file up to date")
    if errors:
        print("FAIL")
        for e in errors:
            print("  - " + e)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
