#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_linux_kernel_hw_zabbix_agent.yaml.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import json
import os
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
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"raw", "cpu", "memory", "network", "os", "storage", "temperature"}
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


def all_triggers(zx: dict, tpl: dict):
    for i in tpl.get("items", []):
        for t in i.get("triggers", []):
            yield t
    for t in zx.get("triggers", []):
        yield t


def run_js(script: str, value: str):
    try:
        import dukpy
        wrapper = "var f = function (value) {\n" + script + "\n}; f(dukpy.value);"
        return dukpy.evaljs(wrapper, value=value)
    except ImportError:
        if not shutil.which("node"):
            raise RuntimeError("dukpy or node required for JAVASCRIPT preprocessing")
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


def apply_steps(steps: list[dict], value: str):
    for s in steps:
        p = s.get("parameters", [])
        t = s["type"]
        if t == "JSONPATH":
            try:
                value = jsonpath_eval(p[0], value)
            except KeyError:
                if s.get("error_handler") == "DISCARD_VALUE":
                    return None
                raise
        elif t == "JAVASCRIPT":
            try:
                res = run_js(p[0], value)
                value = res if isinstance(res, str) else json.dumps(res)
            except Exception:  # noqa: BLE001
                if s.get("error_handler") == "DISCARD_VALUE":
                    return None
                raise
        elif t in ("DISCARD_UNCHANGED_HEARTBEAT", "CHANGE_PER_SECOND"):
            pass
        else:
            raise ValueError(t)
    return value


def check_structure(data: dict) -> dict:
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"version {zx.get('version')!r}")
    tpl = zx["templates"][0]
    is_active = tpl["name"].endswith(" (active)")
    expected_host = gen.T_ACTIVE_HOST if is_active else gen.T
    expected_name = gen.T_ACTIVE_NAME if is_active else gen.T
    if tpl["template"] != expected_host or tpl["name"] != expected_name:
        err(f"unexpected template/name {(tpl['template'], tpl['name'])!r}, expected {(expected_host, expected_name)!r}")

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

    items = {i["key"]: i for i in tpl.get("items", [])}
    all_keys = set(items)
    graph_names = {g["name"] for g in zx.get("graphs", [])}

    for k in (gen.MASTER_FAST, gen.MASTER_SLOW):
        it_type = items[k].get("type", "ZABBIX_PASSIVE")
        expected_type = "ZABBIX_ACTIVE" if is_active else "ZABBIX_PASSIVE"
        if it_type != expected_type:
            err(f"master item {k}: expected type {expected_type}, got {it_type}")
    for dr in tpl.get("discovery_rules", []):
        dr_type = dr.get("type", "ZABBIX_PASSIVE")
        expected_type = "ZABBIX_ACTIVE" if is_active else "ZABBIX_PASSIVE"
        if dr_type != expected_type:
            err(f"discovery rule {dr['key']}: expected type {expected_type}, got {dr_type}")
    for it in items.values():
        if it["key"] not in (gen.MASTER_FAST, gen.MASTER_SLOW) and it.get("type") != "DEPENDENT":
            err(f"item {it['key']}: expected DEPENDENT, got {it.get('type')}")

    for path, node in walk(zx):
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in all_keys:
            err(f"{path}: missing master_item {mi.get('key')}")
        it = node.get("item")
        if isinstance(it, dict) and "key" in it and it["key"] not in all_keys:
            err(f"{path}: missing graph item {it['key']}")

    for dash in tpl.get("dashboards", []):
        for page in dash.get("pages", []):
            for w in page.get("widgets", []):
                for f in w.get("fields", []):
                    if f.get("type") == "GRAPH":
                        gname = f["value"]["name"]
                        if gname not in graph_names:
                            err(f"dashboard {dash['name']}: missing graph {gname!r}")

    for it in items.values():
        if not it.get("description"):
            err(f"item {it['key']}: missing description")
        comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
        if not comps or any(c not in COMPONENTS for c in comps):
            err(f"item {it['key']}: invalid component tag {comps}")

    tr_map = {}
    for t in all_triggers(zx, tpl):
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
        tr_map[(t["name"], t["expression"])] = t

    for t in all_triggers(zx, tpl):
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"]) not in tr_map:
                err(f"trigger {t['name']}: missing dependency {d['name']}")

    # Macros
    defined = {m["macro"][2:-1] for m in tpl.get("macros", [])}
    for m in sorted(defined):
        if not m.startswith("LKH."):
            err(f"macro {{${m}}} does not use LKH.* namespace")
    used = set()
    for s in strings({k: v for k, v in zx.items() if k != "templates"}):
        used |= set(USER_MACRO_RE.findall(s))
    for s in strings({k: v for k, v in tpl.items() if k != "macros"}):
        used |= set(USER_MACRO_RE.findall(s))
    for m in sorted(used - defined):
        err(f"macro {{${m}}} used but undefined")
    for m in sorted(defined - used):
        err(f"macro {{${m}}} defined but unused")

    print(
        f"  items: {len(items)}, triggers: {len(tr_map)}, "
        f"graphs: {len(graph_names)}, macros: {len(used)}/{len(defined)}"
    )
    return tpl


