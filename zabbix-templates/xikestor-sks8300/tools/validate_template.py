#!/usr/bin/env python3
"""Static checks for template_xikestor_sks8300_snmp.yaml.

Structure, UUIDv4, references (master items, triggers, dependencies, calculated formulas, graphs),
macros, LLD macros, value maps, declared OIDs, and the "complement of RMON" rule: the template
must not poll any traffic, packet or error counter (IF-MIB counters, RMON-MIB, HC-RMON-MIB).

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
FUNC_REF_RE = re.compile(r"\(/([^/]*)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"raw", "health", "system", "inventory", "network", "cpu", "memory", "storage"}
SCOPES = {"availability", "notice", "performance", "capacity", "security", "error"}

# Owned by "RMON by SNMP" or simply out of scope: never polled by this template.
FORBIDDEN_OID_PREFIXES = [
    "1.3.6.1.2.1.16.",                                       # RMON-MIB / HC-RMON-MIB
    *[f"1.3.6.1.2.1.2.2.1.{c}." for c in range(10, 22)],      # ifTable counters
    *[f"1.3.6.1.2.1.31.1.1.1.{c}." for c in range(2, 14)],    # ifXTable counters
    "1.3.6.1.2.1.10.7.2.1.2.", "1.3.6.1.2.1.10.7.2.1.3.",     # dot3Stats error counters (first ones)
]
# Private scalars whose meaning is unknown (constant values): must not be used.
UNKNOWN_PRIVATE = {gen.UNIPOE_SYSTEM + ".8.0", gen.UNIPOE_SYSTEM + ".9.0"}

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


def item_oids(it: dict) -> list[str]:
    out = []
    oid = it.get("snmp_oid", "")
    if oid.startswith("get[") or oid.startswith("walk["):
        out += oid[oid.index("[") + 1:-1].split(",")
    for step in it.get("preprocessing", []):
        if step["type"] == "SNMP_WALK_VALUE":
            out.append(step["parameters"][0].split("{#")[0].rstrip("."))
    return out


def check_oid(owner: str, oid: str, declared: set[str]) -> None:
    if oid not in declared:
        err(f"{owner}: undeclared OID {oid}")
    o = oid + "."
    for pre in FORBIDDEN_OID_PREFIXES:
        if o.startswith(pre):
            err(f"{owner}: OID {oid} is a traffic/error counter (owned by RMON by SNMP)")
    if oid in UNKNOWN_PRIVATE:
        err(f"{owner}: OID {oid} has an unknown meaning and must not be used")


def check_triggers(owner: str, triggers: list[dict], tpl_name: str, keys: set[str], names: set[str]) -> None:
    for tr in triggers:
        if not tr.get("description") or not tr.get("opdata"):
            err(f"{owner} {tr['name']}: missing description or opdata")
        if not tr["name"].startswith(gen.C.label + ": "):
            err(f"{owner} {tr['name']}: name must start with '{gen.C.label}: '")
        for expr in (tr["expression"], tr.get("recovery_expression", "")):
            for h, k in FUNC_REF_RE.findall(expr):
                if h != tpl_name or k not in keys:
                    err(f"{owner} {tr['name']}: bad reference /{h}/{k}")
        for d in tr.get("dependencies", []):
            if d["name"] not in names:
                err(f"{owner} {tr['name']}: dependency {d['name']!r} not found")
        scopes = [t["value"] for t in tr.get("tags", []) if t["tag"] == "scope"]
        if len(scopes) != 1 or scopes[0] not in SCOPES:
            err(f"{owner} {tr['name']}: needs exactly one valid scope tag, got {scopes}")


def check_item_common(owner: str, it: dict, vmaps: set[str], declared: set[str]) -> None:
    if not it.get("description"):
        err(f"{owner}: missing description")
    vm = it.get("valuemap", {}).get("name")
    if vm and vm not in vmaps:
        err(f"{owner}: unknown valuemap {vm}")
    comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
    if not comps or any(c not in COMPONENTS for c in comps):
        err(f"{owner}: invalid or missing component tag {comps}")
    for o in item_oids(it):
        check_oid(owner, o, declared)


def main() -> int:
    tpl_path = gen.OUTPUT
    text = tpl_path.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"expected export version {gen.EXPORT_VERSION}, got {zx.get('version')}")
    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        err("expected exactly 1 template")
        return 1
    tpl = tpls[0]
    name = tpl["template"]
    if tpl.get("vendor", {}) != {"name": gen.AUTHOR, "version": gen.TEMPLATE_VERSION}:
        err("vendor block does not match AUTHOR / TEMPLATE_VERSION")

    seen_uuids: dict[str, str] = {}
    for p, n in walk(zx):
        if "uuid" in n:
            u = str(n["uuid"])
            if not UUID_RE.match(u):
                err(f"{p}: invalid UUIDv4 {u}")
            if u in seen_uuids:
                err(f"{p}: duplicate UUID {u} (also {seen_uuids[u]})")
            seen_uuids[u] = p

    items = {it["key"]: it for it in tpl.get("items", [])}
    if len(items) != len(tpl.get("items", [])):
        err("duplicate item key")
    vmaps = {vm["name"] for vm in tpl.get("valuemaps", [])}
    macros = {m["macro"] for m in tpl.get("macros", [])}
    declared = set(gen.OIDS.values())
    rules = tpl.get("discovery_rules", [])
    proto_keys = {p["key"] for dr in rules for p in dr.get("item_prototypes", [])}
    all_keys = set(items) | proto_keys
    trig_names = {tr["name"] for it in items.values() for tr in it.get("triggers", [])}
    used_vmaps: set[str] = set()
    inventory: dict[str, str] = {}

    for key, it in items.items():
        check_item_common(f"item {key}", it, vmaps, declared)
        if it["type"] == "DEPENDENT" and it.get("master_item", {}).get("key") not in items:
            err(f"item {key}: unknown master item")
        if it["type"] == "CALCULATED":
            for ref in re.findall(r"\(//([^,)]+)", it.get("params", "")):
                if ref not in items:
                    err(f"item {key}: formula references unknown item {ref}")
        check_triggers("trigger", it.get("triggers", []), name, all_keys, trig_names)
        if "valuemap" in it:
            used_vmaps.add(it["valuemap"]["name"])
        if "inventory_link" in it:
            if it["inventory_link"] in inventory:
                err(f"item {key}: inventory field {it['inventory_link']} already used by "
                    f"{inventory[it['inventory_link']]}")
            inventory[it["inventory_link"]] = key

    produced_lld = {"SNMPINDEX", "IFNAME", "IFALIAS", "IFTYPE", "ENT.NAME", "ENT.DESCR", "ENT.CLASS"}
    for dr in rules:
        if dr.get("master_item", {}).get("key") not in items:
            err(f"LLD {dr['key']}: unknown master item")
        for c in dr.get("filter", {}).get("conditions", []):
            if LLD_MACRO_RE.fullmatch(c["macro"]) is None or LLD_MACRO_RE.fullmatch(c["macro"]).group(1) not in produced_lld:
                err(f"LLD {dr['key']}: filter macro {c['macro']} is not produced")
        ptrig_names = {tr["name"] for p in dr.get("item_prototypes", []) for tr in p.get("trigger_prototypes", [])}
        for pr in dr.get("item_prototypes", []):
            owner = f"prototype {pr['key']}"
            check_item_common(owner, pr, vmaps, declared)
            if pr.get("master_item", {}).get("key") not in items:
                err(f"{owner}: unknown master item")
            for s in strings(pr):
                for lm in LLD_MACRO_RE.findall(s):
                    if lm not in produced_lld:
                        err(f"{owner}: unknown LLD macro {{#{lm}}}")
            check_triggers("trigger prototype", pr.get("trigger_prototypes", []), name, all_keys,
                           trig_names | ptrig_names)
            if "valuemap" in pr:
                used_vmaps.add(pr["valuemap"]["name"])
            if "inventory_link" in pr:
                err(f"{owner}: item prototypes cannot have an inventory_link (rejected by the import)")

    unused = vmaps - used_vmaps
    if unused:
        err(f"unused value maps: {sorted(unused)}")

    for g in zx.get("graphs", []):
        for gi in g.get("graph_items", []):
            if gi["item"]["host"] != name or gi["item"]["key"] not in items:
                err(f"graph {g['name']}: bad item {gi['item']}")

    for s in strings(tpl):
        for m in USER_MACRO_RE.findall(s):
            if "{$" + m + "}" not in macros:
                err(f"undefined user macro {{${m}}}")
    for m in macros:
        if not m.startswith("{$" + gen.C.macro + "."):
            err(f"macro {m} outside the {{${gen.C.macro}.*}} namespace")
    for m in macros:
        uses = sum(s.count(m[:-1]) for s in strings({k: v for k, v in tpl.items() if k != "macros"}))
        if uses == 0:
            err(f"macro {m} is defined but never used")

    for key in items:
        if not (key.startswith(gen.C.prefix + ".") or key in {"icmpping", "icmppingloss", "icmppingsec",
                                                            "zabbix[host,snmp,available]"}):
            err(f"item key {key} outside the {gen.C.prefix}. namespace")

    if errors:
        for e in errors:
            print("ERROR:", e, file=sys.stderr)
        return 1
    n_proto = sum(len(d["item_prototypes"]) for d in rules)
    n_trig = len(trig_names)
    n_tproto = sum(len(p.get("trigger_prototypes", [])) for d in rules for p in d["item_prototypes"])
    print(f"OK: {len(seen_uuids)} UUIDv4, {len(items)} items, {n_trig} triggers, {len(rules)} discovery rules, "
          f"{n_proto} item prototypes, {n_tproto} trigger prototypes, {len(zx.get('graphs', []))} graphs, "
          f"{len(macros)} macros")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
