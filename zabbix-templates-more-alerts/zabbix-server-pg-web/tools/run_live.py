#!/usr/bin/env python3
"""../../tools/live_test.py with the internal items of Zabbix also turned into trappers in the test copy.

    ../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py . [--only fire|switch]

SPDX-License-Identifier: MIT
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import live_test  # noqa: E402

live_test.COLLECTED = (*live_test.COLLECTED, "INTERNAL")
raise SystemExit(live_test.main())
