#!/usr/bin/env python3
"""Static checks for template_cisco_sg300_snmp.yaml.

    python3 tools/validate_template.py [template.yaml]

1. YAML structure: export version, one template, group, vendor, every UUID a unique UUIDv4.
2. Every item, prototype, trigger, discovery rule and macro has a description; triggers have opdata
   and a scope tag; items have a component tag from the allowed list.
3. References: trigger and graph item references, trigger dependencies (name + expression),
   master items, value maps.
4. Macros: every user macro used is defined, every macro defined is used; every LLD macro used by a
   rule (filter, prototypes) is produced by that rule (SNMP walk to JSON or JavaScript).
5. OIDs: every OID in snmp_oid and in "SNMP walk value" steps is declared in generate_template.OIDS;
   the CISCOSB OIDs are resolved against the MIB files in mibs-sources/.
6. No item collects traffic or error counters (those belong to "RMON by SNMP").

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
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
COMPONENTS = {"raw", "health", "system", "network", "inventory", "cpu", "fan", "power"}
SCOPES = {"availability", "notice", "performance", "capacity", "security"}
# IF-MIB / RMON / EtherLike counters that must stay in "RMON by SNMP".
FORBIDDEN_OID_PREFIXES = {
    "1.3.6.1.2.1.2.2.1.10": "ifInOctets", "1.3.6.1.2.1.2.2.1.11": "ifInUcastPkts",
    "1.3.6.1.2.1.2.2.1.13": "ifInDiscards", "1.3.6.1.2.1.2.2.1.14": "ifInErrors",
    "1.3.6.1.2.1.2.2.1.16": "ifOutOctets", "1.3.6.1.2.1.2.2.1.17": "ifOutUcastPkts",
    "1.3.6.1.2.1.2.2.1.19": "ifOutDiscards", "1.3.6.1.2.1.2.2.1.20": "ifOutErrors",
    "1.3.6.1.2.1.31.1.1.1.2": "ifInMulticastPkts", "1.3.6.1.2.1.31.1.1.1.3": "ifInBroadcastPkts",
    "1.3.6.1.2.1.31.1.1.1.4": "ifOutMulticastPkts", "1.3.6.1.2.1.31.1.1.1.5": "ifOutBroadcastPkts",
    "1.3.6.1.2.1.31.1.1.1.6": "ifHCInOctets", "1.3.6.1.2.1.31.1.1.1.7": "ifHCInUcastPkts",
    "1.3.6.1.2.1.31.1.1.1.10": "ifHCOutOctets", "1.3.6.1.2.1.31.1.1.1.11": "ifHCOutUcastPkts",
    "1.3.6.1.2.1.16": "RMON-MIB", "1.3.6.1.2.1.10.7.2.1.2": "dot3StatsAlignmentErrors",
    "1.3.6.1.2.1.10.7.2.1.3": "dot3StatsFCSErrors",
}

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from walk(v, f"{path}/{k}")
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


def check_structure(zx: dict) -> dict | None:
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"expected export version {gen.EXPORT_VERSION}, got {zx.get('version')}")
    if zx.get("template_groups") != [{"uuid": gen.GROUP_UUID, "name": gen.GROUP}]:
        err("template group must be Templates/Network devices with its official UUID")
    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        err("expected exactly 1 template")
        return None
    tpl = tpls[0]
    if tpl.get("vendor") != {"name": gen.AUTHOR, "version": gen.TEMPLATE_VERSION}:
        err("vendor name/version mismatch")
    if gen.TEMPLATE_VERSION not in tpl.get("description", ""):
        err("template description does not state the template version")
    if tpl.get("templates"):
        err("the template must not link other templates (it complements RMON by SNMP, it does not include it)")
    seen: dict[str, str] = {}
    for p, n in walk(zx):
        if "uuid" in n:
            u = str(n["uuid"])
            if not UUID_RE.match(u) and u != gen.GROUP_UUID:
                err(f"{p}: invalid UUIDv4 {u}")
            if u in seen:
                err(f"{p}: duplicate UUID {u} (also {seen[u]})")
            seen[u] = p
    print(f"  UUIDs: {len(seen)} unique")
    return tpl


def check_tags(obj: dict, what: str) -> None:
    comps = [t["value"] for t in obj.get("tags", []) if t["tag"] == "component"]
    if not comps:
        err(f"{what}: no component tag")
    for c in comps:
        if c not in COMPONENTS:
            err(f"{what}: component tag {c!r} not in {sorted(COMPONENTS)}")


def check_trigger(tr: dict, all_keys: set[str], names: dict[str, str], what: str) -> None:
    if not tr.get("description") or not tr.get("opdata"):
        err(f"{what} {tr['name']}: missing description or opdata")
    if not tr["name"].startswith(gen.LABEL + ": "):
        err(f"{what} {tr['name']}: name must start with '{gen.LABEL}: '")
    scopes = [t["value"] for t in tr.get("tags", []) if t["tag"] == "scope"]
    if len(scopes) != 1 or scopes[0] not in SCOPES:
        err(f"{what} {tr['name']}: needs one scope tag from {sorted(SCOPES)}")
    for expr in (tr["expression"], tr.get("recovery_expression", "")):
        for h, k in FUNC_REF_RE.findall(expr):
            if h != gen.TEMPLATE or k not in all_keys:
                err(f"{what} {tr['name']}: bad reference /{h}/{k}")
    for d in tr.get("dependencies", []):
        if names.get(d["name"]) != d["expression"]:
            err(f"{what} {tr['name']}: dependency {d['name']!r} not found with the same expression")


def check_oid_use(obj: dict, declared: set[str], what: str) -> None:
    oids: list[str] = []
    so = obj.get("snmp_oid", "")
    if so.startswith("get["):
        oids.append(so[4:-1])
    elif so.startswith("walk["):
        oids.extend(so[5:-1].split(","))
    for o in oids:
        if o not in declared:
            err(f"{what}: undeclared OID {o}")
    for st in obj.get("preprocessing", []):
        if st["type"] == "SNMP_WALK_VALUE":
            o = st["parameters"][0]
            base = re.sub(r"\.(\{#SNMPINDEX\}|\d+)$", "", o)
            if base not in declared:
                err(f"{what}: SNMP walk value of undeclared OID {o}")
            oids.append(base)
    for o in oids:
        for bad, name in FORBIDDEN_OID_PREFIXES.items():
            if o == bad or o.startswith(bad + "."):
                err(f"{what}: collects {name} ({o}), which belongs to 'RMON by SNMP'")


def produced_macros(rule: dict) -> set[str]:
    steps = rule.get("preprocessing", [])
    if any(s["type"] == "JAVASCRIPT" for s in steps):
        if rule["key"] != gen.C.k("poe.port.discovery"):
            err(f"LLD {rule['key']}: JavaScript step without a declared list of produced macros")
            return set()
        return {m[2:-1] for m in gen.JS_POE_PORTS_MACROS}
    out = {"SNMPINDEX"}
    for s in steps:
        if s["type"] == "SNMP_WALK_TO_JSON":
            out |= {p[2:-1] for p in s["parameters"][0::3]}
    return out


def check_items(tpl: dict, graphs: list[dict]) -> None:
    items = {it["key"]: it for it in tpl.get("items", [])}
    vmaps = {vm["name"] for vm in tpl.get("valuemaps", [])}
    declared = set(gen.OIDS.values())
    all_keys = set(items)
    for dr in tpl.get("discovery_rules", []):
        all_keys |= {p["key"] for p in dr.get("item_prototypes", [])}
    if len(all_keys) != len(items) + sum(len(d.get("item_prototypes", [])) for d in tpl["discovery_rules"]):
        err("duplicate item or prototype key")

    names = {}
    for it in items.values():
        for tr in it.get("triggers", []):
            names[tr["name"]] = tr["expression"]
    for dr in tpl.get("discovery_rules", []):
        for p in dr.get("item_prototypes", []):
            for tr in p.get("trigger_prototypes", []):
                names[tr["name"]] = tr["expression"]

    def check_item(it: dict, what: str, proto: bool) -> None:
        if not it.get("description"):
            err(f"{what}: missing description")
        vm = it.get("valuemap", {}).get("name")
        if vm and vm not in vmaps:
            err(f"{what}: unknown value map {vm}")
        if it["type"] == "DEPENDENT":
            if it.get("master_item", {}).get("key") not in items:
                err(f"{what}: unknown master item {it.get('master_item')}")
            if it.get("delay") != "0":
                err(f"{what}: dependent item without delay '0'")
        check_tags(it, what)
        check_oid_use(it, declared, what)
        for tr in it.get("trigger_prototypes" if proto else "triggers", []):
            check_trigger(tr, all_keys, names, "trigger prototype" if proto else "trigger")
        if not proto and it.get("trigger_prototypes"):
            err(f"{what}: trigger prototypes on a regular item")

    for it in items.values():
        check_item(it, f"item {it['key']}", False)
        if LLD_MACRO_RE.search(yaml.safe_dump(it)):
            err(f"item {it['key']}: LLD macro in a regular item")

    for dr in tpl.get("discovery_rules", []):
        what = f"LLD {dr['key']}"
        if not dr.get("description"):
            err(f"{what}: missing description")
        if not dr["name"].endswith("discovery") or not dr["key"].endswith(".discovery"):
            err(f"{what}: name must end with 'discovery' and key with '.discovery'")
        if dr.get("master_item", {}).get("key") not in items:
            err(f"{what}: unknown master item")
        produced = produced_macros(dr)
        for i, c in enumerate(dr.get("filter", {}).get("conditions", [])):
            if c.get("formulaid") != chr(ord("A") + i):
                err(f"{what}: filter condition {i} without formulaid {chr(ord('A') + i)}")
            for m in LLD_MACRO_RE.findall(c["macro"]):
                if m not in produced:
                    err(f"{what}: filter macro {{#{m}}} not produced")
        for p in dr.get("item_prototypes", []):
            check_item(p, f"prototype {p['key']}", True)
            for s in strings(p):
                for m in LLD_MACRO_RE.findall(s):
                    if m not in produced:
                        err(f"prototype {p['key']}: LLD macro {{#{m}}} not produced by {dr['key']}")
            if not LLD_MACRO_RE.search(p["key"]):
                err(f"prototype {p['key']}: key without LLD macro")
        for g in dr.get("graph_prototypes", []):
            for gi in g["graph_items"]:
                if gi["item"]["host"] != gen.TEMPLATE or gi["item"]["key"] not in all_keys:
                    err(f"graph prototype {g['name']}: bad item {gi['item']}")
    for g in graphs:
        for gi in g["graph_items"]:
            if gi["item"]["host"] != gen.TEMPLATE or gi["item"]["key"] not in items:
                err(f"graph {g['name']}: bad item {gi['item']}")
    print(f"  items: {len(items)}, discovery rules: {len(tpl['discovery_rules'])}, "
          f"prototypes: {len(all_keys) - len(items)}, triggers + prototypes: {len(names)}")


def check_macros(tpl: dict, zx: dict) -> None:
    defined = {m["macro"]: m for m in tpl.get("macros", [])}
    for m in defined.values():
        if not m.get("description"):
            err(f"macro {m['macro']}: missing description")
        if not m["macro"].startswith("{$" + gen.C.macro + "."):
            err(f"macro {m['macro']}: outside the {gen.C.macro} namespace")
    used = set()
    for s in list(strings(tpl)) + list(strings(zx.get("graphs", []))):
        for m in USER_MACRO_RE.findall(s):
            used.add("{$" + m + "}")
    for u in sorted(used - set(defined)):
        err(f"undefined user macro {u}")
    # Descriptions of macros may cite other macros: only count uses outside the macro table.
    used_outside = set()
    for s in strings({k: v for k, v in tpl.items() if k != "macros"}):
        for m in USER_MACRO_RE.findall(s):
            used_outside.add("{$" + m + "}")
    for d in sorted(set(defined) - used_outside):
        err(f"macro {d} is defined but never used")
    print(f"  user macros: {len(defined)} defined, all used")


def check_mibs() -> None:
    mib_dir = HERE.parent / "mibs-sources"
    text = "\n".join(f.read_text(errors="replace") for f in sorted(mib_dir.glob("*.mib")))
    defs: dict[str, tuple[str, str]] = {}
    for m in re.finditer(r"^\s*([a-z][\w-]*)\s+(?:OBJECT-TYPE|MODULE-IDENTITY|OBJECT-IDENTITY)\b", text, re.M):
        a = re.compile(r"::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}").search(text, m.end())
        if a:
            defs.setdefault(m.group(1), (a.group(1), a.group(2)))
    for nm, parent, arc in re.findall(r"^\s*([a-z][\w-]*)\s+OBJECT IDENTIFIER\s*::=\s*\{\s*([\w-]+)\s+(\d+)\s*\}",
                                      text, re.M):
        defs.setdefault(nm, (parent, arc))
    base = {"switch001": "1.3.6.1.4.1.9.6.1.101"}

    def resolve(nm: str, depth: int = 0) -> str | None:
        if nm in base:
            return base[nm]
        if nm not in defs or depth > 20:
            return None
        parent, arc = defs[nm]
        p = resolve(parent, depth + 1)
        return f"{p}.{arc}" if p else None

    n = 0
    for nm, (o, mib) in gen.SG300_OIDS.items():
        if not mib.startswith("CISCOSB"):
            continue
        r = resolve(nm)
        n += 1
        if r is None:
            err(f"{nm}: not found in mibs-sources/")
        elif r != o:
            err(f"{nm}: declared {o}, MIB says {r}")
    print(f"  CISCOSB OIDs resolved against mibs-sources/: {n}")


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else gen.OUTPUT
    zx = yaml.safe_load(path.read_text(encoding="utf-8")).get("zabbix_export", {})
    tpl = check_structure(zx)
    if tpl is not None:
        check_items(tpl, zx.get("graphs", []))
        check_macros(tpl, zx)
    check_mibs()
    if errors:
        for e in errors:
            print("ERROR:", e, file=sys.stderr)
        return 1
    print(f"OK: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
