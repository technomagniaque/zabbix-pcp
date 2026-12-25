#!/usr/bin/env python3
"""Compare each "extended alerts" template with the standard version it comes from.

For every ``<name>/template_*.yaml`` of ``zabbix-templates-more-alerts/`` the file with the same
name in ``zabbix-templates/<name>/`` is the reference. The check fails when:

* an item, key, discovery rule, prototype, macro, trigger, graph, dashboard or template field of
  the standard version is missing or different, unless ``<name>/differences.yaml`` gives a reason;
* an item, discovery rule or graph was added without a reason in ``differences.yaml``;
* a declared difference no longer exists (stale reason);
* an added trigger is not documented in ``<name>/COMPARISON.md`` with its severity, has no
  description, operational data or ``scope`` tag, or a documented trigger no longer exists;
* the two versions share a UUID;
* a preprocessing step has an ``error_handler`` that Zabbix ignores (JavaScript, trims, replace, throttling);
* the period of a trend function, with the default macros, uses a larger unit than its shift: Zabbix never evaluates it;
* an alert counts events over a long period and closes after a shorter quiet one that its problem expression does not ask for: Zabbix
  reads the recovery expression only once the problem expression is false, so the alert would stay open for the long period;
* an alert depends on another one, both read the same item, and all that it reads is stored only when it changes, with a heartbeat of more
  than 5 minutes: when one value closes both, Zabbix closes the dependent one at the next stored value only.

``differences.yaml`` maps an object id (as printed by this tool) to a reason::

    added:
      item:some.key: why the new alert needs it
    changed:
      "trigger:Some name": why it differs
    removed: {}

Usage: ``python3 -B compare_versions.py [NAME ...]`` (default: every folder). Exit code 1 on error.
Requires PyYAML. SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

MORE = Path(__file__).resolve().parent.parent
STANDARD = MORE.parent / "zabbix-templates"
# Expected to differ in every pair: identity, not content.
IDENTITY = {"uuid", "template", "name", "description", "vendor"}
NEEDS_REASON = ("item:", "discovery:", "prototype:", "graph:", "dashboard:", "valuemap:")
SEVERITIES = ("NOT_CLASSIFIED", "INFO", "WARNING", "AVERAGE", "HIGH", "DISASTER")


def _normalize(node, host: str):
    """Drop UUIDs and replace the template's own name, so only real differences remain."""
    if isinstance(node, dict):
        return {k: _normalize(v, host) for k, v in node.items() if k != "uuid"}
    if isinstance(node, list):
        return [_normalize(v, host) for v in node]
    if isinstance(node, str):
        return "<TEMPLATE>" if node == host else node.replace(f"/{host}/", "/<TEMPLATE>/")
    return node


def _without(node: dict, *names: str) -> dict:
    return {k: v for k, v in node.items() if k not in names}


def flatten(doc: dict) -> dict[str, dict]:
    """Return {object id: content} for every object of a one-template export."""
    export = doc["zabbix_export"]
    raw = export["templates"][0]
    host = raw["template"]
    tpl = _normalize(raw, host)
    out: dict[str, dict] = {}

    def add(oid: str, content: dict) -> None:
        if oid.startswith("trigger:") and "dependencies" in content:
            # The trigger a dependency points to is compared on its own.
            content = content | {"dependencies": [d["name"] for d in content["dependencies"]]}
        if oid in out:
            raise ValueError(f"duplicate object {oid}")
        out[oid] = content

    for item in tpl.get("items", []):
        add(f"item:{item['key']}", _without(item, "triggers"))
        for t in item.get("triggers", []):
            add(f"trigger:{t['name']}", t)
    for rule in tpl.get("discovery_rules", []):
        add(f"discovery:{rule['key']}", _without(rule, "item_prototypes", "trigger_prototypes", "graph_prototypes"))
        for proto in rule.get("item_prototypes", []):
            add(f"prototype:{proto['key']}", _without(proto, "trigger_prototypes"))
            for t in proto.get("trigger_prototypes", []):
                add(f"trigger:{t['name']}", t)
        for t in rule.get("trigger_prototypes", []):
            add(f"trigger:{t['name']}", t)
        for g in rule.get("graph_prototypes", []):
            add(f"graph:{g['name']}", g)
    for macro in tpl.get("macros", []):
        add(f"macro:{macro['macro']}", macro)
    for vm in tpl.get("valuemaps", []):
        add(f"valuemap:{vm['name']}", vm)
    for dash in tpl.get("dashboards", []):
        add(f"dashboard:{dash['name']}", dash)
    for t in _normalize(export.get("triggers", []), host):
        add(f"trigger:{t['name']}", t)
    for g in _normalize(export.get("graphs", []), host):
        add(f"graph:{g['name']}", g)
    add("template", _without(tpl, *IDENTITY, "items", "discovery_rules", "macros", "valuemaps", "dashboards"))
    add("export", {"version": export.get("version"), "groups": _normalize(export.get("template_groups", []), host)})
    return out


