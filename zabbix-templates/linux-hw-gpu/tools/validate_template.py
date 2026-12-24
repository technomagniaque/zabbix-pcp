#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_linux_hw_gpu_zabbix_agent.yaml.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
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

UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
LLD_MACRO_RE = re.compile(r"\{#([A-Z0-9_.]+)\}")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"raw", "health", "inventory", "performance", "cpu", "memory", "network", "os", "application", "device", "power", "temperature", "sensor"}
SCOPES = {"performance", "availability", "capacity", "notice", "security"}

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


def all_triggers(tpl: dict):
    for t in tpl.get("host_triggers", []):
        yield t, False
    for i in tpl.get("items", []):
        for t in i.get("triggers", []):
            yield t, False
    for r in tpl.get("discovery_rules", []):
        for p in r.get("item_prototypes", []):
            for t in p.get("trigger_prototypes", []):
                yield t, True
        for t in r.get("trigger_prototypes", []):
            yield t, True


def run_js(script: str, value: str):
    try:
        import dukpy
        return dukpy.evaljs("var f = function (value) {\n" + script + "\n}; f(dukpy.value);", value=value)
    except ImportError:
        wrapper = (
            "const value = JSON.parse(process.argv[1]);\n"
            "var f = function (value) {\n" + script + "\n};\n"
            "process.stdout.write(JSON.stringify(f(value)));\n"
        )
        r = subprocess.run(["node", "-e", wrapper, json.dumps(value)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())
        return json.loads(r.stdout)


def jsonpath_eval(path: str, value: str):
    data = json.loads(value)
    tokens = re.findall(r"\.([A-Za-z_][\w]*)|\['([^']*)'\]", path[1:])
    for a, b in tokens:
        k = a or b
        if not isinstance(data, dict) or k not in data:
            raise KeyError(path)
        data = data[k]
    return data if isinstance(data, str) else json.dumps(data)


def apply_steps(steps: list[dict], value: str, lld: dict | None = None):
    for s in steps:
        p = [x if lld is None else re.sub(r"\{#[A-Z0-9_.]+\}", lambda m: lld[m.group(0)], x)
             for x in s.get("parameters", [])]
        t = s["type"]
        if t == "JSONPATH":
            try:
                value = jsonpath_eval(p[0], value)
            except KeyError:
                if s.get("error_handler") == "DISCARD_VALUE":
                    return None
                raise
        elif t == "JAVASCRIPT":
            res = run_js(p[0], value)
            value = res if isinstance(res, str) else json.dumps(res)
        elif t in ("DISCARD_UNCHANGED_HEARTBEAT", "CHANGE_PER_SECOND", "CHECK_NOT_SUPPORTED"):
            pass
        else:
            raise ValueError(t)
    return value


def check_structure(data: dict) -> dict:
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"version {zx.get('version')!r}")
    tpl = zx["templates"][0]
    seen: dict[str, str] = {}
    for path, node in walk(zx):
        if "uuid" in node:
            u = str(node["uuid"])
            if not UUID_RE.match(u):
                err(f"{path}: invalid UUIDv4 {u!r}")
            if u in seen:
                err(f"{path}: duplicate UUID {u}")
            seen[u] = path
    print(f"  uuids: {len(seen)} unique UUIDv4")
    tpl["host_triggers"] = zx.get("triggers", [])

    items = {i["key"]: i for i in tpl.get("items", [])}
    protos = {}
    for r in tpl.get("discovery_rules", []):
        if not r["key"].endswith(".discovery") or not r["name"].endswith("discovery"):
            err(f"LLD {r['name']}: name/key must end with discovery")
        for p in r.get("item_prototypes", []):
            if "triggers" in p:
                err(f"item_prototype {p['key']}: use 'trigger_prototypes', not 'triggers'")
            protos[p["key"]] = p
    all_keys = set(items) | set(protos)

    for path, node in walk(zx):
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in all_keys:
            err(f"{path}: missing master_item {mi.get('key')}")
        it = node.get("item")
        if isinstance(it, dict) and "key" in it and it["key"] not in all_keys:
            err(f"{path}: missing graph item {it['key']}")

    for it in list(items.values()) + list(protos.values()):
        if not it.get("description"):
            err(f"item {it['key']}: missing description")
        comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
        if not comps or any(c not in COMPONENTS for c in comps):
            err(f"item {it['key']}: invalid component tag {comps}")

    tr_map = {}
    for t, is_proto in all_triggers(tpl):
        if not t.get("description"):
            err(f"trigger {t['name']}: missing description")
        if t["priority"] in ("NOT_CLASSIFIED", "DISASTER"):
            err(f"trigger {t['name']}: disallowed priority {t['priority']}")
        scopes = [x["value"] for x in t.get("tags", []) if x["tag"] == "scope"]
        if len(scopes) != 1 or scopes[0] not in SCOPES:
            err(f"trigger {t['name']}: invalid scope {scopes}")
        for h, k in FUNC_REF_RE.findall(t.get("expression", "")):
            if h != tpl["template"] or k not in all_keys:
                err(f"trigger {t['name']}: bad reference /{h}/{k}")
        tr_map[(t["name"], t["expression"])] = (t, is_proto)

    for t, _ in all_triggers(tpl):
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"]) not in tr_map:
                err(f"trigger {t['name']}: missing dependency {d['name']}")

    defined = {m["macro"][2:-1] for m in tpl.get("macros", [])}
    used = set()
    for s in strings({k: v for k, v in tpl.items() if k != "macros"}):
        used |= set(USER_MACRO_RE.findall(s))
    for m in sorted(used - defined):
        err(f"macro {{${m}}} used but undefined")
    for m in sorted(defined - used):
        err(f"macro {{${m}}} defined but unused")
    print(f"  items: {len(items)}, prototypes: {len(protos)}, triggers: {len(tr_map)}, macros: {len(used)}/{len(defined)}")
    return tpl


