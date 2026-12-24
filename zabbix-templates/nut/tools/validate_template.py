#!/usr/bin/env python3
"""Static checks and end-to-end tests for template_nut_ups_zabbix_agent.yaml.

    python3 tools/validate_template.py [template.yaml]

Checks:
  1. YAML syntax, zabbix_export.version, one template.
  2. Every uuid is a 32-hex-digit UUIDv4 and unique in the file.
  3. Item keys unique; master items, graph items, trigger functions, dependencies and
     override operations resolve; every trigger has a scope tag, every item a component tag,
     every item/trigger/macro/LLD rule a description (Zabbix template guidelines).
  4. Every user macro used is defined by the template; every LLD macro used by a prototype
     is produced by the discovery JavaScript.
  5. End to end: a fake upsd (NUT network protocol) serves an UPS, two power supply units and
     a stale device; files/zabbix-nut-exporter polls it; every JSONPath and JavaScript step of
     the template (JavaScript in Duktape through 'dukpy', the engine embedded in Zabbix) runs on
     the exporter document and the results are compared with the expected values. The ups.status
     regular expressions of the triggers are checked against real status strings.
  6. The YAML file is identical to what tools/generate_template.py produces.

Exit status 0 when every check passes.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import re
import socket
import subprocess
import sys
import threading
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")
LLD_MACRO_RE = re.compile(r"\{#([A-Z0-9_.]+)\}")
FUNC_REF_RE = re.compile(r"\(/([^/]+)/((?:[^,()\[\]]|\[[^\]]*\])+)")
GUIDELINE_COMPONENTS = {"cpu", "device", "memory", "network", "storage", "power", "environment", "os", "system",
                        "application", "raw", "business", "kpi", "sensor",
                        # values used by the official Zabbix UPS templates
                        "inventory", "health", "temperature", "humidity"}
GUIDELINE_SCOPES = {"performance", "availability", "capacity", "notice", "security"}

errors: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def walk(node, path=""):
    if isinstance(node, dict):
        for k_, v in node.items():
            yield from walk(v, f"{path}/{k_}")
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
    for rule in tpl.get("discovery_rules", []):
        for p in rule.get("item_prototypes", []):
            for t in p.get("trigger_prototypes", []):
                yield t, True
        for t in rule.get("trigger_prototypes", []):
            yield t, True


def check_structure(data: dict) -> dict:
    zx = data.get("zabbix_export", {})
    if zx.get("version") != gen.EXPORT_VERSION:
        err(f"zabbix_export.version is {zx.get('version')!r}")
    tpls = zx.get("templates", [])
    if len(tpls) != 1:
        err(f"expected one template, found {len(tpls)}")
        return {}
    tpl = tpls[0]
    if not tpl["name"].endswith("by Zabbix agent"):
        err("template name must end with the collection method")
    if not all(g["name"].startswith("Templates/") for g in tpl["groups"]):
        err("template group must start with Templates/")
    ttags = {(t["tag"], t["value"]) for t in tpl.get("tags", [])}
    if not any(k == "class" for k, _ in ttags) or not any(k == "target" for k, _ in ttags):
        err("template needs class and target tags")

    seen: dict[str, str] = {}
    for path, node in walk(zx):
        if "uuid" in node:
            u = str(node["uuid"])
            if not UUID_RE.match(u):
                err(f"{path}: invalid UUIDv4 {u!r}")
            if u in seen:
                err(f"{path}: duplicate uuid {u}")
            seen[u] = path
    print(f"  uuids: {len(seen)} unique UUIDv4")

    name = tpl["template"]
    items = {i["key"]: i for i in tpl.get("items", [])}
    protos: dict[str, tuple[dict, dict]] = {}
    for rule in tpl.get("discovery_rules", []):
        if not rule["key"].endswith(".discovery") or not rule["name"].endswith("discovery"):
            err(f"LLD rule {rule['name']}: name/key must end with discovery")
        if not rule.get("description"):
            err(f"LLD rule {rule['name']}: no description")
        for p in rule.get("item_prototypes", []):
            if p["key"] in protos or p["key"] in items:
                err(f"duplicate item key {p['key']}")
            protos[p["key"]] = (p, rule)
    all_keys = set(items) | set(protos)
    for path, node in walk(zx):
        mi = node.get("master_item")
        if isinstance(mi, dict) and mi.get("key") not in all_keys:
            err(f"{path}: master item {mi.get('key')} does not exist")
        it = node.get("item")
        if isinstance(it, dict) and "key" in it and it["key"] not in all_keys:
            err(f"{path}: graph item {it['key']} does not exist")
    for it in list(items.values()) + [p for p, _ in protos.values()]:
        if not it.get("description"):
            err(f"item {it['key']}: no description")
        comps = [t["value"] for t in it.get("tags", []) if t["tag"] == "component"]
        if not comps or any(c not in GUIDELINE_COMPONENTS for c in comps):
            err(f"item {it['key']}: component tag missing or unknown {comps}")
        if it.get("history") == "0" and any(True for t, _ in all_triggers(tpl)
                                            if it["key"] in t["expression"]):
            err(f"item {it['key']}: history 0 but used by a trigger")
    names = {}
    for t, is_proto in all_triggers(tpl):
        if not t.get("description"):
            err(f"trigger {t['name']}: no description")
        scopes = [x["value"] for x in t.get("tags", []) if x["tag"] == "scope"]
        if len(scopes) != 1 or scopes[0] not in GUIDELINE_SCOPES:
            err(f"trigger {t['name']}: scope tag {scopes}")
        if "{ITEM.LASTVALUE" in t["name"]:
            err(f"trigger {t['name']}: ITEM.LASTVALUE in the name")
        if t["priority"] in ("NOT_CLASSIFIED", "DISASTER"):
            err(f"trigger {t['name']}: priority {t['priority']} not allowed by the guidelines")
        for field in ("expression", "recovery_expression"):
            for host, key in FUNC_REF_RE.findall(t.get(field, "")):
                if host != name:
                    err(f"trigger {t['name']!r}: host {host!r}")
                if key not in all_keys:
                    err(f"trigger {t['name']!r}: item {key} does not exist")
                if key in protos and not is_proto:
                    err(f"trigger {t['name']!r} uses prototype {key}")
        names[(t["name"], t["expression"], t.get("recovery_expression", ""))] = (t, is_proto)
    for t, is_proto in all_triggers(tpl):
        for d in t.get("dependencies", []):
            k_ = (d["name"], d["expression"], d.get("recovery_expression", ""))
            if k_ not in names:
                err(f"trigger {t['name']!r}: dependency {d['name']!r} not found")
            elif names[k_][1] and not is_proto:
                err(f"trigger {t['name']!r} depends on a prototype")
    # dependency cycles
    graph = {(t["name"], t["expression"]): [(d["name"], d["expression"]) for d in t.get("dependencies", [])]
             for t, _ in all_triggers(tpl)}

    def cyclic(node, stack):
        if node in stack:
            return True
        return any(cyclic(n, stack | {node}) for n in graph.get(node, []))
    for n_ in graph:
        if cyclic(n_, set()):
            err(f"dependency cycle through {n_[0]}")
    # overrides (Zabbix matches op.value against resolved names without expanding LLD macros in op.value)
    def _resolve_sample(proto_name: str) -> str:
        return LLD_MACRO_RE.sub("sample_1", proto_name)

    def _op_matches(op: dict, resolved_name: str) -> bool:
        oper = op.get("operator", "EQUAL")
        val = op["value"]
        if oper == "EQUAL":
            return resolved_name == val
        if oper == "NOT_EQUAL":
            return resolved_name != val
        if oper == "LIKE":
            return val in resolved_name
        if oper == "NOT_LIKE":
            return val not in resolved_name
        if oper == "REGEXP":
            return re.search(val, resolved_name) is not None
        if oper == "NOT_REGEXP":
            return re.search(val, resolved_name) is None
        err(f"override operation: unknown operator {oper!r}")
        return False

    for rule in tpl.get("discovery_rules", []):
        pnames = {p["name"] for p in rule.get("item_prototypes", [])}
        tnames = {t["name"] for p in rule.get("item_prototypes", []) for t in p.get("trigger_prototypes", [])}
        tnames |= {t["name"] for t in rule.get("trigger_prototypes", [])}
        gnames = {g["name"] for g in rule.get("graph_prototypes", [])}
        for ov in rule.get("overrides", []):
            for op in ov["operations"]:
                if LLD_MACRO_RE.search(op["value"]):
                    err(f"override {ov['name']!r}: operation value {op['value']!r} contains unexpanded LLD macro")
                pool = {"ITEM_PROTOTYPE": pnames, "TRIGGER_PROTOTYPE": tnames,
                        "GRAPH_PROTOTYPE": gnames}[op["operationobject"]]
                matched = [nm for nm in pool if _op_matches(op, _resolve_sample(nm))]
                if len(matched) != 1:
                    err(f"override {ov['name']!r}: {op['operationobject']} {op['value']!r} matched {len(matched)} prototypes ({matched})")
    for m in tpl.get("macros", []):
        if not m.get("description"):
            err(f"macro {m['macro']}: no description")
        if not re.match(r"^\{\$NUT\.[A-Z0-9_.]+\}$", m["macro"]):
            err(f"macro {m['macro']}: not in the {{$NUT.*}} namespace")
    print(f"  items: {len(items)}, item prototypes: {len(protos)}, triggers: {len(names)}, references resolved")
    return tpl


def check_macros(tpl: dict) -> None:
    defined = {m["macro"][2:-1] for m in tpl.get("macros", [])}
    used = set()
    for s_ in strings({k_: v for k_, v in tpl.items() if k_ != "macros"}):
        used |= set(USER_MACRO_RE.findall(s_))
    for m in sorted(used - defined):
        err(f"macro {{${m}}} is used but not defined")
    for m in sorted(defined - used):
        err(f"macro {{${m}}} is defined but never used")
    produced = {
        "nut.device.discovery": set(LLD_MACRO_RE.findall(gen.JS_DEVICE_DISCOVERY)),
        "nut.server.discovery": set(LLD_MACRO_RE.findall(gen.JS_SERVER_DISCOVERY)),
        "nut.exp.psu.discovery": set(LLD_MACRO_RE.findall(gen.JS_EXP_PSU_DISCOVERY)),
        "nut.exp.fan.discovery": set(LLD_MACRO_RE.findall(gen.JS_EXP_FAN_DISCOVERY)),
        "nut.ipmi.sensor.discovery": set(LLD_MACRO_RE.findall(gen.JS_IPMI_SENSOR_DISCOVERY)),
    }
    for rule in tpl.get("discovery_rules", []):
        prod = produced[rule["key"]]
        for sect in ("item_prototypes", "trigger_prototypes", "graph_prototypes", "overrides"):
            for s_ in strings(rule.get(sect, [])):
                for m in LLD_MACRO_RE.findall(s_):
                    if m not in prod:
                        err(f"{rule['key']}: LLD macro {{#{m}}} used in {sect} is not produced")
        for c in rule.get("filter", {}).get("conditions", []):
            if LLD_MACRO_RE.findall(c["macro"])[0] not in prod:
                err(f"{rule['key']}: filter macro {c['macro']} is not produced")
    print(f"  user macros: {len(used)} used / {len(defined)} defined; LLD macros checked")


# --------------------------------------------------------------------------
# End-to-end: fake upsd -> exporter -> template preprocessing
# --------------------------------------------------------------------------
FAKE_DEVICES = {
    "ups1": ("Test UPS", {
        "device.mfr": "ACME", "device.model": "Line 900", "device.serial": "SN0001", "device.type": "ups",
        "driver.name": "usbhid-ups", "ups.status": "OB DISCHRG", "battery.charge": "87",
        "battery.runtime": "1450", "input.voltage": "0.0", "input.voltage.nominal": "120",
        "ups.load": "25", "ups.realpower.nominal": "540", "ups.test.result": "Done and warning",
        "ups.alarm": "Battery \"weak\"",
    }),
    "psu1": ("Server PSU 1", {
        "device.type": "psu", "device.serial": "PSU-A", "ups.status": "OL", "input.voltage": "121",
        "input.current": "0.9", "ups.realpower.nominal": "870", "driver.name": "nut-ipmipsu",
    }),
    "psu2": ("Server PSU 2", {
        "device.type": "psu", "ups.status": "OFF", "input.voltage": "0", "driver.name": "nut-ipmipsu",
    }),
    "pdu1": ("Server IPMI PDU", {
        "device.type": "pdu", "ups.status": "OL", "ups.realpower": "231", "input.voltage": "120",
        "input.current": "2", "driver.name": "nut-ipmi-pdu",
        "experimental.redundancy.psu": "Fully Redundant", "experimental.redundancy.fan": "Fully Redundant",
        "experimental.dell.energy.cumulative": "123.4", "experimental.dell.power.warning": "600",
        "experimental.dell.power.failure": "750", "experimental.chassis.power": "on",
        "experimental.chassis.power_overload": "false", "experimental.sel.entries": "14",
        "experimental.sel.percent_used": "12%", "experimental.sel.overflow": "false",
        "experimental.psu.1.voltage": "120", "experimental.psu.1.current": "1",
        "experimental.psu.1.power": "120", "experimental.psu.1.present": "yes",
        "experimental.psu.1.status": "Presence detected", "experimental.psu.1.state": "ok",
        "experimental.fan.1.speed": "2520", "experimental.fan.1.speed.low.critical": "600",
        "experimental.fan.1.state": "ok",
        "experimental.ipmi.sensor.ambient_temp_0e.value": "23",
        "experimental.ipmi.sensor.ambient_temp_0e.unit": "degrees C",
        "experimental.ipmi.sensor.ambient_temp_0e.entity": "7.1",
        "experimental.ipmi.sensor.ambient_temp_0e.state": "ok",
    }),
    "stale": ("Lost UPS", None),
}


def nut_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


class FakeUpsd(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        self.connections = 0

    def run(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        f = c.makefile("rwb")
        for raw in f:
            line = raw.decode().strip()
            out = []
            if line == "VER":
                out = ["Network UPS Tools upsd 2.8.1 - https://www.networkupstools.org/"]
            elif line == "NETVER":
                out = ["1.3"]
            elif line.startswith(("USERNAME", "PASSWORD")):
                out = ["OK"]
            elif line == "LIST UPS":
                out = ["BEGIN LIST UPS"] + [f"UPS {n} {nut_quote(d)}" for n, (d, _) in FAKE_DEVICES.items()]
                out.append("END LIST UPS")
            elif line.startswith("LIST VAR "):
                n = line.split()[2]
                if n not in FAKE_DEVICES:
                    out = ["ERR UNKNOWN-UPS"]
                elif FAKE_DEVICES[n][1] is None:
                    out = ["ERR DATA-STALE"]
                else:
                    out = [f"BEGIN LIST VAR {n}"]
                    out += [f"VAR {n} {k} {nut_quote(v)}" for k, v in FAKE_DEVICES[n][1].items()]
                    out.append(f"END LIST VAR {n}")
            elif line == "LOGOUT":
                f.write(b"OK Goodbye\n")
                f.flush()
                break
            else:
                out = ["ERR UNKNOWN-COMMAND"]
            f.write(("\n".join(out) + "\n").encode())
            f.flush()
        c.close()


def load_exporter():
    sys.dont_write_bytecode = True
    path = gen.ROOT / "files" / "zabbix-nut-exporter"
    loader = importlib.machinery.SourceFileLoader("zabbix_nut_exporter", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def exporter_document() -> dict:
    ex = load_exporter()
    fake = FakeUpsd()
    fake.start()
    cfg = dict(ex.DEFAULTS, timeout="2", retries="1")
    opts = dict(cfg, username="zbx_monitor", password="123456")
    p = ex.Poller("127.0.0.1", fake.port, opts, threading.Event())
    p.poll_once()
    p.poll_once()                      # second poll reuses the persistent connection
    if fake.connections != 1:
        err(f"exporter opened {fake.connections} connections for 2 polls (expected 1, persistent)")
    doc = ex.document([p], 7, cfg)
    p.conn.close()
    # unreachable server
    q = ex.Poller("127.0.0.1", 1, dict(cfg, retries="1"), threading.Event())
    q.poll_once()
    st, _ = q.snapshot()
    if st["connected"] != 0 or not st["error"]:
        err(f"unreachable server not reported: {st}")
    # helpers
    if ex.split_words('VAR ups1 ups.alarm "a \\"b\\" \\\\c"') != ["VAR", "ups1", "ups.alarm", 'a "b" \\c']:
        err("split_words does not decode NUT escapes")
    if ex.parse_servers("a, b:3494 [::1]:3495 fe80::1") != [("a", 3493), ("b", 3494), ("::1", 3495), ("fe80::1", 3493)]:
        err(f"parse_servers: {ex.parse_servers('a, b:3494 [::1]:3495 fe80::1')}")
    return doc


def jsonpath_eval(path: str, value: str):
    """Subset used by the template: $.a.b and $.a['x.y'] / $['x'] (bracket notation with quotes)."""
    data = json.loads(value)
    tokens = re.findall(r"\.([A-Za-z_][\w]*)|\['([^']*)'\]", path[1:])
    for a, b in tokens:
        k_ = a or b
        if not isinstance(data, dict) or k_ not in data:
            raise KeyError(path)
        data = data[k_]
    return data if isinstance(data, str) else json.dumps(data)


def run_js(script: str, value: str):
    try:
        import dukpy
        wrapper = "var f = function (value) {\n" + script + "\n}; f(dukpy.value);"
        return dukpy.evaljs(wrapper, value=value)
    except ImportError:
        wrapper = (
            "const value = JSON.parse(process.argv[1]);\n"
            "var f = function (value) {\n" + script + "\n};\n"
            "const res = f(value);\n"
            "process.stdout.write(JSON.stringify(res));\n"
        )
        r = subprocess.run(["node", "-e", wrapper, json.dumps(value)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())
        return json.loads(r.stdout)


def apply_steps(steps: list[dict], value: str, lld: dict | None = None):
    for s in steps:
        p = [x if lld is None else re.sub(r"\{#[A-Z0-9_.]+\}", lambda m: lld[m.group(0)], x)
             for x in s.get("parameters", [])]
        if s["type"] == "JSONPATH":
            value = jsonpath_eval(p[0], value)
        elif s["type"] == "JAVASCRIPT":
            value = run_js(p[0], value)
            value = value if isinstance(value, str) else json.dumps(value)
        elif s["type"] == "NOT_MATCHES_REGEX":
            if re.search(p[0], value):
                return None  # DISCARD_VALUE
        elif s["type"] == "DISCARD_UNCHANGED_HEARTBEAT":
            pass
        else:
            raise ValueError(s["type"])
    return value


def check_end_to_end(tpl: dict) -> None:
    js_engine = "Duktape"
    try:
        import dukpy  # noqa: F401
    except ImportError:
        import shutil
        if not shutil.which("node"):
            err("dukpy (or node) is required for the JavaScript tests")
            return
        js_engine = "node (dukpy not installed)"
    doc = exporter_document()
    text = json.dumps(doc)
    sid = f"127.0.0.1:{doc['servers'] and next(iter(doc['servers'].values()))['port']}"
    items = {i["key"]: i for i in tpl["items"]}
    rules = {r["key"]: r for r in tpl["discovery_rules"]}
    master_val = text

    def tmpl_item(key):
        it = items[key]
        return apply_steps(it.get("preprocessing", []), master_val)

    if tmpl_item("nut.exporter.seq") != "7":
        err("nut.exporter.seq")
    if tmpl_item("nut.exporter.devices") != "5" or tmpl_item("nut.exporter.servers") != "1":
        err("device/server counts")
    # server discovery
    srv_rows = json.loads(apply_steps(rules["nut.server.discovery"]["preprocessing"], master_val))
    if [r["{#NUT.SERVER}"] for r in srv_rows] != [sid]:
        err(f"server discovery {srv_rows}")
    sp = {p["key"].split("[")[0]: p for p in rules["nut.server.discovery"]["item_prototypes"]}
    s_get = apply_steps(sp["nut.server.get"]["preprocessing"], master_val, srv_rows[0])
    if apply_steps(sp["nut.server.connected"]["preprocessing"], s_get) != "1":
        err("server connected")
    if "upsd 2.8.1" not in apply_steps(sp["nut.server.version"]["preprocessing"], s_get):
        err("server version")
    float(apply_steps(sp["nut.server.response_time"]["preprocessing"], s_get))
    # device discovery
    drule = rules["nut.device.discovery"]
    rows = {r["{#NUT.NAME}"]: r for r in json.loads(apply_steps(drule["preprocessing"], master_val))}
    if sorted(rows) != ["pdu1", "psu1", "psu2", "stale", "ups1"]:
        err(f"device discovery {sorted(rows)}")
        return
    if rows["pdu1"]["{#NUT.TYPE}"] != "pdu":
        err("pdu1 type")
    if rows["psu1"]["{#NUT.TYPE}"] != "psu" or rows["ups1"]["{#NUT.TYPE}"] != "ups":
        err("device types")
    if "|ups.realpower|" not in rows["ups1"]["{#NUT.VARS}"]:
        err("ups1 should get an estimated real power")
    if "|ups.realpower|" in rows["psu1"]["{#NUT.VARS}"]:
        err("psu1 has no load: no real power")
    if rows["stale"]["{#NUT.VARS}"] != "||":
        err(f"stale VARS {rows['stale']['{#NUT.VARS}']}")
    # overrides: which items are created for each row (evaluate against resolved names like Zabbix server)
    def _eval_op(op: dict, resolved: str) -> bool:
        oper = op.get("operator", "EQUAL")
        val = op["value"]
        if oper == "EQUAL":
            return resolved == val
        if oper == "REGEXP":
            return re.search(val, resolved) is not None
        if oper == "LIKE":
            return val in resolved
        return False

    for nm, row in rows.items():
        created = set()
        for p in drule["item_prototypes"]:
            resolved_name = re.sub(r"\{#[A-Z0-9_.]+\}", lambda m: row[m.group(0)], p["name"])
            keep = True
            for ov in drule["overrides"]:
                c = ov["filter"]["conditions"][0]
                match = re.search(c["value"], row[c["macro"]]) is not None
                if c.get("operator") == "NOT_MATCHES_REGEX":
                    match = not match
                if match and any(op["operationobject"] == "ITEM_PROTOTYPE" and _eval_op(op, resolved_name)
                                 for op in ov["operations"]):
                    keep = False
            if keep:
                created.add(p["key"].split("[")[0])
        if nm == "ups1" and not {"nut.battery.charge", "nut.ups.realpower", "nut.input.voltage.nominal"} <= created:
            err(f"ups1 items missing: {created}")
        if nm == "psu1" and ({"nut.battery.charge", "nut.ups.load"} & created or "nut.input.current" not in created):
            err(f"psu1 items wrong: {sorted(created)}")
        if nm == "pdu1" and (any(k.startswith("nut.battery.") for k in created)
                             or not {"nut.ups.realpower", "nut.experimental.redundancy.psu",
                                     "nut.experimental.dell.energy.cumulative"} <= created):
            err(f"pdu1 items wrong: {sorted(created)}")
    pp = {p["key"].split("[")[0]: p for p in drule["item_prototypes"]}

    def dev(name, key):
        g = apply_steps(pp["nut.device.get"]["preprocessing"], master_val, rows[name])
        return apply_steps(pp[key]["preprocessing"], g, rows[name])

    expect = [
        ("ups1", "nut.ups.status", "OB DISCHRG"), ("ups1", "nut.ups.power_source", "2"),
        ("ups1", "nut.battery.charge", "87"), ("ups1", "nut.ups.realpower", "135.0"),
        ("ups1", "nut.ups.alarm", 'Battery "weak"'), ("ups1", "nut.device.available", "1"),
        ("ups1", "nut.device.server_connected", "1"), ("psu1", "nut.ups.power_source", "1"),
        ("psu2", "nut.ups.power_source", "4"), ("psu1", "nut.input.current", "0.9"),
        ("stale", "nut.device.available", "0"), ("stale", "nut.device.error", "DATA-STALE"),
        ("psu1", "nut.ups.alarm", ""),
        ("pdu1", "nut.ups.realpower", "231"), ("pdu1", "nut.experimental.sel.percent_used", "12"),
        ("pdu1", "nut.experimental.redundancy.psu", "Fully Redundant"),
    ]
    for nm, key, want in expect:
        try:
            got = dev(nm, key)
        except Exception as e:  # noqa: BLE001
            got = f"<error {e}>"
        if got != want:
            err(f"{nm} {key} = {got!r}, expected {want!r}")
    for nm, key in (("stale", "nut.ups.status"), ("stale", "nut.ups.power_source"), ("psu1", "nut.battery.charge")):
        try:
            if dev(nm, key) is not None:
                err(f"{nm} {key} should be discarded")
        except Exception:  # noqa: BLE001  (missing JSONPath, discarded too)
            pass
    # status flags used by the triggers
    flag = lambda f, s: re.search(f"(^| ){f}( |$)", s) is not None  # noqa: E731
    cases = [("OB", "OB DISCHRG", True), ("OB", "OL", False), ("OB", "OBX", False), ("LB", "OB LB", True),
             ("OL", "OL CHRG", True), ("OFF", "OFF", True), ("OB", "OL BOOST OB", True)]
    for f, s, want in cases:
        if flag(f, s) != want:
            err(f"flag {f} in {s!r}")
    if not re.search(f"(?i){gen.MACROS[[m[0] for m in gen.MACROS].index('{$NUT.SELFTEST.FAIL.MATCHES}')][1]}",
                     "Done and warning"):
        err("self-test regex")
    # Extended IPMI/PDU discovery rules
    psu_rows = json.loads(apply_steps(rules["nut.exp.psu.discovery"]["preprocessing"], master_val))
    if len(psu_rows) != 1 or psu_rows[0]["{#NUT.PSU}"] != "1":
        err(f"exp.psu discovery: {psu_rows}")
    fan_rows = json.loads(apply_steps(rules["nut.exp.fan.discovery"]["preprocessing"], master_val))
    if len(fan_rows) != 1 or fan_rows[0]["{#NUT.FAN}"] != "1" or fan_rows[0]["{#NUT.FAN.HAS_LC}"] != "1":
        err(f"exp.fan discovery: {fan_rows}")
    sen_rows = json.loads(apply_steps(rules["nut.ipmi.sensor.discovery"]["preprocessing"], master_val))
    if len(sen_rows) != 1 or sen_rows[0]["{#NUT.SENSOR}"] != "ambient_temp_0e" or sen_rows[0]["{#NUT.SENSOR.UNIT}"] != "°C":
        err(f"ipmi.sensor discovery: {sen_rows}")
    print(f"  end to end: fake upsd -> exporter (persistent connection) -> JSONPath/JavaScript ({js_engine}) OK")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template", nargs="?", type=Path, default=gen.OUTPUT)
    a = ap.parse_args()
    print(f"checking {a.template}")
    data = yaml.safe_load(a.template.read_text(encoding="utf-8"))
    tpl = check_structure(data)
    if tpl:
        check_macros(tpl)
        check_end_to_end(tpl)
    if a.template.resolve() == gen.OUTPUT.resolve():
        r = subprocess.run([sys.executable, str(HERE / "generate_template.py"), "--check"],
                           capture_output=True, text=True)
        if r.returncode:
            err(r.stderr.strip())
        else:
            print("  generator: file up to date")
    if errors:
        print("FAIL")
        for e in errors:
            print("  - " + e)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