def _changed_fields(a: dict, b: dict) -> str:
    return ", ".join(k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k))


def compare(base: dict, extended: dict, declared: dict) -> list[str]:
    old, new = flatten(base), flatten(extended)
    found: dict[str, dict[str, str]] = {"added": {}, "removed": {}, "changed": {}}
    for oid in old:
        if oid not in new:
            found["removed"][oid] = f"{oid}: missing from the extended version"
        elif old[oid] != new[oid]:
            found["changed"][oid] = f"{oid}: differs ({_changed_fields(old[oid], new[oid])})"
    for oid in new:
        if oid not in old and oid.startswith(NEEDS_REASON):
            found["added"][oid] = f"{oid}: added"

    errors: list[str] = []
    for kind, objects in found.items():
        reasons = declared.get(kind) or {}
        for oid, message in objects.items():
            if not str(reasons.get(oid) or "").strip():
                errors.append(f"{message}, no reason in differences.yaml ({kind})")
        errors += [f"{oid}: declared as {kind} but it is not (stale reason)" for oid in reasons if oid not in objects]
    return errors


def documented_triggers(comparison_text: str) -> dict[str, str]:
    """Rows ``| trigger name | SEVERITY | ...`` of COMPARISON.md."""
    rows = {}
    for line in comparison_text.splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if line.lstrip().startswith("|") and len(cells) >= 2 and cells[1] in SEVERITIES:
            rows[cells[0]] = cells[1]
    return rows


def added_triggers(base: dict, extended: dict) -> dict[str, dict]:
    old = flatten(base)
    return {k.split(":", 1)[1]: v for k, v in flatten(extended).items()
            if k.startswith("trigger:") and k not in old}


def check_triggers(base: dict, extended: dict, comparison_text: str) -> list[str]:
    errors = []
    rows, added = documented_triggers(comparison_text), added_triggers(base, extended)
    for name, t in added.items():
        if name not in rows:
            errors.append(f"trigger:{name}: not documented in COMPARISON.md")
        elif rows[name] != t.get("priority"):
            errors.append(f"trigger:{name}: {t.get('priority')} but COMPARISON.md says {rows[name]}")
        for field in ("description", "opdata"):
            if not t.get(field):
                errors.append(f"trigger:{name}: no {field}")
        if not any(tag.get("tag") == "scope" for tag in t.get("tags", [])):
            errors.append(f"trigger:{name}: no scope tag")
    errors += [f"trigger:{n}: documented in COMPARISON.md but not in the template" for n in rows if n not in added]
    return errors


def _uuids(node, path: str = ""):
    if isinstance(node, dict):
        if "uuid" in node and "template_groups" not in path:
            yield node["uuid"]
        for k, v in node.items():
            yield from _uuids(v, f"{path}/{k}")
    elif isinstance(node, list):
        for v in node:
            yield from _uuids(v, path)


def check_uuids(base: dict, extended: dict) -> list[str]:
    return [f"UUID {u} is used by both versions" for u in sorted(set(_uuids(base)) & set(_uuids(extended)))]


# Step types with "custom on fail": PREPROC_TYPES_WITH_ERR_HANDLING of CItemGeneral.php, the same in Zabbix 7.0, 7.4 and 8.0.
# On any other type the import drops the setting without a word, and an error makes the item unsupported.
WITH_ERROR_HANDLER = set("""MULTIPLIER REGEX BOOL_TO_DECIMAL OCTAL_TO_DECIMAL HEX_TO_DECIMAL SIMPLE_CHANGE CHANGE_PER_SECOND XMLPATH
    JSONPATH IN_RANGE MATCHES_REGEX NOT_MATCHES_REGEX CHECK_JSON_ERROR CHECK_XML_ERROR CHECK_REGEX_ERROR PROMETHEUS_PATTERN
    PROMETHEUS_TO_JSON CSV_TO_JSON CHECK_NOT_SUPPORTED XML_TO_JSON SNMP_WALK_VALUE SNMP_WALK_TO_JSON SNMP_GET_VALUE""".split())


