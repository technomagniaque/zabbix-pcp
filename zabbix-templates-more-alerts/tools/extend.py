#!/usr/bin/env python3
"""Helpers shared by the generators of the "extended alerts" templates.

An extended template is never written from scratch: ``derive()`` loads the standard YAML, renames
it and gives every object a new deterministic UUID. A fix made in the standard version therefore
reaches the extended one at the next generation.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import argparse
import copy
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import yaml

MORE = Path(__file__).resolve().parent.parent
STANDARD = MORE.parent / "zabbix-templates"
SUFFIX = "extended alerts"
NS = uuid.UUID("6f0c2b0e-5a44-4d0b-9d3c-2f7e1b8a9c55")


def uid(seed: str) -> str:
    """Deterministic UUID with the version 4 / RFC 4122 bits required by Zabbix."""
    b = bytearray(uuid.uuid5(NS, seed).bytes)
    b[6] = (b[6] & 0x0F) | 0x40
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b)).hex


def _rename(node, old: str, new: str, in_groups: bool = False):
    if isinstance(node, dict):
        return {k: uid(f"copy/{v}") if k == "uuid" and not in_groups
                else _rename(v, old, new, in_groups or k == "template_groups") for k, v in node.items()}
    if isinstance(node, list):
        return [_rename(v, old, new, in_groups) for v in node]
    if isinstance(node, str):
        return new if node == old else node.replace(f"/{old}/", f"/{new}/")
    return node


DISCARD = "no value: "


def script(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return '{DISCARD}' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": [f"^{DISCARD}"], "error_handler": "DISCARD_VALUE"}]


def _fix_scripts(node) -> None:
    """Give the JavaScript steps of the standard version the error handling they ask for."""
    for v in node.values() if isinstance(node, dict) else node:
        if isinstance(v, (dict, list)):
            _fix_scripts(v)
    if not isinstance(node, dict) or "preprocessing" not in node:
        return
    steps = []
    for s in node["preprocessing"]:
        if s["type"] != "JAVASCRIPT" or "error_handler" not in s:
            steps.append(s)
        elif s["error_handler"] == "DISCARD_VALUE":
            steps += script(s["parameters"][0])
        else:
            raise ValueError(f"{node.get('key')}: {s['error_handler']} on a JavaScript step is not handled here")
    node["preprocessing"] = steps


class Extended:
    """A standard export copied under a new name, plus helpers to add objects to it."""

    def __init__(self, name: str, filename: str) -> None:
        self.base = yaml.safe_load((STANDARD / name / filename).read_text(encoding="utf-8"))
        old = self.base["zabbix_export"]["templates"][0]["template"]
        visible = self.base["zabbix_export"]["templates"][0]["name"]
        self.host = f"{old} {SUFFIX}"
        self.doc = copy.deepcopy(_rename(self.base, old, self.host))
        _fix_scripts(self.doc)
        self.export = self.doc["zabbix_export"]
        self.tpl = self.export["templates"][0]
        self.tpl["name"] = f"{visible} {SUFFIX}"
        self.active = any(i.get("type") == "ZABBIX_ACTIVE" for i in self.tpl["items"])

    def uid(self, seed: str) -> str:
        return uid(f"{self.host}/{seed}")

    def ref(self, key: str) -> str:
        return f"/{self.host}/{key}"

    def agent_type(self) -> dict:
        """Type of an agent item in this variant (passive is the default and is not exported)."""
        return {"type": "ZABBIX_ACTIVE"} if self.active else {}

    def item(self, key: str) -> dict:
        return next(i for i in self.tpl["items"] if i["key"] == key)

    def triggers(self):
        for i in self.tpl["items"]:
            yield from i.get("triggers", [])
        yield from self.export.get("triggers", [])

    def trigger_named(self, name: str) -> dict:
        return next(t for t in self.triggers() if t["name"] == name)

    def trigger(self, name: str, expression: str, priority: str, description: str, *, opdata: str,
                scope: str = "availability", recovery: str | None = None, manual_close: bool = False,
                depends: tuple[dict, ...] = ()) -> dict:
        t: dict = {"uuid": self.uid(f"trigger/{name}"), "expression": expression}
        if recovery:
            t |= {"recovery_mode": "RECOVERY_EXPRESSION", "recovery_expression": recovery}
        t |= {"name": name, "opdata": opdata, "priority": priority, "description": description}
        if manual_close:
            t["manual_close"] = "YES"
        if depends:
            t["dependencies"] = [dependency(d) for d in depends]
        t["tags"] = [{"tag": "scope", "value": scope}]
        return t


def dependency(t: dict) -> dict:
    keep = ("name", "expression", "recovery_expression")
    return {k: t[k] for k in keep if k in t}


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data) -> bool:
        return True


def _str(dumper: yaml.SafeDumper, data: str):
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|" if "\n" in data else None)


_Dumper.add_representer(str, _str)


def render(doc: dict) -> str:
    return yaml.dump(doc, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096, default_flow_style=False)


def main(folder: Path, files: list[str], build: Callable[[str], dict]) -> int:
    """Command line of a generator: write the files, or ``--check`` that they are up to date."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all", action="store_true", help="kept for symmetry with the standard generators")
    args = ap.parse_args()
    stale = 0
    for name in files:
        text, path = render(build(name)), folder / name
        if not args.check:
            path.write_text(text, encoding="utf-8")
            print(f"written {path.name}")
        elif not path.is_file() or path.read_text(encoding="utf-8") != text:
            print(f"{path} is stale: run tools/generate_template.py", file=sys.stderr)
            stale = 1
        else:
            print(f"{path.name} is up to date")
    return stale
