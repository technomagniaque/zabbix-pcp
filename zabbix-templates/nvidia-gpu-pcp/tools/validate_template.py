#!/usr/bin/env python3
"""Static validator for template_nvidia_gpu_pcp_agent2*.yaml."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL_PASSIVE = ROOT / "template_nvidia_gpu_pcp_agent2.yaml"
TPL_ACTIVE = ROOT / "template_nvidia_gpu_pcp_agent2_active.yaml"
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
MACRO_RE = re.compile(r"\{\$[A-Z0-9_.]+\}")
LLD_RE = re.compile(r"\{#[A-Z0-9_.]+\}")
JSON_METRIC_RE = re.compile(r"\$\.metrics\['([^']+)'\]")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")


def load_profile_metrics(path: pathlib.Path) -> set[str]:
    out: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        for tok in (":raw", ":rate"):
            if line.endswith(tok):
                line = line[: -len(tok)].strip()
        out.add(line)
    return out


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
    assert t.get("description"), "template missing description"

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

    fast_metrics = load_profile_metrics(ROOT / "files/nvidiasmi-fast.metrics")
    slow_metrics = load_profile_metrics(ROOT / "files/nvidiasmi-slow.metrics")

    keys: set[str] = set()
    masters: set[str] = set()
    all_keys: set[str] = set()
    tr_names: set[str] = set()

    def check_profile_refs(pre: list[dict], master_key: str, where: str) -> None:
        allowed = fast_metrics if "fast" in master_key else slow_metrics
        for step in pre:
            if step["type"] == "JSONPATH":
                for mname in JSON_METRIC_RE.findall(step["parameters"][0]):
                    assert mname in allowed, f"{where}: metric {mname} missing from {master_key} profile"

    for it in t["items"]:
        check_uuid(it["uuid"], f"item:{it['key']}")
        assert it["key"] not in keys, f"duplicate key {it['key']}"
        keys.add(it["key"])
        all_keys.add(it["key"])
        assert it.get("description"), f"item missing description: {it['key']}"
        assert it["type"] in (expected_master_type, "DEPENDENT"), f"bad item type {it['type']}"
        if it["type"] == expected_master_type:
            masters.add(it["key"])
        else:
            assert it["master_item"]["key"] in masters, f"unknown master {it['master_item']}"
            check_profile_refs(it.get("preprocessing", []), it["master_item"]["key"], it["key"])
        for tr in it.get("triggers", []):
            check_uuid(tr["uuid"], f"trigger:{tr['name']}")
            tr_names.add(tr["name"])
            assert f"/{tname}/" in tr["expression"], f"trigger missing template name: {tr['expression']}"
            for tmpl_ref, key_ref in FUNC_REF_RE.findall(tr["expression"]):
                assert tmpl_ref == tname, f"bad template ref {tmpl_ref}"
                assert key_ref in all_keys or key_ref in keys, f"unknown key in trigger: {key_ref}"
            assert tr.get("description"), f"trigger missing description: {tr['name']}"
            assert tr.get("opdata"), f"trigger missing opdata: {tr['name']}"
            assert any(tg.get("tag") == "scope" for tg in tr.get("tags", [])), f"trigger missing scope tag: {tr['name']}"

    produced_lld = {"{#GPU.INST}", "{#GPU.NAME}", "{#GPU.UUID}", "{#GPU.INDEX}"}
    for dr in t["discovery_rules"]:
        check_uuid(dr["uuid"], f"lld:{dr['key']}")
        assert dr["type"] in (expected_master_type, "DEPENDENT"), f"bad LLD type: {dr['type']}"
        if dr["type"] == "DEPENDENT":
            assert dr["master_item"]["key"] in masters, f"unknown LLD master {dr['master_item']}"
        assert dr.get("description"), f"LLD missing description: {dr['key']}"
        proto_keys: set[str] = set()
        for ip in dr["item_prototypes"]:
            check_uuid(ip["uuid"], f"proto:{ip['key']}")
            assert ip["key"] not in keys and ip["key"] not in proto_keys, f"duplicate proto key {ip['key']}"
            proto_keys.add(ip["key"])
            assert ip.get("description"), f"proto missing description: {ip['key']}"
            assert "triggers" not in ip, f"use trigger_prototypes, not triggers on {ip['key']}"
            assert ip["master_item"]["key"] in masters, f"unknown proto master {ip['master_item']}"
            check_profile_refs(ip.get("preprocessing", []), ip["master_item"]["key"], ip["key"])
            for lld_m in LLD_RE.findall(yaml.safe_dump(ip)):
                assert lld_m in produced_lld, f"unknown LLD macro {lld_m} in {ip['key']}"
            for tp in ip.get("trigger_prototypes", []):
                check_uuid(tp["uuid"], f"trigproto:{tp['name']}")
                assert f"/{tname}/" in tp["expression"], f"trigproto missing template name: {tp['expression']}"
                assert tp.get("description"), f"trigproto missing description: {tp['name']}"
                assert tp.get("opdata"), f"trigproto missing opdata: {tp['name']}"
                assert any(tg.get("tag") == "scope" for tg in tp.get("tags", [])), f"trigproto missing scope tag: {tp['name']}"
        for gp in dr.get("graph_prototypes", []):
            check_uuid(gp["uuid"], f"graphproto:{gp['name']}")
            for gi in gp["graph_items"]:
                assert gi["item"]["host"] == tname
                assert gi["item"]["key"] in proto_keys, f"unknown graph item key {gi['item']['key']}"

    assert len(uuids) == len(set(uuids)), "duplicate UUIDs detected"

    used_macros = set(MACRO_RE.findall(raw))
    missing = used_macros - macros
    unused = macros - used_macros
    assert not missing, f"undefined macros: {missing}"
    assert not unused, f"unused macros: {unused}"

    try:
        import dukpy  # type: ignore

        sample = {
            "pmcd_ok": 1,
            "metrics": {
                "nvidiasmi.gpu.index": {"GPU-1111": 0},
                "nvidiasmi.gpu.uuid": {"GPU-1111": "GPU-1111"},
                "nvidiasmi.gpu.name": {"GPU-1111": "NVIDIA RTX Example"},
                "nvidiasmi.gpu.memory.used": {"GPU-1111": 2 * 1024**3},
                "nvidiasmi.gpu.memory.total": {"GPU-1111": 8 * 1024**3},
            },
        }
        js_code = dr["preprocessing"][0]["parameters"][0]
        disc = json.loads(dukpy.evaljs(f"var value = {json.dumps(json.dumps(sample))}; (function(){{ {js_code} }})()"))
        assert disc == [{"{#GPU.INST}": "GPU-1111", "{#GPU.NAME}": "NVIDIA RTX Example", "{#GPU.UUID}": "GPU-1111", "{#GPU.INDEX}": "0"}]
        print("  dukpy JS discovery test: OK")
    except ImportError:
        print("  dukpy not installed: skipped JS engine test")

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
