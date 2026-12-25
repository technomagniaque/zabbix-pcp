#!/usr/bin/env python3
"""Static and contract validation for template_nut_energy_zabbix_agent.yaml.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_template as gen  # noqa: E402

# Fields that the producer sets to null when the value is not available (see CONTRAT.md).
NULLABLE = {"$.serveur_w", "$.autres_w", "$.compteurs.puissance_moyenne_jour_w"}
UUID_RE = re.compile(r"^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$")
USER_MACRO_RE = re.compile(r"\{\$([A-Z0-9_.]+)(?::[^}]*)?\}")

SAMPLE_CONTRACT = {
    "ok": True,
    "onduleur_brute_w": 240.8,
    "sortie_w": 232.5,
    "total_w": 232.5,
    "total_u95_w": 34.2,
    "serveur_w": 231.0,
    "autres_w": 1.5,
    "calibration": {"calibre": False, "points": 153, "facteur_echelle": 1.0},
    "compteurs": {
        "trous_s": 0,
        "kwh": {
            "total_jour": 0.6104, "total_mois": 0.6104, "total_cumul": 0.6104,
            "serveur_jour": 0.5926, "autres_jour": 0.0178,
        },
        "puissance_moyenne_jour_w": 237.9,
        "puissance_moyenne_mois_w": 237.9,
        "projection_mois_kwh": 171.32,
    },
    "cout": {
        "jour_tranche1": 0.05, "jour_tranche2": 0.078,
        "mois_tranche1": 0.05, "mois_tranche2": 0.078,
        "projection_mois_tranche1": 13.916, "projection_mois_tranche2": 21.947,
    },
}


def jp_get(doc: dict, path: str):
    cur = doc
    for part in path[2:].split("."):
        cur = cur[part]
    return cur


def main() -> int:
    data = yaml.safe_load(gen.OUTPUT.read_text(encoding="utf-8"))
    zx = data["zabbix_export"]
    assert zx["version"] == "7.0"
    tpl = zx["templates"][0]
    uuids = set()

    def scan(n):
        if isinstance(n, dict):
            if "uuid" in n:
                u = n["uuid"]
                assert UUID_RE.match(u), f"bad uuid {u}"
                assert u not in uuids, f"dup uuid {u}"
                uuids.add(u)
            for v in n.values():
                scan(v)
        elif isinstance(n, list):
            for v in n:
                scan(v)

    scan(zx)
    defined = {m["macro"][2:-1] for m in tpl["macros"]}
    used = set(USER_MACRO_RE.findall(json.dumps({k: v for k, v in tpl.items() if k != "macros"})))
    assert used == defined, f"macro mismatch used={used - defined} unused={defined - used}"

    keys = {i["key"] for i in tpl["items"]}
    for g in zx.get("graphs", []):
        for gi in g["graph_items"]:
            assert gi["item"]["key"] in keys, f"missing graph item {gi['item']['key']}"

    protected = set()
    for it in tpl["items"]:
        steps = it.get("preprocessing", [])
        for step, after in zip(steps, steps[1:]):
            if step["type"] == "JSONPATH" and after == gen.not_null():
                protected.add(step["parameters"][0])
    assert protected == NULLABLE, f"null must be discarded for exactly {NULLABLE}, found {protected}"

    tested = 0
    for it in tpl["items"]:
        for step in it.get("preprocessing", []):
            if step["type"] == "JSONPATH":
                val = jp_get(SAMPLE_CONTRACT, step["parameters"][0])
                assert val is not None
                tested += 1

    r = subprocess.run([sys.executable, str(HERE / "generate_template.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    print(f"checking {gen.OUTPUT}")
    print(f"  uuids: {len(uuids)} unique UUIDv4")
    print(f"  items: {len(tpl['items'])}, graphs: {len(zx.get('graphs', []))}, jsonpath tested: {tested}")
    print(f"  user macros: {len(used)} used / {len(defined)} defined")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
