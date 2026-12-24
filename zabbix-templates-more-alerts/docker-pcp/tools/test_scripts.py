#!/usr/bin/env python3
"""Run the added JavaScript steps with node on documents of the PCP plugin. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402
import live_scenarios as s  # noqa: E402

DOWN = '{"pmcd_ok":0,"metrics":{}}'
NONE = "no value"


def run(code: str, value: str, **macros: str) -> str:
    for step in g.extend.script(code)[:1]:
        code = step["parameters"][0]
    for name, text in {"EXPECTED": "", "NAME.NOT_MATCHES": "^$", **{k.replace("__", "."): v for k, v in macros.items()}}.items():
        code = code.replace("{$DOCKER." + name + "}", text)
    out = subprocess.run(["node", "-e", f"console.log(String((function(value){{{code}}})({json.dumps(value)})))"], capture_output=True, text=True, check=True).stdout.strip()
    return NONE if out.startswith(g.extend.DISCARD) else out


def main() -> int:
    if not shutil.which("node"):
        print("SKIPPED: node is not installed")
        return 0
    two, paused = s.fast(["web", "db"]), s.fast(["web", "db"], change={("db", "paused"): 2})
    build = s.fast(["web", "db", "eph1"])
    cases = [
        ("nothing expected", run(g.JS_MISSING, two), "none"),
        ("all run", run(g.JS_MISSING, two, EXPECTED="web, db"), "none"),
        ("absent", run(g.JS_MISSING, two, EXPECTED="db,cache,web,"), "cache"),
        ("paused", run(g.JS_MISSING, paused, EXPECTED="db"), "db"),
        ("stopped", run(g.JS_MISSING, s.fast(["db"], change={("db", "running"): 0}), EXPECTED="db"), "db"),
        ("no container left", run(g.JS_MISSING, s.fast([]), EXPECTED="db"), "db"),
        ("PMDA stopped", run(g.JS_MISSING, s.fast(["db"], status=1), EXPECTED="db"), NONE),
        ("pmcd stopped", run(g.JS_MISSING, DOWN, EXPECTED="db"), NONE),
        ("counters move", run(g.JS_FRESH, two), "1"),
        ("frozen", run(g.JS_FRESH, s.fast(["web"], frozen=True)), "0"),
        ("frozen, nothing runs", run(g.JS_FRESH, s.fast(["web"], frozen=True, change={("web", "running"): 0})), NONE),
        ("same list", run(g.JS_SET, two), run(g.JS_SET, paused)),
        ("ignored name", run(g.JS_SET, build, NAME__NOT_MATCHES="^eph"), run(g.JS_SET, two)),
        ("new container changes the list", str(run(g.JS_SET, build) != run(g.JS_SET, two)), "True"),
        ("empty filter ignores every name", run(g.JS_SET, build, NAME__NOT_MATCHES=""), "5381"),
    ]
    bad = [f"{name}: {got!r}, expected {want!r}" for name, got, want in cases if got != want]
    print("\n".join(bad) or f"OK: {len(cases)} script cases")
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
