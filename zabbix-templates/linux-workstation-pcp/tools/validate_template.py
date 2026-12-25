#!/usr/bin/env python3
"""Static validator for template_linux_workstation_pcp_agent2*.yaml."""
from __future__ import annotations

import argparse
import pathlib
import re
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL_PASSIVE = ROOT / "template_linux_workstation_pcp_agent2.yaml"
TPL_ACTIVE = ROOT / "template_linux_workstation_pcp_agent2_active.yaml"
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
MACRO_RE = re.compile(r"\{\$[A-Z0-9_.]+\}")


def collect_template_uuids(node: object) -> set[str]:
    out: set[str] = set()
    if isinstance(node, dict):
        if "uuid" in node:
            out.add(str(node["uuid"]))
        for v in node.values():
            out |= collect_template_uuids(v)
    elif isinstance(node, list):
        for v in node:
            out |= collect_template_uuids(v)
    return out


def validate_file(tpl_path: pathlib.Path) -> set[str]:
    raw = tpl_path.read_text(encoding="utf-8")
    doc = yaml.safe_load(raw)
    exp = doc["zabbix_export"]
    assert exp["version"] == "7.0", f"unexpected version {exp['version']}"
    t = exp["templates"][0]
    tname = t["template"]
    vname = t["name"]
    is_active = vname.endswith(" (active)")
    if tpl_path.name.endswith("_active.yaml"):
        assert is_active, f"active visible name must end with ' (active)': {vname}"
        assert tname.endswith(" active"), f"active technical template must end with ' active': {tname}"
    assert re.match(r"^[0-9a-zA-Z_. \-]+$", tname), f"invalid Zabbix template host chars in {tname!r}"
    expected_master_type = "ZABBIX_ACTIVE" if is_active else "ZABBIX_PASSIVE"

    uuids: list[str] = []

    def check_uuid(u: str, where: str) -> None:
        assert UUID_RE.match(u), f"bad uuid {u} at {where}"
        uuids.append(u)

    for g in exp["template_groups"]:
        check_uuid(g["uuid"], "group")
    check_uuid(t["uuid"], "template")

    macros = {m["macro"] for m in t["macros"]}
    for m in t["macros"]:
        assert m.get("description"), f"macro missing description: {m['macro']}"

    keys: set[str] = set()
    masters: set[str] = set()

    for it in t["items"]:
        check_uuid(it["uuid"], f"item:{it['key']}")
        assert it["key"] not in keys, f"duplicate key {it['key']}"
        keys.add(it["key"])
        assert it.get("description"), f"item missing description: {it['key']}"
        assert it["type"] in (expected_master_type, "DEPENDENT"), f"bad item type {it['type']} (expected {expected_master_type} or DEPENDENT)"
        if it["type"] == expected_master_type:
            masters.add(it["key"])
        else:
            assert it["master_item"]["key"] in masters, f"unknown master {it['master_item']}"
        for tr in it.get("triggers", []):
            check_uuid(tr["uuid"], f"trigger:{tr['name']}")
            assert f"/{tname}/" in tr["expression"], f"trigger missing template name: {tr['expression']}"
            assert tr.get("description"), f"trigger missing description: {tr['name']}"
            assert any(tg.get("tag") == "scope" for tg in tr.get("tags", [])), f"trigger missing scope tag: {tr['name']}"

    for dr in t["discovery_rules"]:
        check_uuid(dr["uuid"], f"lld:{dr['key']}")
        assert dr["type"] == expected_master_type, f"LLD must be {expected_master_type}: {dr['key']}"
        assert dr.get("description"), f"LLD missing description: {dr['key']}"
        for ip in dr["item_prototypes"]:
            check_uuid(ip["uuid"], f"proto:{ip['key']}")
            assert ip.get("description"), f"proto missing description: {ip['key']}"
            assert "triggers" not in ip, f"use trigger_prototypes, not triggers on {ip['key']}"
            assert ip["master_item"]["key"] in masters, f"unknown proto master {ip['master_item']}"
            for tp in ip.get("trigger_prototypes", []):
                check_uuid(tp["uuid"], f"trigproto:{tp['name']}")
                assert f"/{tname}/" in tp["expression"], f"trigproto missing template name: {tp['expression']}"

    down = next(tr for it in t["items"] for tr in it.get("triggers", []) if "pmcd unreachable" in tr["name"])
    assert re.search(r"count\(.*\)\*\{\$PCPWS\.FAST\.INTERVAL\}>=60$", down["expression"]), "pmcd unreachable must need one minute of readings"
    waited = [ip for dr in t["discovery_rules"] for ip in dr["item_prototypes"] if ".rtt[" in ip["key"]]
    assert len(waited) == 2, f"expected 2 NFS waited-time items, found {len(waited)}"
    for ip in waited:  # rate of a sum of milliseconds, not a response time
        assert ip.get("units") == "!ms/s" and "RTT" not in ip["name"], f"misleading name or unit: {ip['key']}"

    assert len(uuids) == len(set(uuids)), "duplicate UUIDs detected"

    used_macros = set(MACRO_RE.findall(raw))
    missing = used_macros - macros
    unused = macros - used_macros
    assert not missing, f"undefined macros: {missing}"
    assert not unused, f"unused macros: {unused}"

    print(
        f"VALID ({tpl_path.name}): {len(uuids)} unique UUIDs | {len(t['items'])} items | "
        f"{len(t['discovery_rules'])} LLDs | {len(macros)} macros"
    )
    return collect_template_uuids(t)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template", nargs="?", type=pathlib.Path, default=None)
    args = ap.parse_args()
    if args.template is not None:
        validate_file(args.template)
        return 0
    passive_uuids = validate_file(TPL_PASSIVE)
    active_uuids = validate_file(TPL_ACTIVE)
    overlap = passive_uuids & active_uuids
    assert not overlap, f"passive and active templates share UUIDs: {sorted(overlap)[:3]}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
