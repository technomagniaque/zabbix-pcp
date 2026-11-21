#!/usr/bin/env python3
"""Static validator for template_linux_workstation_pcp_agent2.yaml."""
from __future__ import annotations

import pathlib
import re
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL = ROOT / "template_linux_workstation_pcp_agent2.yaml"
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
MACRO_RE = re.compile(r"\{\$[A-Z0-9_.]+\}")


def main() -> int:
    doc = yaml.safe_load(TPL.read_text(encoding="utf-8"))
    exp = doc["zabbix_export"]
    assert exp["version"] == "7.0", f"unexpected version {exp['version']}"
    t = exp["templates"][0]
    tname = t["template"]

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
        assert it["type"] in ("ZABBIX_PASSIVE", "DEPENDENT"), f"bad item type {it['type']}"
        if it["type"] == "ZABBIX_PASSIVE":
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
        assert dr["type"] == "ZABBIX_PASSIVE", f"LLD must be ZABBIX_PASSIVE: {dr['key']}"
        assert dr.get("description"), f"LLD missing description: {dr['key']}"
        for ip in dr["item_prototypes"]:
            check_uuid(ip["uuid"], f"proto:{ip['key']}")
            assert ip.get("description"), f"proto missing description: {ip['key']}"
            assert "triggers" not in ip, f"use trigger_prototypes, not triggers on {ip['key']}"
            assert ip["master_item"]["key"] in masters, f"unknown proto master {ip['master_item']}"
            for tp in ip.get("trigger_prototypes", []):
                check_uuid(tp["uuid"], f"trigproto:{tp['name']}")
                assert f"/{tname}/" in tp["expression"], f"trigproto missing template name: {tp['expression']}"

    assert len(uuids) == len(set(uuids)), "duplicate UUIDs detected"

    raw = TPL.read_text(encoding="utf-8")
    used_macros = set(MACRO_RE.findall(raw))
    missing = used_macros - macros
    unused = macros - used_macros
    assert not missing, f"undefined macros: {missing}"
    assert not unused, f"unused macros: {unused}"

    print(
        f"VALID: {len(uuids)} unique UUIDs | {len(t['items'])} items | "
        f"{len(t['discovery_rules'])} LLDs | {len(macros)} macros"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