def check_end_to_end(tpl: dict) -> None:
    collector = gen.ROOT / "files" / "linux-telemetry.sh"
    if not collector.is_file():
        err(f"missing collector script: {collector}")
        return

    engine = "JSONPath"
    try:
        import dukpy  # noqa: F401
        js_engine = "Duktape"
    except ImportError:
        js_engine = "node" if shutil.which("node") else "none"

    # 1. Execute real Go plugin zabbix-agent2-plugin-linux-telemetry (preferred) or fallback script
    plugin_candidates = [
        os.environ.get("ZBX_LINUX_TELEMETRY_PLUGIN", ""),
        str(gen.ROOT.parent.parent / "zabbix-agent2-plugins" / "bin" / "zabbix-agent2-plugin-linux-telemetry"),
        shutil.which("zabbix-agent2-plugin-linux-telemetry") or "",
    ]
    plugin_bin = next((Path(p) for p in plugin_candidates if p and Path(p).is_file()), None)
    plugin_src_dir = gen.ROOT.parent.parent / "zabbix-agent2-plugins" / "linux-telemetry"
    go_bin = shutil.which("go")

    real_outputs: dict[str, str] = {}
    if plugin_bin is not None:
        collector_label = f"Go plugin {plugin_bin.name}"
        cmds = {
            gen.MASTER_FAST: [str(plugin_bin), "--test", "linux.fast"],
            gen.MASTER_SLOW: [str(plugin_bin), "--test", "linux.slow"],
        }
    elif plugin_src_dir.is_dir() and go_bin:
        collector_label = "Go plugin (go run)"
        cmds = {
            gen.MASTER_FAST: [go_bin, "-C", str(plugin_src_dir), "run", ".", "--test", "linux.fast"],
            gen.MASTER_SLOW: [go_bin, "-C", str(plugin_src_dir), "run", ".", "--test", "linux.slow"],
        }
    else:
        collector_label = "fallback linux-telemetry.sh"
        cmds = {
            gen.MASTER_FAST: ["sh", str(collector), "fast"],
            gen.MASTER_SLOW: ["sh", str(collector), "slow"],
        }

    for master_key, cmd in cmds.items():
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            err(f"{collector_label} {master_key} failed (rc={r.returncode}): {r.stderr.strip()}")
            return
        raw = r.stdout.strip()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            err(f"{collector_label} {master_key} invalid JSON: {exc}: {raw!r}")
            return
        if not isinstance(parsed, dict):
            err(f"{collector_label} {master_key} expected JSON object, got {type(parsed).__name__}")
            return
        real_outputs[master_key] = raw

    items = {i["key"]: i for i in tpl["items"]}
    dep_fast = [i for i in items.values() if i.get("master_item", {}).get("key") == gen.MASTER_FAST]
    dep_slow = [i for i in items.values() if i.get("master_item", {}).get("key") == gen.MASTER_SLOW]
    if len(dep_fast) != 17 or len(dep_slow) != 4:
        err(f"expected 17 fast + 4 slow dependent items, got {len(dep_fast)} + {len(dep_slow)}")

    optional_hwmon = {"linux.hwmon.cpu_max_c", "linux.hwmon.nvme_max_c"}
    for it in dep_fast + dep_slow:
        mkey = it["master_item"]["key"]
        val = apply_steps(it["preprocessing"], real_outputs[mkey])
        if val is None:
            if it["key"] in optional_hwmon:
                continue
            err(f"real collector output discarded unexpectedly for {it['key']}")
            continue
        try:
            float(val)
        except ValueError:
            err(f"non-numeric value {val!r} for {it['key']} from real collector")

    # 2. Verify optional hwmon fields discard cleanly when absent from slow JSON
    no_hwmon = json.dumps({"systemd_failed": 0, "systemd_active": 42})
    if apply_steps(items["linux.systemd.active_units"]["preprocessing"], no_hwmon) != "42":
        err("systemd_active expected 42 on no-hwmon payload")
    if apply_steps(items["linux.systemd.failed_units"]["preprocessing"], no_hwmon) != "0":
        err("systemd_failed expected 0 on no-hwmon payload")
    if apply_steps(items["linux.hwmon.cpu_max_c"]["preprocessing"], no_hwmon) is not None:
        err("hwmon_cpu_max_c should discard cleanly when field is absent")
    if apply_steps(items["linux.hwmon.nvme_max_c"]["preprocessing"], no_hwmon) is not None:
        err("hwmon_nvme_max_c should discard cleanly when field is absent")

    # 3. Verify synthetic full payload exact extraction
    synth_fast = json.dumps({
        "vm_pswpin": 10, "vm_pswpout": 20, "vm_pgfault": 3000, "vm_pgmajfault": 5,
        "tcp_curr_estab": 18, "tcp_in_segs": 10000, "tcp_out_segs": 9000, "tcp_retrans_segs": 3,
        "udp_in_dgrams": 500, "udp_out_dgrams": 450, "udp_rcvbuf_errs": 1,
        "softnet_packets": 200000, "softnet_dropped": 2, "softnet_time_squeeze": 7,
        "entropy_avail": 256, "file_nr_alloc": 4096, "cpu_freq_avg_hz": 2400000000,
    })
    synth_slow = json.dumps({
        "systemd_failed": 1, "systemd_active": 95, "hwmon_cpu_max_c": 62.5, "hwmon_nvme_max_c": 41.0,
    })
    expected = {
        "linux.vm.pswpin.rate": "10",
        "linux.vm.pswpout.rate": "20",
        "linux.vm.pgfault.rate": "3000",
        "linux.vm.pgmajfault.rate": "5",
        "linux.tcp.curr_estab": "18",
        "linux.tcp.in_segs.rate": "10000",
        "linux.tcp.out_segs.rate": "9000",
        "linux.tcp.retrans_segs.rate": "3",
        "linux.udp.in_dgrams.rate": "500",
        "linux.udp.out_dgrams.rate": "450",
        "linux.udp.rcvbuf_errs.rate": "1",
        "linux.softnet.packets.rate": "200000",
        "linux.softnet.dropped.rate": "2",
        "linux.softnet.time_squeeze.rate": "7",
        "linux.kernel.entropy_avail": "256",
        "linux.fs.file_nr_alloc": "4096",
        "linux.cpu.freq_avg_hz": "2400000000",
        "linux.systemd.failed_units": "1",
        "linux.systemd.active_units": "95",
        "linux.hwmon.cpu_max_c": "62.5",
        "linux.hwmon.nvme_max_c": "41.0",
    }
    for k, exp_v in expected.items():
        payload = synth_fast if items[k]["master_item"]["key"] == gen.MASTER_FAST else synth_slow
        got = apply_steps(items[k]["preprocessing"], payload)
        if got != exp_v:
            err(f"synthetic {k}: expected {exp_v!r}, got {got!r}")

    print(
        f"  end to end: {collector_label} (fast+slow) + 21 items + "
        f"optional hwmon discard OK ({engine}, JS fallback: {js_engine})"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template", nargs="?", type=Path, default=gen.OUTPUT)
    args = ap.parse_args()
    print(f"checking {args.template}")
    data = yaml.safe_load(args.template.read_text(encoding="utf-8"))
    tpl = check_structure(data)
    if tpl:
        check_end_to_end(tpl)
    resolved = args.template.resolve()
    if resolved == gen.OUTPUT.resolve() or resolved == gen.OUTPUT_ACTIVE.resolve():
        cmd = [sys.executable, "-B", str(HERE / "generate_template.py"), "--check"]
        if resolved == gen.OUTPUT_ACTIVE.resolve():
            cmd.append("--active")
            if gen.OUTPUT.is_file():
                p_data = yaml.safe_load(gen.OUTPUT.read_text(encoding="utf-8"))["zabbix_export"]
                a_data = data["zabbix_export"]
                p_uuids = {n["uuid"] for _, n in walk({"templates": p_data["templates"], "graphs": p_data.get("graphs", [])}) if "uuid" in n}
                a_uuids = {n["uuid"] for _, n in walk({"templates": a_data["templates"], "graphs": a_data.get("graphs", [])}) if "uuid" in n}
                overlap = p_uuids & a_uuids
                if overlap:
                    err(f"active variant shares {len(overlap)} UUID(s) with passive variant: {sorted(overlap)[:3]}")
        r = subprocess.run(cmd, capture_output=True, text=True)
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
