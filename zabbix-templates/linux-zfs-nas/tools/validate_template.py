#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_linux_zfs_nas_zabbix_agent.yaml.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"raw", "health", "inventory", "memory", "network", "performance", "storage"}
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
    if not tpl["name"].endswith("by Zabbix agent"):
        err("template name must end with 'by Zabbix agent'")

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
    vmaps = {v["name"] for v in tpl.get("valuemaps", [])}

    for path, node in walk(zx):
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in items:
            err(f"{path}: missing master_item {mi.get('key')}")
        it = node.get("item")
        if isinstance(it, dict) and "key" in it and it["key"] not in items:
            err(f"{path}: missing graph item {it['key']}")
        vm = node.get("valuemap")
        if isinstance(vm, dict) and vm.get("name") not in vmaps:
            err(f"{path}: missing valuemap {vm.get('name')}")

    dep_count = 0
    for it in items.values():
        if not it.get("description"):
            err(f"item {it['key']}: missing description")
        comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
        if not comps or any(c not in COMPONENTS for c in comps):
            err(f"item {it['key']}: invalid component tag {comps}")
        if it.get("type") == "DEPENDENT":
            dep_count += 1
            if it.get("master_item", {}).get("key") == gen.MASTER_SLOW:
                step_types = [s["type"] for s in it.get("preprocessing", [])]
                if "DISCARD_UNCHANGED_HEARTBEAT" not in step_types:
                    err(f"slow item {it['key']}: missing DISCARD_UNCHANGED_HEARTBEAT")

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
            if h != tpl["template"] or k not in items:
                err(f"trigger {t['name']}: bad reference /{h}/{k}")
        tr_map[(t["name"], t["expression"])] = t

    for t in all_triggers(zx, tpl):
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"]) not in tr_map:
                err(f"trigger {t['name']}: missing dependency {d['name']}")

    # Graph / dashboard references
    graph_names = {g["name"] for g in zx.get("graphs", [])}
    for db in tpl.get("dashboards", []):
        for page in db.get("pages", []):
            for w in page.get("widgets", []):
                for f in w.get("fields", []):
                    if f.get("type") == "GRAPH":
                        gname = f.get("value", {}).get("name")
                        if gname not in graph_names:
                            err(f"dashboard {db['name']}: missing graph {gname!r}")

    # Macros
    defined = {m["macro"][2:-1] for m in tpl.get("macros", [])}
    for m in defined:
        if not m.startswith("LZFS."):
            err(f"macro {{${m}}} does not use {{$LZFS.*}} prefix")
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
        f"  items: {len(items)} ({dep_count} dependent), triggers: {len(tr_map)}, "
        f"graphs: {len(graph_names)}, valuemaps: {len(vmaps)}, macros: {len(used)}/{len(defined)}"
    )
    return tpl


