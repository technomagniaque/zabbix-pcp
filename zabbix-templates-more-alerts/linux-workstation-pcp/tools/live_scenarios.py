"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

FAST, SLOW = "pcp.fetch[workstation-fast]", "pcp.fetch[workstation-slow]"
# One value a minute stands for both collectors, then one every 5 seconds during the live phase.
MACROS = {"{$PCPWS.FAST.INTERVAL}": "60s", "{$PCPWS.SLOW.INTERVAL}": "60s", "{$PCPWS.NODATA.KERNEL}": "40m", "{$PCPWS.NODATA.SLOW}": "40m", "{$PCPWS.SMART.NODATA}": "40m"}
LIVE_MACROS = {"{$PCPWS.FAST.INTERVAL}": "5s", "{$PCPWS.SLOW.INTERVAL}": "5s", "{$PCPWS.NODATA.KERNEL}": "1m", "{$PCPWS.NODATA.SLOW}": "90s", "{$PCPWS.SMART.NODATA}": "1m"}
LIVE_SECONDS, MINUTES = 780, 350
MOUNTS, DISKS, MODULES = ["/mnt/share", "/mnt/other"], ["sda", "sdb"], ["linux", "pmcd", "smart", "cifs", "docker"]


def instances(macro: str, names: list[str]) -> str:
    return json.dumps([{macro: n} for n in names])


DISCOVERY = {"pcp.discovery[kernel.pernode.cpu.user]": instances("{#PCP.INST}", ["node0"]), g.NFS_RULE: instances("{#PCP.INST}", MOUNTS),
             g.SMART_RULE: instances("{#PCP.INST}", DISKS), g.PMDA_RULE: instances("{#PMDA.NAME}", MODULES)}


def metrics(profile: str) -> dict:
    lines = (g.ROOT / "files" / f"{profile}.metrics").read_text(encoding="utf-8").splitlines()
    return {n: 0 for line in lines if (n := line.split("#")[0].strip().split(":")[0])}


def answer(values: dict, ms: float = 5.0, ok: int = 1) -> str:
    return json.dumps({"pmcd_ok": ok, "pmcd_error": "" if ok else "Connection refused", "fetch_ms": ms, "timestamp": 1, "metrics": values if ok else {}})


def fast(nfs: dict | None = None, ms: float = 5.0, ok: int = 1, switches: float | None = 4000.5) -> str:
    """``nfs``: values of the first share that differ from the usual ones."""
    d = metrics("workstation-fast") | {"kernel.pernode.cpu.user": {"node0": 100}, "kernel.pernode.cpu.sys": {"node0": 50}, "kernel.all.pswitch": switches}
    if switches is None:
        del d["kernel.all.pswitch"]
    usual = {"bytes.read.server": 1e6, "bytes.write.server": 1e6, "ops.read.ops": 2, "ops.read.rtt": 10, "ops.read.errors": 0, "ops.write.ops": 2,
             "ops.write.rtt": 60, "ops.write.errors": 0, "ops.getattr.ops": 5, "ops.commit.ops": 0.1}
    for k, v in usual.items():
        d[f"nfsclient.{k}"] = {MOUNTS[0]: (nfs or {}).get(k, v), MOUNTS[1]: 0}
    return answer(d, ms, ok)


def slow(temp: dict | None = None, pending: dict | None = None, replaced: dict | None = None, modules: dict | None = None, ok: int = 1, kernel: bool = True,
         lost: str = "") -> str:
    d = metrics("workstation-slow") | {"vfs.inodes.count": 1e5, "vfs.dentry.count": 1e5, "pmcd.agent.status": dict.fromkeys(MODULES, 0) | (modules or {})}
    if not kernel:
        d = {k: v for k, v in d.items() if not k.startswith(("mem.", "vfs."))}
    for name, usual, values in (("temperature_celsius", 35, temp), ("reallocated_sector_count", 0, replaced), ("current_pending_sector", 0, pending),
                                ("offline_uncorrectable", 0, None), ("power_on_hours", 1000, None), ("power_cycle_count", 100, None)):
        d[f"smart.attributes.{name}.raw"] = {k: v for k, v in (dict.fromkeys(DISKS, usual) | (values or {})).items() if k != lost}
    return answer(d, ok=ok)


def timeline(now: int) -> list[tuple]:
    start, out = now - MINUTES * 60, []
    for t in range(MINUTES):
        def during(a: int, b: int, value: dict) -> dict:
            return value if a <= t < b else {}

        # one value of five is lost, blocked readings, frozen counters, five short losses of pmcd, then a long one
        nfs = (during(40, 46, {"ops.read.errors": 1}) | during(70, 76, {"ops.write.errors": 1}) | during(80, 100, {"ops.read.rtt": 2 * 800})
               | during(100, 120, {"ops.write.rtt": 2 * 5000}))
        if not (5 <= t < 28 and t % 5 == 0):
            out.append((start + t * 60, FAST, fast(nfs, ms=1500 if 30 <= t < 37 else 5, switches=0 if 50 <= t < 58 else 4000.5,
                                                   ok=0 if t in (124, 126, 128, 130, 132) or 200 <= t < 208 else 1)))
        out.append((start + t * 60, SLOW, slow(
            temp=during(20, 35, {"sda": 58}) | during(40, 60, {"sdb": 70}), pending=during(200, 205, {"sda": 1}) | during(210, 215, {"sdb": 12}),
            # sda: one sector, sdb: fifteen; back to 0 only to close the alert about the total
            replaced=during(220, 320, {"sda": 1}) | during(225, 320, {"sdb": 15}),
            modules=during(130, 140, {"cifs": 1024}) | (during(160, 170, {"docker": 8}) if t % 3 == 1 else {}))))
    return out


def live(second: int) -> list[tuple]:
    """The linux module stops (its slow values come back 30s after the fast ones), a disk is lost, the slow profile goes silent, then the computer is switched off and starts again."""
    if 490 <= second < 650:
        return []                                     # switched off: nothing may fire
    if 650 <= second < 670:
        return [(FAST, fast(ok=0)), (SLOW, slow(ok=0))]  # the agent is ready before pmcd: nothing may fire either
    out = [(FAST, fast(switches=None if 60 <= second < 170 else 4000.5))]
    if not (340 <= second < 460 or 670 <= second < 695):  # the first slow values come after the fast ones
        out.append((SLOW, slow(kernel=not 60 <= second < 200, lost="sdb" if 200 <= second < 310 else "")))
    return out


EMPTY = json.dumps({"pmcd_ok": 0, "pmcd_error": 'profile "workstation-slow" not found', "fetch_ms": 0.1, "timestamp": 0, "metrics": {}})
UNREADABLE = [(FAST, EMPTY), (SLOW, EMPTY), (FAST, answer({"kernel.all.pswitch": 1})), (SLOW, answer({"pmcd.agent.status": {"linux": 0}}))]