def check_error_handlers(doc: dict) -> list[str]:
    errors = []

    def walk(node, where: str) -> None:
        if isinstance(node, list):
            for v in node:
                walk(v, where)
        elif isinstance(node, dict):
            where = str(node.get("key", where))
            for n, s in enumerate(node.get("preprocessing") or [], 1):
                if s["type"] not in WITH_ERROR_HANDLER and {"error_handler", "error_handler_params"} & set(s):
                    errors.append(f"{where}: step {n}: Zabbix ignores error_handler on {s['type']}, use extend.script()")
            for v in node.values():
                walk(v, where)

    walk(doc, "")
    return errors


# Zabbix imports trendmin(/host/key,7d:now/h) but never evaluates it ("time units in time shift must be greater or equal to period
# time unit"): the trigger stays in the unknown state, and a test that shortens the macro does not see it.
TREND_UNITS = "hdwMy"
_MACRO = r'\{\$(?:"[^"]*"|[^}"])*\}'
_TREND = re.compile(r'\btrend[a-z]+\(/[^/]+/[^\[,()]+(?:\[(?:"(?:\\.|[^"\\])*"|[^\]"])*\])?,((?:' + _MACRO + r'|[^,)])+)')
_WINDOW = re.compile(rf"\d+([{TREND_UNITS}]):now/([{TREND_UNITS}])(?:[+-].*)?")


def check_trend_windows(doc: dict) -> list[str]:
    """The period of a trend function, with the default value of its macros, must not use a larger unit than its shift."""
    errors = []
    defaults = {m["macro"]: str(m.get("value", "")) for m in doc["zabbix_export"]["templates"][0].get("macros", [])}

    def default(macro: re.Match) -> str:
        text = macro.group()
        return defaults.get(text, defaults.get(re.sub(r":.*", "}", text, flags=re.S), text))

    def walk(node, where: str) -> None:
        if isinstance(node, list):
            for v in node:
                walk(v, where)
        elif isinstance(node, dict):
            where = str(node.get("name", where))
            for v in node.values():
                walk(v, where)
        elif isinstance(node, str) and re.search(r"\btrend[a-z]+\(/", node):
            windows = _TREND.findall(node)
            if len(windows) != len(re.findall(r"\btrend[a-z]+\(/", node)):
                errors.append(f"{where}: cannot read a trend function")
            for window in windows:
                value = re.sub(_MACRO, default, window)
                found = _WINDOW.fullmatch(value.strip())
                if not found:
                    errors.append(f"{where}: cannot read the trend window {window} ({value})")
                elif TREND_UNITS.index(found[1]) > TREND_UNITS.index(found[2]):
                    errors.append(f"{where}: {window} ({value}) is never evaluated by Zabbix, write the period in {found[2]}")

    walk(doc, "")
    return errors


# A number of events over a period: changecount(), sum(), count() with a condition, and the growth of a counter, last()-min()
_EVENTS = re.compile(r'(\bchangecount\(|\bsum\(|\bcount\(|-min\()/[^/]+/([^\[,()]+(?:\[(?:"(?:\\.|[^"\\])*"|[^\]"])*\])?),(\d+)([smhdw]?)(,)?(?=[,)"])')
_SECONDS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def _event_windows(expression: str) -> dict[str, set[int]]:
    found: dict[str, set[int]] = {}
    for function, key, number, unit, condition in _EVENTS.findall(expression):
        if function != "count(" or condition:
            found.setdefault(key, set()).add(int(number) * _SECONDS[unit])
    return found


def check_quiet_periods(doc: dict) -> list[str]:
    """The quiet period of a recovery expression must also be in the problem expression, or the alert closes later than it says."""
    errors = []

    def walk(node) -> None:
        if isinstance(node, dict):
            if "recovery_expression" in node and "priority" in node:
                problem, recovery = _event_windows(node["expression"]), _event_windows(node["recovery_expression"])
                for key, windows in recovery.items():
                    for w in sorted(windows - problem.get(key, set())):
                        if problem.get(key) and w < max(problem[key]):
                            errors.append(f"trigger {node['name']}: closes after {w}s without events of {key}, which its problem expression does not ask for")
            node = list(node.values())
        if isinstance(node, list):
            for v in node:
                walk(v)

    walk(doc)
    return errors