def _write_exec(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def check_end_to_end(tpl: dict) -> None:
    # Verify optional JS engine availability if any JS steps are ever added
    has_js = any(
        s["type"] == "JAVASCRIPT"
        for i in tpl.get("items", [])
        for s in i.get("preprocessing", [])
    )
    engine = "JSONPath"
    if has_js:
        try:
            import dukpy  # noqa: F401
            engine = "JSONPath + Duktape"
        except ImportError:
            if not shutil.which("node"):
                err("dukpy or node required for JS preprocessing tests")
                return
            engine = "JSONPath + node"

    script = gen.ROOT / "files" / "nas-telemetry.sh"
    items = {i["key"]: i for i in tpl["items"]}

    # 0. Verify real Go plugin zabbix-agent2-plugin-linux-telemetry (nas.fast + nas.slow) if available
    plugin_candidates = [
        os.environ.get("ZBX_LINUX_TELEMETRY_PLUGIN", ""),
        str(gen.ROOT.parent.parent / "zabbix-agent2-plugins" / "bin" / "zabbix-agent2-plugin-linux-telemetry"),
        shutil.which("zabbix-agent2-plugin-linux-telemetry") or "",
    ]
    plugin_bin = next((Path(p) for p in plugin_candidates if p and Path(p).is_file()), None)
    plugin_src_dir = gen.ROOT.parent.parent / "zabbix-agent2-plugins" / "linux-telemetry"
    go_bin = shutil.which("go")
    go_tested = False
    if plugin_bin is not None or (plugin_src_dir.is_dir() and go_bin):
        with tempfile.TemporaryDirectory() as gtmp:
            gcfg = Path(gtmp) / "zabbix-telemetry"
            gcfg.write_text(
                'POOL="tank"\nRDMA_DEV="rdma0"\nSMB_PORT="445"\nAPP_PORT="8080"\n'
                'NFS_RDMA_PORT="20049"\nSMB_UNIT="smbd"\nNFS_UNIT="nfs-server"\nAPP_UNIT="nas-webui"\n',
                encoding="utf-8",
            )
            for mode, mkey in (("nas.fast", gen.MASTER_FAST), ("nas.slow", gen.MASTER_SLOW)):
                cmd = (
                    [str(plugin_bin), "--test", mode, "--config", str(gcfg)]
                    if plugin_bin is not None
                    else [go_bin, "-C", str(plugin_src_dir), "run", ".", "--test", mode, "--config", str(gcfg)]
                )
                rg = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                if rg.returncode != 0:
                    err(f"Go plugin --test {mode} failed (rc={rg.returncode}): {rg.stderr.strip()}")
                    return
                raw = rg.stdout.strip()
                try:
                    parsed = json.loads(raw)
                except json.JSONDecodeError as exc:
                    err(f"Go plugin --test {mode} invalid JSON: {exc}: {raw!r}")
                    return
                if not isinstance(parsed, dict):
                    err(f"Go plugin --test {mode} expected JSON object")
                    return
                for it in items.values():
                    if it.get("master_item", {}).get("key") != mkey:
                        continue
                    got = apply_steps(it["preprocessing"], raw)
                    if got is None:
                        err(f"Go plugin {mode} output discarded unexpectedly for {it['key']}")
                        continue
                    try:
                        float(got)
                    except ValueError:
                        err(f"Go plugin {mode} non-numeric value {got!r} for {it['key']}")
        go_tested = True

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        bin_dir = tmp / "bin"
        kstat_dir = tmp / "kstat"
        pool_dir = kstat_dir / "tank"
        ib_dir = tmp / "ib" / "rdma0" / "ports" / "1"
        bin_dir.mkdir()
        pool_dir.mkdir(parents=True)
        ib_dir.mkdir(parents=True)

        cfg = tmp / "zabbix-telemetry"
        cfg.write_text(
            'POOL="tank"\nRDMA_DEV="rdma0"\nRDMA_PORT="1"\n'
            'SMB_PORT="445"\nAPP_WEBUI_PORT="8080"\nNFS_RDMA_PORT="20049"\n'
            'SMB_UNIT="smbd"\nNFS_UNIT="nfs-server"\nAPP_UNIT="nas-webui"\n',
            encoding="utf-8",
        )

        (kstat_dir / "arcstats").write_text(
            "name                            type data\n"
            "hits                            4    9500\n"
            "misses                          4    500\n"
            "l2_hits                         4    120\n"
            "l2_misses                       4    30\n"
            "size                            4    8589934592\n"
            "c_max                           4    17179869184\n",
            encoding="utf-8",
        )
        (pool_dir / "iostats").write_text(
            "name                            type data\n"
            "arc_read_count                  4    4000\n"
            "arc_read_bytes                  4    104857600\n"
            "arc_write_count                 4    2000\n"
            "arc_write_bytes                 4    52428800\n"
            "direct_read_bytes               4    1048576\n"
            "direct_write_bytes              4    2097152\n",
            encoding="utf-8",
        )
        (ib_dir / "state").write_text("4: ACTIVE\n", encoding="utf-8")

        _write_exec(
            bin_dir / "ss",
            "#!/bin/sh\n"
            "printf '0 0 10.0.0.10:445 10.0.0.20:51000\\n'\n"
            "printf '0 0 10.0.0.10:445 10.0.0.21:51001\\n'\n"
            "printf '0 0 10.0.0.10:8080 10.0.0.22:52000\\n'\n",
        )
        _write_exec(
            bin_dir / "rdma",
            "#!/bin/sh\n"
            "printf 'link rdma0/1 lqpn 10 state CONNECT src-addr 10.0.0.10:20049 dst-addr 10.0.0.30:800 [rpcrdma]\\n'\n"
            "printf 'link rdma0/1 lqpn 11 state LISTEN src-addr 0.0.0.0:20049 [rpcrdma]\\n'\n",
        )
        _write_exec(
            bin_dir / "zpool",
            "#!/bin/sh\n"
            "if [ \"${MOCK_DEGRADED:-0}\" = \"1\" ]; then\n"
            "  printf '1000000000000\\t920000000000\\t80000000000\\t45\\t92\\tDEGRADED\\n'\n"
            "else\n"
            "  printf '1000000000000\\t350000000000\\t650000000000\\t12\\t35\\tONLINE\\n'\n"
            "fi\n",
        )
        _write_exec(
            bin_dir / "systemctl",
            "#!/bin/sh\n"
            "if [ \"${MOCK_DEGRADED:-0}\" = \"1\" ]; then\n"
            "  exit 3\n"
            "fi\n"
            "exit 0\n",
        )

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '/usr/bin:/bin')}"
        env["CONFIG_FILE"] = str(cfg)
        env["ZFS_KSTAT_DIR"] = str(kstat_dir)
        env["IB_SYSFS_DIR"] = str(tmp / "ib")

        r_fast = subprocess.run(["sh", str(script), "fast"], capture_output=True, text=True, env=env)
        if r_fast.returncode != 0:
            err(f"nas-telemetry.sh fast failed: {r_fast.stderr.strip()}")
            return
        r_slow = subprocess.run(["sh", str(script), "slow"], capture_output=True, text=True, env=env)
        if r_slow.returncode != 0:
            err(f"nas-telemetry.sh slow failed: {r_slow.stderr.strip()}")
            return

        fast_json = r_fast.stdout.strip()
        slow_json = r_slow.stdout.strip()
        json.loads(fast_json)
        json.loads(slow_json)

        expected_fast = {
            "zfs.arc.size": "8589934592",
            "zfs.arc.c_max": "17179869184",
            "zfs.arc.hits.rate": "9500",
            "zfs.arc.misses.rate": "500",
            "zfs.arc.hit_pct": "95.0",
            "zfs.l2arc.hits.rate": "120",
            "zfs.l2arc.misses.rate": "30",
            "zfs.pool.arc_read_ops.rate": "4000",
            "zfs.pool.arc_read_bps": "104857600",
            "zfs.pool.arc_write_ops.rate": "2000",
            "zfs.pool.arc_write_bps": "52428800",
            "zfs.pool.direct_read_bps": "1048576",
            "zfs.pool.direct_write_bps": "2097152",
            "nas.smb.conns": "2",
            "nas.app.webui.conns": "1",
            "nas.nfs.rdma.conns": "1",
        }
        expected_slow = {
            "zfs.pool.size": "1000000000000",
            "zfs.pool.alloc": "350000000000",
            "zfs.pool.free": "650000000000",
            "zfs.pool.frag_pct": "12",
            "zfs.pool.cap_pct": "35",
            "zfs.pool.healthy": "1",
            "nas.rdma.up": "1",
            "nas.svc.smb": "1",
            "nas.svc.nfs": "1",
            "nas.svc.app": "1",
        }

        for k, exp in expected_fast.items():
            got = apply_steps(items[k]["preprocessing"], fast_json)
            if str(got) != exp:
                err(f"fast item {k}: expected {exp!r}, got {got!r}")
        for k, exp in expected_slow.items():
            got = apply_steps(items[k]["preprocessing"], slow_json)
            if str(got) != exp:
                err(f"slow item {k}: expected {exp!r}, got {got!r}")

        # Verify every dependent item was exercised
        tested_keys = set(expected_fast) | set(expected_slow)
        dep_keys = {k for k, v in items.items() if v.get("type") == "DEPENDENT"}
        if tested_keys != dep_keys:
            err(f"untested dependent items: {sorted(dep_keys - tested_keys)}")

        # Degraded scenario (pool DEGRADED at 92%, RDMA DOWN, services stopped)
        (ib_dir / "state").write_text("1: DOWN\n", encoding="utf-8")
        env["MOCK_DEGRADED"] = "1"
        r_deg = subprocess.run(["sh", str(script), "slow"], capture_output=True, text=True, env=env)
        if r_deg.returncode != 0:
            err(f"nas-telemetry.sh slow (degraded) failed: {r_deg.stderr.strip()}")
            return
        deg_json = r_deg.stdout.strip()
        for k, exp in {
            "zfs.pool.cap_pct": "92",
            "zfs.pool.healthy": "0",
            "nas.rdma.up": "0",
            "nas.svc.smb": "0",
            "nas.svc.nfs": "0",
            "nas.svc.app": "0",
        }.items():
            got = apply_steps(items[k]["preprocessing"], deg_json)
            if str(got) != exp:
                err(f"degraded item {k}: expected {exp!r}, got {got!r}")

    print(f"  end to end: nas-telemetry.sh (fast + slow + degraded) + {len(tested_keys)} items ({engine}) OK")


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
        r = subprocess.run(
            [sys.executable, "-B", str(HERE / "generate_template.py"), "--check"],
            capture_output=True,
            text=True,
        )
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
