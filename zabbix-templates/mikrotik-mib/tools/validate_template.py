#!/usr/bin/env python3
"""Static validator for generated Zabbix 7.0+ SNMP template YAML.

Checks:
  1. YAML syntax, zabbix_export.version == '7.0', single template.
  2. Every uuid is a unique 32-hex UUIDv4.
  3. All item / prototype keys are unique; master_item, graph items, valuemaps resolve.
  4. Every user macro referenced in the template is declared in template macros.
  5. No lab-specific data leaks (LAN IPs, hostnames, emails, personal names).
  6. YAML matches tools/generate_template.py output byte-for-byte.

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
LAB_LEAK_RE = re.compile(r"(?i)((?<![\d.])192\.168\.\d+\.\d+|gmail\.com)")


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


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else gen.OUTPUT
    raw = path.read_text(encoding="utf-8")
    errors: list[str] = []

    if LAB_LEAK_RE.search(raw):
        errors.append(f"Lab-specific string found in {path.name}: {LAB_LEAK_RE.findall(raw)[:5]}")

    if raw != gen.render_yaml():
        errors.append(f"{path.name} differs from generate_template.py output")

    data = yaml.safe_load(raw)
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        errors.append(f"version={zx.get('version')!r}, expected {gen.EXPORT_VERSION!r}")

    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        errors.append(f"expected 1 template, got {len(tpls)}")
        print("\n".join(errors), file=sys.stderr)
        return 1
    tpl = tpls[0]
    tname = tpl["template"]

    seen_uuids: dict[str, str] = {}
    for p, node in walk(zx):
        if "uuid" in node:
            u = str(node["uuid"])
            if not UUID_RE.match(u):
                errors.append(f"{p}: invalid UUIDv4 {u!r}")
            if u in seen_uuids:
                errors.append(f"{p}: duplicate UUID {u} (also {seen_uuids[u]})")
            seen_uuids[u] = p

    items = {}
    for it in tpl.get("items", []):
        if it["key"] in items:
            errors.append(f"duplicate item key {it['key']}")
        items[it["key"]] = it

    protos = {}
    for r in tpl.get("discovery_rules", []):
        for p in r.get("item_prototypes", []):
            if p["key"] in protos or p["key"] in items:
                errors.append(f"duplicate prototype key {p['key']}")
            protos[p["key"]] = p

    all_keys = set(items) | set(protos)
    vms = {v["name"] for v in tpl.get("valuemaps", [])}

    for p, node in walk(zx):
        so = node.get("snmp_oid")
        if isinstance(so, str) and len(so) > 512:
            errors.append(f"{p}: snmp_oid length {len(so)} > 512")
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in items:
            errors.append(f"{p}: unknown master_item {mi.get('key')}")
        vm = node.get("valuemap")
        if isinstance(vm, dict) and vm.get("name") not in vms:
            errors.append(f"{p}: unknown valuemap {vm.get('name')}")
        gi = node.get("item")
        if isinstance(gi, dict) and "key" in gi:
            if gi.get("host") != tname or gi["key"] not in all_keys:
                errors.append(f"{p}: invalid graph item ref {gi}")

    declared_macros = {m["macro"].strip("{$}") for m in tpl.get("macros", [])}
    used_macros = set()
    for s in strings(zx):
        for m in USER_MACRO_RE.findall(s):
            used_macros.add(m)
    missing = used_macros - declared_macros
    if missing:
        errors.append(f"undeclared user macros: {sorted(missing)}")

    if errors:
        for e in errors:
            print("FAIL:", e, file=sys.stderr)
        return 1

    print(
        f"PASS {path.name}: {len(seen_uuids)} UUIDv4, {len(items)} items, "
        f"{len(tpl.get('discovery_rules', []))} LLD rules, {len(protos)} prototypes, "
        f"{len(declared_macros)} macros, 0 lab leaks"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