# When one value closes an alert and the one that depends on it, Zabbix evaluates the second while the first still counts as open, and
# forgets its end until the next stored value (measured: 1000 times out of 1000).
_KEY = re.compile(r'\(/[^/]+/([^\[,()]+(?:\[(?:"(?:\\.|[^"\\])*"|[^\]"])*\])?)')
_CLOCK = re.compile(r"\b(?:nodata|now|time|date|dayofmonth|dayofweek)\(")  # evaluated by the server every 30 seconds
LATE_CLOSING_MAX = 300


def check_late_closing(doc: dict) -> list[str]:
    """A dependent alert must not wait for more than 5 minutes for the value that closes it."""
    objects = flatten(doc)
    macros = {k.removeprefix("macro:"): str(v.get("value", "")) for k, v in objects.items() if k.startswith("macro:")}
    stored: dict[str, float] = {}  # {key: longest time between two stored values, in seconds}
    for oid, item in objects.items():
        for step in item.get("preprocessing") or [] if oid.startswith(("item:", "prototype:")) else []:
            if step["type"].startswith("DISCARD_UNCHANGED"):
                text = str(step["parameters"][0]) if step["type"].endswith("HEARTBEAT") else ""
                found = re.fullmatch(r"(\d+)([smhdw]?)", macros.get(text, text))
                stored[oid.split(":", 1)[1]] = int(found[1]) * _SECONDS[found[2]] if found else float("inf")

    def text_of(t: dict) -> str:
        return f"{t['expression']} {t.get('recovery_expression') or ''}"

    errors = []
    for oid, t in objects.items():
        if not oid.startswith("trigger:") or _CLOCK.search(text_of(t)):
            continue
        keys = set(_KEY.findall(text_of(t)))
        if not keys or not keys <= set(stored) or min(stored[k] for k in keys) <= LATE_CLOSING_MAX:
            continue
        for name in t.get("dependencies", []):
            other = objects.get(f"trigger:{name}")
            common = sorted(keys & set(_KEY.findall(text_of(other)))) if other else []
            if common:
                errors.append(f"{oid}: may stay open long after \"{name}\", which one value of {common[0]} closes too: store each reading, or separate the two expressions")
    return errors


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def check_folder(folder: Path, standard: Path = STANDARD) -> tuple[list[str], int]:
    errors: list[str] = []
    ours = {p.name: p for p in folder.glob("template_*.yaml")}
    theirs = {p.name: p for p in (standard / folder.name).glob("template_*.yaml")}
    if not theirs:
        return [f"no standard version in {standard.name}/{folder.name}"], 0
    errors += [f"{n}: no such file in the extended version" for n in sorted(set(theirs) - set(ours))]
    errors += [f"{n}: no such file in the standard version" for n in sorted(set(ours) - set(theirs))]
    for name in ("COMPARISON.md", "differences.yaml"):
        if not (folder / name).is_file():
            errors.append(f"missing file {name}")
    if errors:
        return errors, 0
    declared = _load(folder / "differences.yaml") or {}
    text = (folder / "COMPARISON.md").read_text(encoding="utf-8")
    count = 0
    for name in sorted(ours):
        base, extended = _load(theirs[name]), _load(ours[name])
        found = compare(base, extended, declared) + check_triggers(base, extended, text) + check_uuids(base, extended)
        found += check_error_handlers(extended) + check_trend_windows(extended) + check_quiet_periods(extended) + check_late_closing(extended)
        errors += [f"{name}: {e}" for e in found]
        count += len(added_triggers(base, extended))
    return errors, count


def main(argv: list[str]) -> int:
    names = argv[1:] or sorted(p.name for p in MORE.iterdir() if p.is_dir() and p.name != "tools")
    failed = 0
    for name in names:
        folder = MORE / name
        if not folder.is_dir():
            print(f"FAIL {name}: no such folder", file=sys.stderr)
            return 2
        errors, count = check_folder(folder)
        for e in errors:
            print(f"  - {e}")
        print(f"{'FAIL' if errors else 'OK'} {name}: {len(errors)} error(s), {count} added trigger(s) in all files")
        failed += bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
