#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_linux_pcp_pcp2zabbix.yaml.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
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
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
COMPONENTS = {"health", "inventory", "cpu", "memory", "network", "os", "storage", "temperature"}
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

    items = {i["key"]: i for i in tpl.get("items", [])}
    protos = {}
    for r in tpl.get("discovery_rules", []):
        for p in r.get("item_prototypes", []):
            if "triggers" in p:
                err(f"item_prototype {p['key']}: use trigger_prototypes")
            protos[p["key"]] = p
    all_keys = set(items) | set(protos)

    for it in list(items.values()) + list(protos.values()):
        if not it.get("description"):
            err(f"item {it['key']}: missing description")
        comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
        if not comps or any(c not in COMPONENTS for c in comps):
            err(f"item {it['key']}: invalid component {comps}")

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
                err(f"trigger {t['name']}: bad ref /{h}/{k}")
        tr_map[(t["name"], t["expression"])] = (t, is_proto)

    for t, _ in all_triggers(tpl):
        for d in t.get("dependencies", []):
            if (d["name"], d["expression"]) not in tr_map:
                err(f"trigger {t['name']}: missing dep {d['name']}")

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


def check_js(tpl: dict) -> None:
    if not shutil.which("node"):
        try:
            import dukpy  # noqa: F401
        except ImportError:
            err("dukpy or node required")
            return
    nv_rule = next(r for r in tpl["discovery_rules"] if r["key"] == "pcp.nvme.discovery")
    cw = next(p for p in nv_rule["item_prototypes"] if "critical_warning" in p["key"])
    js_code = cw["preprocessing"][0]["parameters"][0]
    for raw, expect in (("0x00", 0), ("0x04", 4), ("0x1f", 31), ("0", 0)):
        got = run_js(js_code, raw)
        if got != expect:
            err(f"hex JS {raw!r} -> {got!r}, expected {expect!r}")
    print("  end to end: NVMe critical_warning hex JS decoder OK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("template", nargs="?", type=Path, default=gen.OUTPUT)
    args = ap.parse_args()
    print(f"checking {args.template}")
    data = yaml.safe_load(args.template.read_text(encoding="utf-8"))
    tpl = check_structure(data)
    if tpl:
        check_js(tpl)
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
