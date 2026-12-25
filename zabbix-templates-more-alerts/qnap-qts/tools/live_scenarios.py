"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated NAS answers the three SNMP walks. Fourteen days of one reading per hour come first: they feed the trends and the forecasts. Then one reading per
minute. Each fault comes on its own part (disk, volume, port...), and the last part of each kind stays healthy: it must open nothing.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

QTS, Q24, IF, IFX = "1.3.6.1.4.1.55062.1", "1.3.6.1.4.1.24681.1", "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1"
Q = f"{Q24}.4.1.1.1.1"
NONE = "No Such Object available on this agent at this OID"
MIN, HOUR, HOURS = 60, 3600, 336
TB = 10**12
MACROS: dict[str, str] = {}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 0
SMART_ROWS = {  # number: disk, name, ID; the numbers go on from one disk to the next, as on a real NAS
    1: ("/dev/sda", "Retired_Block_Count", 5), 2: ("/dev/sda", "Current_Pending_Sector", 197), 3: ("/dev/sda", "Power-On_Hours", 9), 4: ("/dev/sdb", "Retired_Block_Count", 5),
    5: ("/dev/sdb", "SATA_R-Error_Count", 199), 6: ("/dev/sdb", "SSD_Life_Left", 231), 7: ("/dev/sdc", "Retired_Block_Count", 5), 8: ("/dev/sdc", "Current_Pending_Sector", 197)}
# Healthy parts, and an attribute that grows all its life
CALM = ("Disk #5 (", "Power-On_Hours", "[/dev/sdc]", "Volume Calm:", "Pool #3:", "RAID #3 (", "FAN #3:", "PSU #3:", "Interface eth3:")


def number(v: float) -> str:
    return f"INTEGER: {int(v)}"


def string(v: str) -> str:
    return f'STRING: "{v}"'


def table(base: str, rows: dict[int, dict[int, str]]) -> list[str]:
    return [f".{base}.{c}.{i} = {row[c]}" for c in sorted({c for row in rows.values() for c in row}) for i, row in rows.items() if c in row]


class Nas:
    def __init__(self) -> None:
        self.uptime, self.descr, self.cpu, self.latency = 9_000_000, "Linux NAS 5.2.8", 10, 89
        self.enc = {1: ["NAS-8", 40], 2: ["EXP-4", 38], 3: ["BOOT", 0]}
        self.fans = {n: [0, 1200] for n in (1, 2, 3)}
        self.supplies = {n: 0 for n in (1, 2, 3)}
        self.disks = {n: ["Good", f"SERIAL000{n}"] for n in range(1, 6)}
        self.raids = {n: "Ready" for n in (1, 2, 3)}
        self.pools = {n: 50.0 for n in (1, 2, 3)}
        self.volumes = {n: [name, 50.0, "Ready"] for n, name in enumerate(("Filling", "Burst", "Purged", "Secret", "Checked", "Gone", "Calm"), 1)}
        self.raw = {i: 0 for i in SMART_ROWS}
        self.value = {i: 100 for i in SMART_ROWS}
        self.link, self.speed, self.errors = ({p: v for p in (1, 2, 3)} for v in (1, 1000, 0))

    def fast(self) -> str:
        rows = table(IFX, {p: {6: "Counter64: 5000", 7: "Counter64: 50", 10: "Counter64: 5000", 11: "Counter64: 50"} for p in self.link})
        rows += table(IF, {p: {8: number(self.link[p]), 13: "Counter32: 0", 14: f"Counter32: {self.errors[p]}", 19: "Counter32: 0", 20: "Counter32: 0"} for p in self.link})
        rows += [".1.3.6.1.2.1.25.2.3.1.5.1 = INTEGER: 1000000", ".1.3.6.1.2.1.25.2.3.1.5.11 = INTEGER: 600000", f'.{Q24}.2.1.0 = STRING: "{self.cpu}.00 %"']
        rows += table(f"{Q}.4.3.1", {1: {1: number(1), 3: number(self.cpu)}}) + table(f"{Q24}.4.1.11.5.6.2.1", {1: {1: number(1), 2: number(1), 3: number(5), 4: number(self.latency)}})
        return "\n".join(rows)

    def slow(self, storage: bool = True) -> str:
        rows = [f'.1.3.6.1.2.1.1.1.0 = STRING: "{self.descr}"', f".1.3.6.1.2.1.1.3.0 = INTEGER: {int(self.uptime) * 100}", '.1.3.6.1.2.1.1.5.0 = STRING: "nas"']
        rows += table(IFX, {p: {1: string(f"eth{p}"), 15: f"Gauge32: {self.speed[p]}", 18: string("")} for p in self.link}) + table(IF, {p: {2: string(f"eth{p}")} for p in self.link})
        if storage:
            rows += table(f"{QTS}.10.2.1", {n: {1: number(n), 2: number(n), 3: string("Maker"), 4: string("MODEL" if s != "--" else "--"), 5: string(sn), 6: string("HDD"), 7: string(s),
                                                8: number(35), 9: f"Counter64: {4 * TB}"} for n, (s, sn) in self.disks.items()})
            rows += table(f"{QTS}.10.5.1", {n: {1: number(n), 2: number(n), 3: string(f"md{n}"), 4: string(s), 5: f"Counter64: {4 * TB}", 7: string("RAID1")} for n, s in self.raids.items()})
            rows += table(f"{QTS}.10.7.1", {n: {1: number(n), 2: number(n), 3: f"Counter64: {4 * TB}", 4: f"Counter64: {int(f / 100 * 4 * TB)}", 5: number(0)} for n, f in self.pools.items()})
            rows += table(f"{QTS}.10.9.1", {n: {1: number(n), 2: number(n), 3: f"Counter64: {4 * 10**9}", 4: f"Counter64: {int(f / 100 * 4 * 10**9)}", 5: string(s), 6: number(0), 8: string(name)}
                                            for n, (name, f, s) in self.volumes.items()})
        rows += table(f"{QTS}.10.34.1", {n: {3: string(name), 4: string("SERIAL"), 6: string("nas"), 7: number(t)} for n, (name, t) in self.enc.items()})
        rows += table(f"{QTS}.12.9.1", {n: {2: string(f"System FAN {n}")} for n in self.fans})
        rows += table(f"{Q}.2.2.1", {n: {1: number(n), 4: number(s), 5: number(rpm)} for n, (s, rpm) in self.fans.items()})
        rows += table(f"{Q}.3.2.1", {n: {1: number(n), 4: number(s), 5: number(4000), 6: number(35)} for n, s in self.supplies.items()})
        rows += table(f"{Q}.5.2.1", {n: {5: number(0), 7: number(0)} for n in self.disks})
        rows += table(f"{Q24}.4.1.1.2.1.11.2.1", {1: {1: number(1), 3: string("lun"), 5: number(1)}})
        return "\n".join(rows)

    def smart(self) -> str:
        rows = {i: {2: string(d), 3: string(n), 4: number(a), 5: number(self.value[i]), 6: number(100), 7: number(0), 8: f"Counter64: {self.raw[i]}", 9: string("Good")}
                for i, (d, n, a) in SMART_ROWS.items()}
        return "\n".join(table(f"{QTS}.10.3.1", rows) + table(f"{QTS}.15.1.1", {1: {2: string("App"), 3: string("1.0"), 6: number(0)}}))


