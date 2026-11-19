#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_zabbix_server_pg_web_zabbix_agent.yaml.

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
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
LLD_MACRO_RE = re.compile(r"\{#([A-Z0-9_.]+)\}")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"raw", "health", "inventory", "performance", "database", "storage", "network"}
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
            yield t, False
    for t in zx.get("triggers", []):
        yield t, False
    for rule in tpl.get("discovery_rules", []):
        for p in rule.get("item_prototypes", []):
            for t in p.get("trigger_prototypes", []):
                yield t, True
        for t in rule.get("trigger_prototypes", []):
            yield t, True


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
    protos = {}
    for r in tpl.get("discovery_rules", []):
        if not r["key"].endswith(".discovery") or not r["name"].endswith("discovery"):
            err(f"LLD {r['name']}: name/key must end with discovery")
        for p in r.get("item_prototypes", []):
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
    for t, is_proto in all_triggers(zx, tpl):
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

    for t, _ in all_triggers(zx, tpl):
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"]) not in tr_map:
                err(f"trigger {t['name']}: missing dependency {d['name']}")

    # Overrides check (no unexpanded LLD macros in op.value)
    for r in tpl.get("discovery_rules", []):
        tnames = {t["name"] for t in r.get("trigger_prototypes", [])}
        for ov in r.get("overrides", []):
            for op in ov["operations"]:
                if LLD_MACRO_RE.search(op["value"]):
                    err(f"override {ov['name']}: unexpanded LLD macro in op.value {op['value']!r}")
                if op["operationobject"] == "TRIGGER_PROTOTYPE" and op.get("operator") == "REGEXP":
                    matched = [n for n in tnames if re.search(op["value"], LLD_MACRO_RE.sub("postgresql-17", n))]
                    if len(matched) != 1:
                        err(f"override {ov['name']}: regex {op['value']!r} matched {matched}")

    # Macros
    defined = {m["macro"][2:-1] for m in tpl.get("macros", [])}
    used = set()
    for s in strings({k: v for k, v in zx.items() if k != "templates"}):
        used |= set(USER_MACRO_RE.findall(s))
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
            err("dukpy or node required for JS tests")
            return
        engine = "node (dukpy not installed)"

    # Load exporter module and test parsers + /proc/net/tcp reader
    sys.dont_write_bytecode = True
    exp_path = gen.ROOT / "files" / "zabbix-server-extra-exporter"
    loader = importlib.machinery.SourceFileLoader("zbxpg_exporter", str(exp_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)

    if mod.parse_services("postgresql-17!, nginx!, grafana-server") != [
        ("postgresql-17", True), ("nginx", True), ("grafana-server", False)
    ]:
        err("parse_services mismatch")
    if mod.parse_tcp_ports("http:80+443,api:8443") != {"http": [80, 443], "api": [8443]}:
        err("parse_tcp_ports mismatch")

    with tempfile.NamedTemporaryFile("w", delete=False) as tf:
        tf.write("  sl local_address rem_address st\n")
        tf.write("   0: 00000000:0050 0100007F:C350 01 00\n")
        tf.write("   1: 00000000:01BB 0100007F:C351 01 00\n")
        tf.write("   2: 00000000:0050 00000000:0000 0A 00\n")
        tf.write("   3: 00000000:20FB 0100007F:C352 01 00\n")
        tcp_file = tf.name
    try:
        tcp = mod.read_tcp_established({"http": [80, 443], "api": [8443]}, (tcp_file,))
    finally:
        Path(tcp_file).unlink(missing_ok=True)
    if tcp["http"]["conns"] != 2 or tcp["api"]["conns"] != 1:
        err(f"read_tcp_established wrong: {tcp}")

    # Test template preprocessing on healthy JSON, PG-error JSON, and non-TimescaleDB JSON
    healthy = json.dumps({
        "schema": 1, "exporter_version": "1.0.0", "seq": 42, "ts": 1700000000, "db_name": "zabbix",
        "pg": {"ok": 1, "error": "", "response_time": 0.0015, "conns_total": 35, "conns_active": 3,
               "xact_commit": 1000, "xact_rollback": 2, "tup_inserted": 5000, "tup_fetched": 20000,
               "tup_updated": 100, "tup_deleted": 50, "blks_hit": 9800, "blks_read": 200, "deadlocks": 0},
        "pg_slow": {"ok": 1, "error": "", "ts": 1700000000, "db_size_b": 22000000000,
                    "tsdb_available": 1, "tsdb_chunks_total": 99, "tsdb_chunks_compressed": 70},
        "tcp": tcp,
        "services": {
            "postgresql-17": {"active": 1, "state": "active", "critical": 1},
            "grafana-server": {"active": 0, "state": "inactive", "critical": 0},
        },
    })
    degraded = json.dumps({
        "schema": 1, "exporter_version": "1.0.0", "seq": 43, "ts": 1700000001, "db_name": "zabbix",
        "pg": {"ok": 0, "error": "connection refused", "response_time": 0.0},
        "pg_slow": {"ok": 0, "error": "connection refused", "ts": 1700000001, "tsdb_available": 0},
        "tcp": tcp,
        "services": {"postgresql-17": {"active": 0, "state": "failed", "critical": 1}},
    })

    items = {i["key"]: i for i in tpl["items"]}
    rules = {r["key"]: r for r in tpl["discovery_rules"]}

    if apply_steps(items["zbxpg.pg.cache.hit_ratio"]["preprocessing"], healthy) != "98":
        err("cache hit ratio expected 98")
    if apply_steps(items["zbxpg.pg.conns.total"]["preprocessing"], healthy) != "35":
        err("pg.conns.total expected 35")
    if apply_steps(items["zbxpg.tsdb.chunks.compressed"]["preprocessing"], healthy) != "70":
        err("tsdb.chunks.compressed expected 70")
    # Degraded mode: pg.ok=0, error preserved, dependent counters discarded cleanly (None)
    if apply_steps(items["zbxpg.pg.ok"]["preprocessing"], degraded) != "0":
        err("degraded pg.ok should be 0")
    if apply_steps(items["zbxpg.pg.conns.total"]["preprocessing"], degraded) is not None:
        err("degraded pg.conns.total should discard cleanly")
    if apply_steps(items["zbxpg.pg.cache.hit_ratio"]["preprocessing"], degraded) is not None:
        err("degraded cache hit ratio should discard cleanly")
    if apply_steps(items["zbxpg.tsdb.chunks.total"]["preprocessing"], degraded) is not None:
        err("no-tsdb chunks.total should discard cleanly")

    svc_rows = json.loads(apply_steps(rules["zbxpg.service.discovery"]["preprocessing"], healthy))
    if len(svc_rows) != 2 or svc_rows[1]["{#ZBXPG.SVC}"] != "postgresql-17" or svc_rows[1]["{#ZBXPG.SVC.CRITICAL}"] != "1":
        err(f"service discovery rows wrong: {svc_rows}")
    tcp_rows = json.loads(apply_steps(rules["zbxpg.tcp.discovery"]["preprocessing"], healthy))
    if len(tcp_rows) != 2 or tcp_rows[1]["{#ZBXPG.TCP}"] != "http":
        err(f"tcp discovery rows wrong: {tcp_rows}")

    print(f"  end to end: exporter parsers + JSONPath/JS ({engine}) + degraded mode OK")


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
