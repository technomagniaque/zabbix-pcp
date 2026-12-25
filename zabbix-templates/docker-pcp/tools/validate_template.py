#!/usr/bin/env python3
"""Static validator for template_docker_pcp_agent2*.yaml."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL_PASSIVE = ROOT / "template_docker_pcp_agent2.yaml"
TPL_ACTIVE = ROOT / "template_docker_pcp_agent2_active.yaml"
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
MACRO_RE = re.compile(r"\{\$[A-Z0-9_.]+\}")
LLD_RE = re.compile(r"\{#[A-Z0-9_.]+\}")
JSON_METRIC_RE = re.compile(r"\$\.metrics\['([^']+)'\]")
JS_METRIC_RE = re.compile(r"m\['([^']+)'\]")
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


def eval_js_cases(t: dict, dr: dict) -> None:
    def run_js(code: str, val_str: str) -> str:
        try:
            import dukpy  # type: ignore

            return str(dukpy.evaljs(f"var value = {json.dumps(val_str)}; (function(){{ {code} }})()"))
        except ImportError:
            node = shutil.which("node")
            if not node:
                raise
            script = (
                f"const value = {json.dumps(val_str)};\n"
                f"const res = (function(){{\n{code}\n}})();\n"
                "process.stdout.write(String(res));\n"
            )
            return subprocess.check_output([node, "-e", script], text=True, stderr=subprocess.DEVNULL)

    engine = None
    try:
        import dukpy  # type: ignore  # noqa: F401

        engine = "dukpy"
    except ImportError:
        if shutil.which("node"):
            engine = "node"
    if not engine:
        print("  dukpy/node not installed: skipped JS engine test")
        return

    cid = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    js_lld = dr["preprocessing"][0]["parameters"][0]
    lld_ok = {"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"docker": 0}, "docker.name": {cid: "/web", "17": "ghost"}}}
    assert json.loads(run_js(js_lld, json.dumps(lld_ok))) == [
        {"{#PCP.INST}": cid, "{#CONTAINER.NAME}": "web", "{#CONTAINER.SHORT_ID}": cid[:12]}]
    # No container left: empty list. Unknown state: discarded, so that the known containers are not taken for removed ones.
    assert run_js(js_lld, json.dumps({"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"docker": 0}}})) == "[]"
    unknown = dr["preprocessing"][1]
    assert unknown["type"] == "NOT_MATCHES_REGEX" and unknown["error_handler"] == "DISCARD_VALUE"
    for doc in ({"pmcd_ok": 0, "metrics": {}}, {"pmcd_ok": 1, "metrics": {}}, {"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"docker": 1}}}):
        assert re.search(unknown["parameters"][0], run_js(js_lld, json.dumps(doc)))
    assert dr["enabled_lifetime_type"] == "DISABLE_IMMEDIATELY", "removed containers must not stay in the configuration cache"

    by_key = {it["key"]: it["preprocessing"][0]["parameters"][0] for it in t["items"] if it.get("preprocessing")}
    proto_item_by_key = {ip["key"]: ip for ip in dr["item_prototypes"] if ip.get("preprocessing")}
    proto_by_key = {k: ip["preprocessing"][0]["parameters"][0] for k, ip in proto_item_by_key.items()}

    sample_ok = {
        "pmcd_ok": 1,
        "metrics": {
            "pmcd.agent.status": {"docker": 0, "linux": 0},
            "docker.control.timing": 1,
            "docker.running": {cid: 1, "stopped_id": 0},
            "docker.paused": {cid: 0, "stopped_id": 0},
            "docker.restarting": {cid: 0, "stopped_id": 0},
            "docker.memory_stats.usage": {cid: 512 * 1024**2},
            "docker.memory_stats.limit": {cid: 1024**3},
            "docker.cpu_stats.cpu_usage.total_usage": {cid: 5e8},
            "docker.cpu_stats.system_cpu_usage": {cid: 4e9},
        },
    }
    sample_absent = {"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"linux": 0}}}
    sample_empty = {"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"docker": 0}, "docker.control.timing": 1}}

    assert run_js(by_key["pcp.docker.pmda.present"], json.dumps(sample_ok)) == "1"
    assert run_js(by_key["pcp.docker.pmda.present"], json.dumps(sample_absent)) == "0"
    assert run_js(by_key["pcp.docker.pmda.status"], json.dumps(sample_ok)) == "0"
    assert run_js(by_key["pcp.docker.pmda.status"], json.dumps(sample_absent)) == "255"
    assert run_js(by_key["pcp.docker.containers.total"], json.dumps(sample_ok)) == "2"
    assert run_js(by_key["pcp.docker.containers.running"], json.dumps(sample_ok)) == "1"
    assert run_js(by_key["pcp.docker.containers.stopped"], json.dumps(sample_ok)) == "1"
    assert run_js(by_key["pcp.docker.containers.total"], json.dumps(sample_empty)) == "0"

    mem_steps = proto_item_by_key["docker.memory_stats.usage.pct[{#PCP.INST}]"]["preprocessing"]
    assert len(mem_steps) >= 2 and mem_steps[0]["type"] == "JAVASCRIPT"
    assert mem_steps[1]["type"] == "MATCHES_REGEX" and mem_steps[1].get("error_handler") == "DISCARD_VALUE"
    mem_regex = re.compile(mem_steps[1]["parameters"][0])
    mem_js = proto_by_key["docker.memory_stats.usage.pct[{#PCP.INST}]"].replace("{#PCP.INST}", cid)
    cpu_js = proto_by_key["docker.cpu_stats.host_pct[{#PCP.INST}]"].replace("{#PCP.INST}", cid)

    def eval_mem_pct(payload: dict) -> str | None:
        raw = run_js(mem_js, json.dumps(payload))
        return raw if mem_regex.search(raw) else None

    assert eval_mem_pct(sample_ok) == "50"
    assert run_js(cpu_js, json.dumps(sample_ok)) == "12.5"

    # Running container on cgroup v2 (rss=0, cache=0, real usage/limit)
    sample_cgroup_v2 = {
        "pmcd_ok": 1,
        "metrics": {
            "docker.running": {cid: 1},
            "docker.memory_stats.usage": {cid: 1974272},
            "docker.memory_stats.limit": {cid: 268435456},
            "docker.memory_stats.stats.rss": {cid: 0},
            "docker.memory_stats.stats.cache": {cid: 0},
            "docker.cpu_stats.cpu_usage.total_usage": {cid: 2e8},
            "docker.cpu_stats.system_cpu_usage": {cid: 4e9},
        },
    }
    assert eval_mem_pct(sample_cgroup_v2) == "0.74"
    assert run_js(cpu_js, json.dumps(sample_cgroup_v2)) == "5"

    # Stopped container (docker.running=0) with zeroed metrics or missing metrics: returns 0, never throws
    sample_stopped_zero = {
        "pmcd_ok": 1,
        "metrics": {
            "docker.running": {cid: 0},
            "docker.memory_stats.usage": {cid: 0},
            "docker.memory_stats.limit": {cid: 0},
            "docker.cpu_stats.cpu_usage.total_usage": {cid: 0},
            "docker.cpu_stats.system_cpu_usage": {cid: 0},
        },
    }
    sample_stopped_missing = {"pmcd_ok": 1, "metrics": {"docker.running": {cid: 0}}}
    for p in (sample_stopped_zero, sample_stopped_missing):
        assert eval_mem_pct(p) == "0"
        assert run_js(cpu_js, json.dumps(p)) == "0"

    # Missing metrics / zero system CPU / zero or unlimited (> 2^62) memory limit: never throws
    cpu_steps = proto_item_by_key["docker.cpu_stats.host_pct[{#PCP.INST}]"]["preprocessing"]
    assert cpu_steps[1]["type"] == "MATCHES_REGEX" and cpu_steps[1].get("error_handler") == "DISCARD_VALUE"
    for raw in ("0", "12.5", "100"):
        assert re.search(cpu_steps[1]["parameters"][0], raw)
    # A removed container has no metric: a 0 every second would fill the history for nothing
    for doc in ({"pmcd_ok": 1, "metrics": {}}, {"pmcd_ok": 0, "metrics": {}}):
        assert not re.search(cpu_steps[1]["parameters"][0], run_js(cpu_js, json.dumps(doc)))
    assert run_js(cpu_js, json.dumps({"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}, "docker.cpu_stats.cpu_usage.total_usage": {cid: 0}, "docker.cpu_stats.system_cpu_usage": {cid: 0}}})) == "0"

    for p in (
        {"pmcd_ok": 1, "metrics": {}},
        {"pmcd_ok": 0, "metrics": {}},
        {"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}}},
        {"pmcd_ok": 1, "metrics": {"docker.memory_stats.usage": {cid: 10}, "docker.memory_stats.limit": {cid: 0}}},
        {"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}, "docker.memory_stats.usage": {cid: 1974272}, "docker.memory_stats.limit": {cid: 0}}},
        {"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}, "docker.memory_stats.usage": {cid: 1974272}, "docker.memory_stats.limit": {cid: 9223372036854771712}}},
        {"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}, "docker.memory_stats.usage": {cid: 1974272}, "docker.memory_stats.limit": {cid: (1 << 62) + 4096}}},
    ):
        assert eval_mem_pct(p) is None, f"expected discarded (absent) percentage for {p}"

    # Boundary: limit == 2^62 is still considered a finite limit
    assert eval_mem_pct({"pmcd_ok": 1, "metrics": {"docker.running": {cid: 1}, "docker.memory_stats.usage": {cid: 1 << 61}, "docker.memory_stats.limit": {cid: 1 << 62}}}) == "50"

    # Values as the PMDA gives them: 2 for paused, 4 for restarting
    flags = {"pmcd_ok": 1, "metrics": {"pmcd.agent.status": {"docker": 0}, "docker.running": {"a": 1, "b": 1, "c": 1}, "docker.paused": {"a": 2, "b": 0, "c": 0}, "docker.restarting": {"a": 0, "b": 4, "c": 0}}}
    for state, given in (("paused", "2"), ("restarting", "4")):
        assert run_js(by_key[f"pcp.docker.containers.{state}"], json.dumps(flags)) == "1"
        step = proto_item_by_key[f"docker.{state}[{{#PCP.INST}}]"]["preprocessing"][1]["parameters"][0]
        assert [run_js(step, v) for v in (given, "0")] == ["1", "0"]

    # Docker stopped: every rate is 0 while a container is said to run
    moving = by_key["pcp.docker.stats.fresh"]
    frozen = {**sample_ok, "metrics": {**sample_ok["metrics"], "docker.cpu_stats.system_cpu_usage": {cid: 0}}}
    idle = {**frozen, "metrics": {**frozen["metrics"], "docker.running": {cid: 0}}}
    assert run_js(moving, json.dumps(sample_ok)) == "1"
    assert run_js(moving, json.dumps(frozen)) == "0"

    # Host-level health/summary JS: the value is discarded on pmcd_ok=0, or without the docker PMDA. An exception would make the item unsupported.
    steps_by_key = {it["key"]: it["preprocessing"] for it in t["items"] if it.get("preprocessing")}
    down = {"pmcd_ok": 0, "metrics": {}}
    for key, payload in [
        ("pcp.docker.pmda.present", down), ("pcp.docker.pmda.status", down), ("pcp.docker.stats.fresh", down), ("pcp.docker.stats.fresh", idle),
        *((f"pcp.docker.containers.{mode}", doc) for mode in ("total", "running", "stopped", "paused", "restarting") for doc in (down, sample_absent)),
    ]:
        script, discard = steps_by_key[key]
        assert discard["type"] == "NOT_MATCHES_REGEX" and discard["error_handler"] == "DISCARD_VALUE"
        assert re.search(discard["parameters"][0], run_js(script["parameters"][0], json.dumps(payload))), f"{key}: expected no value"
    print(f"  {engine} JS discovery & preprocessing tests (incl. stopped/unlimited/cgroup v2): OK")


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

    fast_metrics = load_profile_metrics(ROOT / "files/docker-fast.metrics")
    slow_metrics = load_profile_metrics(ROOT / "files/docker-slow.metrics")

    keys: set[str] = set()
    masters: set[str] = set()
    tr_names: set[str] = set()

    def check_profile_refs(pre: list[dict], master_key: str, where: str) -> None:
        allowed = fast_metrics if "fast" in master_key else slow_metrics
        for step in pre:
            if step["type"] == "JSONPATH":
                for mname in JSON_METRIC_RE.findall(step["parameters"][0]):
                    assert mname in allowed, f"{where}: metric {mname} missing from {master_key} profile"
            elif step["type"] == "JAVASCRIPT":
                for mname in JS_METRIC_RE.findall(step["parameters"][0]):
                    assert mname in allowed, f"{where}: JS metric {mname} missing from {master_key} profile"

    for it in t["items"]:
        check_uuid(it["uuid"], f"item:{it['key']}")
        assert it["key"] not in keys, f"duplicate key {it['key']}"
        keys.add(it["key"])
        assert it.get("description"), f"item missing description: {it['key']}"
        assert it["type"] in (expected_master_type, "DEPENDENT"), f"bad item type {it['type']}"
        if it["type"] == expected_master_type:
            masters.add(it["key"])
        else:
            assert it["master_item"]["key"] in masters, f"unknown master {it['master_item']}"
            check_profile_refs(it.get("preprocessing", []), it["master_item"]["key"], it["key"])

    for it in t["items"]:
        for tr in it.get("triggers", []):
            check_uuid(tr["uuid"], f"trigger:{tr['name']}")
            assert tr["name"] not in tr_names, f"duplicate trigger name: {tr['name']}"
            tr_names.add(tr["name"])
            assert f"/{tname}/" in tr["expression"], f"trigger missing template name: {tr['expression']}"
            for tmpl_ref, key_ref in FUNC_REF_RE.findall(tr["expression"]):
                assert tmpl_ref == tname, f"bad template ref {tmpl_ref}"
                assert key_ref in keys, f"unknown key in trigger: {key_ref}"
            assert tr.get("description"), f"trigger missing description: {tr['name']}"
            assert tr.get("opdata"), f"trigger missing opdata: {tr['name']}"
            assert any(tg.get("tag") == "scope" for tg in tr.get("tags", [])), f"trigger missing scope tag: {tr['name']}"

    produced_lld = {"{#PCP.INST}", "{#CONTAINER.NAME}", "{#CONTAINER.SHORT_ID}"}
    for dr in t["discovery_rules"]:
        check_uuid(dr["uuid"], f"lld:{dr['key']}")
        assert dr["type"] == "DEPENDENT" and dr["master_item"]["key"] in masters, f"LLD must read a master item: {dr['key']}"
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
        for ip in dr["item_prototypes"]:
            for tp in ip.get("trigger_prototypes", []):
                check_uuid(tp["uuid"], f"trigproto:{tp['name']}")
                assert tp["name"] not in tr_names, f"duplicate trigger prototype name: {tp['name']}"
                tr_names.add(tp["name"])
                assert f"/{tname}/" in tp["expression"], f"trigproto missing template name: {tp['expression']}"
                for tmpl_ref, key_ref in FUNC_REF_RE.findall(tp["expression"]):
                    assert tmpl_ref == tname, f"bad template ref {tmpl_ref}"
                    assert key_ref in keys or key_ref in proto_keys, f"unknown key in trigproto: {key_ref}"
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

    eval_js_cases(t, dr)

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