def reachable(loss: float = 0) -> dict[str, object]:
    return {g.PING: 1, g.LOSS: loss, "icmppingsec": 0.002}


AVAILABLE = {"zabbix[host,snmp,available]": 1}
DISCOVERY = {g.FAST: Nas().fast(), g.SLOW: Nas().slow(), g.SMART: Nas().smart()}


def days(s: Nas, back: int) -> None:
    """The faults that need hours or days; ``back``: hours before the minutes start."""
    left = 90.0 if back > 330 else 90 - 8 * (330 - back) / 24 if back > 138 else 90.0  # 8% per day, then freed
    s.pools[1] = s.volumes[1][1] = left
    s.volumes[2][1] = 50.0 if back > 120 else 35.0
    s.volumes[3][1] = 50.0 if back > 100 else 80.0
    s.raids[2] = f"Synchronizing ({(250 - back) % 100}%)" if 250 >= back > 196 else "Ready"
    s.supplies[1] = -1 if 90 >= back > 82 and back % 2 else 0
    s.disks[4][1] = "SERIAL0004" if back > 60 else "SERIAL1234"
    s.descr = "Linux NAS 5.2.8" if back > 64 else "Linux NAS 5.2.9"
    s.raw |= {1: 0 if back > 300 else 3, 2: 2 if 200 >= back > 190 else 0, 3: 1000 - back, 4: 60 if back > 200 else 10, 5: 0 if back > 100 else 20}
    s.value[6] = 8 if 180 >= back > 170 else 100


def minutes(s: Nas, i: int) -> None:
    def during(first: int, last: int) -> bool:
        return first <= i < last

    whole, lost = Nas(), during(10, 35)
    for name, n in (("enc", 2), ("fans", 2), ("supplies", 2), ("disks", 1), ("raids", 1), ("pools", 2), ("volumes", 6)):
        parts = getattr(s, name)
        if lost:
            parts.pop(n, None)
        elif n not in parts:
            parts[n] = getattr(whole, name)[n]
    s.disks[2] = ["--", "--"] if lost else ["Good", "SERIAL0002"]
    s.disks[3][0] = "Abnormal" if during(10, 30) else "Good"
    s.fans[1][1] = 0 if during(10, 30) else 1200
    s.volumes[4][2] = "Locked" if during(10, 25) else "Ready"
    s.volumes[5][2] = "Checking" if during(10, 80) else "Ready"
    s.cpu = 70 if during(10, 145) else 10
    s.latency = 2000 if during(10, 80) else 89
    s.enc[1][1] = 55 if during(10, 80) else 40
    s.link[1] = 2 if during(10, 20) and i % 2 else 1
    s.speed[2] = 100 if during(10, 40) else 1000
    s.errors[3 - 1] += 600 if during(10, 40) else 0


EMPTY, MUTE, NO_FAST, NO_SMART, TOTAL = (150, 171), (180, 198), (205, 223), (205, 280), 300


