#!/usr/bin/env python3
"""Static checks for template_ubiquiti_airmax_ac_snmp.yaml.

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
COMPONENTS = {"raw", "health", "system", "network", "wireless"}
SCOPES = {"availability", "notice", "performance", "capacity", "security", "error"}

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


def main() -> int:
    tpl_path = HERE.parent / "template_ubiquiti_airmax_ac_snmp.yaml"
    data = yaml.safe_load(tpl_path.read_text(encoding="utf-8"))
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"expected export version {gen.EXPORT_VERSION}, got {zx.get('version')}")
    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        err("expected exactly 1 template")
        return 1
    tpl = tpls[0]
    seen_uuids: dict[str, str] = {}
    for p, n in walk(zx):
        if "uuid" in n:
            u = str(n["uuid"])
            if not UUID_RE.match(u):
                err(f"{p}: invalid UUIDv4 {u}")
            if u in seen_uuids:
                err(f"{p}: duplicate UUID {u}")
            seen_uuids[u] = p

    items = {it["key"]: it for it in tpl.get("items", [])}
    vmaps = {vm["name"] for vm in tpl.get("valuemaps", [])}
    macros = {m["macro"] for m in tpl.get("macros", [])}
    declared_oids = set(gen.OIDS.values())

    all_keys = set(items.keys())
    for dr in tpl.get("discovery_rules", []):
        for p in dr.get("item_prototypes", []):
            all_keys.add(p["key"])

    for it in items.values():
        if not it.get("description"):
            err(f"item {it['key']}: missing description")
        vm = it.get("valuemap", {}).get("name")
        if vm and vm not in vmaps:
            err(f"item {it['key']}: unknown valuemap {vm}")
        oid = it.get("snmp_oid", "")
        if len(oid) > 512:
            err(f"item {it['key']}: snmp_oid length {len(oid)} > 512")
        if oid.startswith("get[") and oid[4:-1] not in declared_oids:
            err(f"item {it['key']}: undeclared OID {oid}")
        if oid.startswith("walk["):
            for part in oid[5:-1].split(","):
                if part not in declared_oids:
                    err(f"item {it['key']}: undeclared walk OID {part}")
        for t in it.get("tags", []):
            if t["tag"] == "component" and t["value"] not in COMPONENTS:
                err(f"item {it['key']}: invalid component tag {t['value']}")
        for tr in it.get("triggers", []):
            if not tr.get("description") or not tr.get("opdata"):
                err(f"trigger {tr['name']}: missing description or opdata")
            for h, k in FUNC_REF_RE.findall(tr["expression"]):
                if h != tpl["template"] or k not in all_keys:
                    err(f"trigger {tr['name']}: bad ref /{h}/{k}")
            for t in tr.get("tags", []):
                if t["tag"] == "scope" and t["value"] not in SCOPES:
                    err(f"trigger {tr['name']}: invalid scope tag {t['value']}")

    produced_lld = {"SNMPINDEX", "IFNAME", "IFTYPE", "IFADMINSTATUS", "IFOPERSTATUS", "STA.NAME", "STA.IP"}
    for dr in tpl.get("discovery_rules", []):
        if dr.get("master_item", {}).get("key") not in items:
            err(f"LLD {dr['key']}: unknown master_item")
        for pr in dr.get("item_prototypes", []):
            if not pr.get("description"):
                err(f"proto {pr['key']}: missing description")
            if pr.get("master_item", {}).get("key") not in items:
                err(f"proto {pr['key']}: unknown master_item")
            for s in strings(pr):
                for lm in LLD_MACRO_RE.findall(s):
                    if lm not in produced_lld:
                        err(f"proto {pr['key']}: unknown LLD macro {{#{lm}}}")
            for tr in pr.get("trigger_prototypes", []):
                if not tr.get("description") or not tr.get("opdata"):
                    err(f"trigproto {tr['name']}: missing description or opdata")
                for h, k in FUNC_REF_RE.findall(tr["expression"]):
                    if h != tpl["template"] or k not in all_keys:
                        err(f"trigproto {tr['name']}: bad ref /{h}/{k}")

    for gr in zx.get("graphs", []):
        for gi in gr.get("graph_items", []):
            if gi["item"]["key"] not in items:
                err(f"graph {gr['name']}: unknown item {gi['item']['key']}")

    for s in strings(tpl):
        for m in USER_MACRO_RE.findall(s):
            if not any(km.startswith("{$" + m) for km in macros):
                err(f"undefined user macro {{${m}}}")

    if errors:
        for e in errors:
            print("ERROR:", e, file=sys.stderr)
        return 1
    print(f"OK: {len(seen_uuids)} UUIDv4, {len(items)} items, {sum(len(d['item_prototypes']) for d in tpl['discovery_rules'])} prototypes, {len(zx.get('graphs', []))} graphs, {len(macros)} macros")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
