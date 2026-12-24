"""Answers of files/nas-zpool-status.sh for a healthy pool and for each failure. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import copy
import json
from pathlib import Path

HEALTHY = json.loads((Path(__file__).resolve().parent / "samples" / "zpool-status-healthy.json").read_text(encoding="utf-8"))
SCRUB_START, SCRUB_END = 1797139441, 1797189988
TB = 10 ** 12


def answer(disks: dict | None = None, scan: dict | None = None, extra: dict | None = None, data_errors: int = 0,
           state: str = "ONLINE", used: float = 10 * TB, usable: float = 10 * TB) -> str:
    """``disks``: {name: changed fields}; ``scan``: changed scan fields ({} = never run); ``extra``: spares, logs, l2cache..."""
    status = copy.deepcopy(HEALTHY)
    pool = status["pools"]["tank"]
    pool["state"] = pool["vdevs"]["tank"]["state"] = state
    leaves = pool["vdevs"]["tank"]["vdevs"]["raidz1-0"]["vdevs"]
    for name, fields in (disks or {}).items():
        leaves[name] |= fields
    if scan == {}:
        del pool["scan_stats"]
    else:
        pool["scan_stats"] |= scan or {}
    pool |= extra or {}
    pool["error_count"] = data_errors
    return json.dumps({"space": {"used_b": int(used), "usable_b": int(usable)}, "status": status})


def scrub(state: str, start: int = SCRUB_START, end: int = SCRUB_END, function: str = "SCRUB", errors: int = 0, paused: int = 0) -> dict:
    return {"function": function, "state": state, "start_time": int(start), "end_time": int(end), "errors": errors, "scrub_pause": int(paused)}


MISSING_DISK = {"sdb": {"state": "UNAVAIL", "not_present": 1, "was": "/dev/sdb1"}}
FAULTED_DISK = {"sdc": {"state": "FAULTED", "read_errors": 3, "write_errors": 112, "checksum_errors": 0}}
SPARES = {"spares": {"sde": {"name": "sde", "vdev_type": "disk", "guid": 2000, "path": "/dev/sde1", "class": "spare", "state": "AVAIL"},
                     "sdf": {"name": "sdf", "vdev_type": "disk", "guid": 2001, "path": "/dev/sdf1", "class": "spare", "state": "INUSE"}}}