def timeline(now: int) -> list[tuple]:
    start = now - (TOTAL + 2) * MIN
    s, out, boot = Nas(), [], start - (HOURS + 100) * HOUR

    def send(clock: int, values: dict) -> None:
        out.extend((clock, k, v) for k, v in values.items())

    for back in range(HOURS, 0, -1):
        clock = start - back * HOUR
        if back in (160, 158, 156):  # three restarts in a day
            boot = clock - 700
        s.uptime = clock - boot
        days(s, back)
        send(clock, reachable() | AVAILABLE | {g.FAST: s.fast(), g.SLOW: s.slow(), g.SMART: s.smart()})
    for i in range(TOTAL):
        clock = start + i * MIN
        s.uptime = clock - boot
        minutes(s, i)
        values = reachable(33.3 if 10 <= i < 70 and i % 2 else 0)
        if not MUTE[0] <= i < MUTE[1]:
            values |= AVAILABLE | {g.SLOW: s.slow(storage=not EMPTY[0] <= i < EMPTY[1])}
            if not NO_FAST[0] <= i < NO_FAST[1]:
                values[g.FAST] = s.fast()
            if i % 5 == 0:
                values[g.SMART] = f".{QTS}.10.3 = {NONE}" if NO_SMART[0] <= i < NO_SMART[1] else s.smart()
        send(clock, values)
    return out


def live(second: int) -> list[tuple]:
    return []


def defaults():
    s = Nas()
    s.disks[3][0], s.raw[2] = "Abnormal", 1
    return {g.SLOW: s.slow(), g.SMART: s.smart()}, ["Disk #3 (MODEL): Status tells of a problem", "Current_Pending_Sector: Sectors cannot be read"]


def _columns(walk: str, *drop: str) -> str:
    return "\n".join(line for line in walk.split("\n") if not any(line.startswith(f".{d}.") for d in drop))


_w = Nas()
_w.enc[1][1], _w.fans[1] = -1, [-1, -1]
_w.volumes[4][1:] = [0, "Locked"]
# Values of -1, a size of 0, missing columns, missing tables, answers that are not a walk
UNREADABLE = [(g.SLOW, _w.slow()), (g.SLOW, _w.slow().replace(f"Counter64: {4 * 10**9}\n", "Counter64: 0\n").replace(f"Counter64: {4 * TB}\n", "Counter64: 0\n")),
              (g.SLOW, _columns(Nas().slow(), f"{QTS}.10.2.1.7", f"{QTS}.10.5.1.4", f"{QTS}.10.9.1.5", f"{Q}.2.2.1.4", f"{Q}.3.2.1.4", "1.3.6.1.2.1.1.3")), (g.SLOW, Nas().slow(storage=False)),
              (g.FAST, Nas().fast().replace('"10.00 %"', '"--"').replace("INTEGER: 89", "INTEGER: -1")), (g.SMART, _columns(Nas().smart(), f"{QTS}.10.3.1.5", f"{QTS}.10.3.1.8", f"{QTS}.10.3.1.9"))]
UNREADABLE += [(key, bad) for key, oid in ((g.FAST, IFX), (g.SLOW, f"{QTS}.10.2"), (g.SMART, f"{QTS}.10.3")) for bad in (f".{oid} = {NONE}", "timeout", "")]


# --- A small model: one disk, one volume that is 70% full, a fan that cannot be read, no SMART table, no power supply, no pool. It is hot and busy, and restarts.
BARE_MACROS: dict[str, str] = {}
BARE_OPEN = ("Enclosure #1 (NAS-1): High temperature", "Disk #1 (MODEL): High temperature", "High memory utilization")


def bare_nas(uptime: int, i: int) -> dict[str, str]:
    s = Nas()
    s.uptime, s.cpu, s.enc, s.fans, s.supplies, s.pools, s.raids = uptime, 88 + i % 2, {1: ["NAS-1", 62]}, {1: [0, -1]}, {}, {}, {1: "Ready"}
    s.disks, s.volumes, s.link = {1: ["Good", "SERIAL"]}, {1: ["Data", 30 - i / 100, "Ready"]}, {1: 1}
    slow = _columns(s.slow(), f"{Q}.2.2.1.4", f"{Q}.5.2", f"{Q24}.4.1.1.2").replace("INTEGER: 35", "INTEGER: 50")
    return {g.SLOW: slow, g.FAST: _columns(s.fast(), f"{Q24}.4.1.11").replace("INTEGER: 600000", "INTEGER: 100000"), g.SMART: f".{QTS}.10.3 = {NONE}"}


def bare_discovery() -> dict[str, str]:
    return bare_nas(100_000, 0)


def bare_timeline(now: int) -> list[tuple]:
    out, total, restart = [], 100, 50
    for i in range(total):
        up = i * MIN + 100_000 if i < restart else (i - restart) * MIN + 60
        values = reachable(33.3 if i % 4 == 0 else 0) | AVAILABLE | bare_nas(up, i)
        if i % 5:
            values.pop(g.SMART)
        out += [(now - (total - i) * MIN, k, v) for k, v in values.items()]
    return out
