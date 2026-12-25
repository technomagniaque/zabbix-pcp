"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT

The windows are the real ones: last month and 8 days are simulated with a few values, then 62 hours in detail.
One alert compares two months and waits for the 4th: this test cannot pass before the 7th of a month.
"""
from __future__ import annotations

import json
import random
import time
from datetime import datetime, timezone

MASTER = 'vfs.file.contents["{$NUT.ENERGY.FILE}"]'
MTIME = 'vfs.file.time["{$NUT.ENERGY.FILE}",modify]'
# The timeline is in the past: windows without data are only tested in the live phase.
MACROS = {"{$NUT.ENERGY.NODATA.TIME}": "60d", "{$NUT.ENERGY.MISSING.TIME}": "60d", "{$NUT.ENERGY.COST.PROJECTED.MAX}": "60"}
LIVE_MACROS = {"{$NUT.ENERGY.NODATA.TIME}": "1m", "{$NUT.ENERGY.MISSING.TIME}": "100s"}
LIVE_SECONDS = 560
DISCOVERY: dict = {}
HOUR, DAY, HOURS = 3600, 86400, 62


def document(server=200.0, others=50.0, doubt=10.0, calibrated=True, points=5000, gaps=60, energy=500.0, month=250.0, projected=20.0, without=()) -> str:
    server = None if server is None else server + random.choice((-0.2, 0, 0.2))  # a repeated value would be discarded
    total = round((200.0 if server is None else server) + (others or 0), 1)
    d = {"ok": True, "total_w": total, "sortie_w": total, "serveur_w": server, "autres_w": None if server is None else others, "total_u95_w": doubt,
         "onduleur_brute_w": total, "calibration": {"calibre": calibrated, "points": points, "facteur_echelle": 1.1},
         "compteurs": {"trous_s": gaps, "puissance_moyenne_jour_w": 250.0, "puissance_moyenne_mois_w": month, "projection_mois_kwh": 186.0,
                       "kwh": {"total_jour": 3.0, "total_mois": 90.0, "total_cumul": round(energy, 4), "serveur_jour": 2.4, "autres_jour": 0.6}},
         "cout": {"jour_tranche1": 0.2, "jour_tranche2": 0.4, "mois_tranche1": 7.0, "mois_tranche2": 11.0,
                  "projection_mois_tranche1": 15.0, "projection_mois_tranche2": projected}}
    return json.dumps({k: v for k, v in d.items() if k not in without})


def timeline(now: int) -> list[tuple]:
    start = now // HOUR * HOUR - HOURS * HOUR
    first = int(datetime.fromtimestamp(now, timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp())
    quiet = [*range(first - 12 * DAY, first, 3 * HOUR), *range(start - 8 * DAY, start, HOUR)]
    out = [(c + 1, MASTER, document(energy=400)) for c in sorted(set(quiet))]
    minutes = [*range(0, 34 * 60, 5), *range(34 * 60, HOURS * 60, 60)]
    for t in minutes:
        h, v = t / 60, {}
        if 2 <= h < 6:
            v["server"] = 400.0
        if 9 <= h < 12:
            v["others"] = 10.0
        if 15 <= h < 18:
            v["others"] = -40.0
        if 20 <= h < 23:
            v["others"] = 170.0
        if 25 <= h < 28:
            v["doubt"] = 80.0
        if 29 <= h < 31:
            v["calibrated"] = False
        v["gaps"] = 60 if h < 32 else 1400
        v["energy"] = 500 + h * 0.25 if h < 33 else (h - 33) * 0.25
        if 36 <= h < 40:
            v["month"] = 400.0
        if 42 <= h < 52:
            v["projected"] = 80.0
        out.append((start + t * 60 + 1, MASTER, document(**v)))
    return out


def live(second: int) -> list[tuple]:
    """The costs leave the file, then the reference server cannot be read."""
    v = {"gaps": 1400, "energy": 8 + second / 1000}
    if 60 <= second < 240:
        v["without"] = ("cout",)
    if 300 <= second < 480:
        v["server"] = None
    return [(MASTER, document(**v)), (MTIME, int(time.time()))]


UNREADABLE = [(MASTER, document()), (MASTER, document(server=None).replace('"puissance_moyenne_jour_w": 250.0', '"puissance_moyenne_jour_w": null')),
              (MASTER, json.dumps({"ok": False, "erreur": "ups"}))]