def check_end_to_end(tpl: dict) -> None:
    engine = "Duktape"
    try:
        import dukpy  # noqa: F401
    except ImportError:
        if not shutil.which("node"):
            err("dukpy or node required")
            return
        engine = "node (dukpy not installed)"

    sample = json.dumps({
        "schema": 1, "exporter_version": "1.0.0", "seq": 10, "ts": 1700000000, "poll_fast_ms": 2.4,
        "gpus": {"card1": {"busy_pct": 12, "vram_used": 1000, "vram_total": 4000, "gtt_used": 200, "gtt_total": 8000,
                           "sclk_hz": 500000000, "mclk_hz": 1000000000, "vdd_mv": 750, "power_w": 25.5,
                           "temp_edge_c": 41.0, "temp_junction_c": 44.0, "temp_mem_c": 46.0, "fan_rpm": 1200}},
        "cpu_freq": {"avg_hz": 3100000000, "min_hz": 3000000000, "max_hz": 3200000000, "cores": {"0": 3100000000, "1": 3200000000}},
        "cpu_temp": {"package_c": 48.0, "cores": {"0": 42.0, "1": 43.0}},
        "nvme": {"nvme0": {"model": "GENERIC NVME", "temp_composite_c": 34.0, "temp_sensor1_c": 35.0, "temp_alarm": 0}},
        "thermal": {"nic0_1": {"name": "nic0", "label": "nic0:temp1", "temp_c": 65.0}},
        "nics": {"eth0": {"operstate": "up", "tx_dropped": 0, "rx_errors": 1, "tx_errors": 0}},
        "rdma": {"mlx0:1": {"active": 1, "state": "4: ACTIVE"}},
        "vm": {"pswpin": 0, "pswpout": 0, "pgfault": 1000, "pgmajfault": 5},
        "net_snmp": {"tcp_curr_estab": 12, "tcp_in_segs": 500, "tcp_out_segs": 400, "tcp_retrans_segs": 1,
                     "udp_in_dgrams": 50, "udp_out_dgrams": 40, "udp_rcvbuf_errs": 0},
        "kernel": {"entropy_avail": 256, "file_nr_alloc": 5000},
        "system": {"systemd_active": 200, "systemd_failed": 0, "libvirt_available": 1, "libvirt_running": 1},
    })

    rules = {r["key"]: r for r in tpl["discovery_rules"]}
    for rk, expect_len in [
        ("lhw.gpu.discovery", 1), ("lhw.cpu.core.discovery", 2), ("lhw.nvme.discovery", 1),
        ("lhw.thermal.discovery", 1), ("lhw.nic.discovery", 1), ("lhw.rdma.discovery", 1),
    ]:
        rows = json.loads(apply_steps(rules[rk]["preprocessing"], sample))
        if len(rows) != expect_len:
            err(f"{rk}: expected {expect_len} rows, got {rows}")

    # Test prototype extraction on sample
    gpu_p = {p["key"].split("[")[0]: p for p in rules["lhw.gpu.discovery"]["item_prototypes"]}
    if apply_steps(gpu_p["lhw.gpu.power"]["preprocessing"], sample, {"{#LHW.GPU}": "card1"}) != "25.5":
        err("gpu power extraction failed")
    nv_p = {p["key"].split("[")[0]: p for p in rules["lhw.nvme.discovery"]["item_prototypes"]}
    if apply_steps(nv_p["lhw.nvme.temp.alarm"]["preprocessing"], sample, {"{#LHW.NVME}": "nvme0"}) != "0":
        err("nvme alarm extraction failed")

    # systemctl fails for a user made up by DynamicUser alone, and failed units are then never counted
    if "\nUser=zabbix\n" not in (gen.ROOT / "files" / "linux-hw-gpu-exporter.service").read_text(encoding="utf-8"):
        err("the service must run as the user of the agent")

    # Verify exporter syntax/import cleanly
    sys.dont_write_bytecode = True
    ep = gen.ROOT / "files" / "linux-hw-gpu-exporter"
    loader = importlib.machinery.SourceFileLoader("lhw_exp", str(ep))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    if mod.VERSION != "1.0.0":
        err("exporter version mismatch")

    print(f"  end to end: 6 LLD rules + JSONPath/JS ({engine}) + exporter load OK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template", nargs="?", type=Path, default=gen.OUTPUT)
    args = ap.parse_args()
    print(f"checking {args.template}")
    data = yaml.safe_load(args.template.read_text(encoding="utf-8"))
    tpl = check_structure(data)
    if tpl:
        check_end_to_end(tpl)
    if args.template.resolve() == gen.OUTPUT.resolve():
        r = subprocess.run([sys.executable, str(HERE / "generate_template.py"), "--check"], capture_output=True, text=True)
        if r.returncode:
            err(r.stderr.strip())
        else:
            print("  generator: file up to date")
    if errors:
        print("FAIL")
        for e in errors:
            print("  -", e)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
