"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated switch answers the two SNMP walks. Four weeks of one reading per hour feed the trends, then every fault comes on its own port and
goes away, then the faults of the whole device come one after the other: frozen counters, silent walk, empty table, lost ports, holes.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

# nodata() reads the real time, and the values of the timeline are old: without this, "No statistics data" would hide all the others.
# A pushed value older than the history period is dropped, trends included: the scenario needs four weeks of trends.
MACROS = {"{$RMON.NODATA.TIMEOUT}": "40d", "{$RMON.HISTORY}": "60d", '{$RMON.IF.CRITICAL:"port2"}': "1", '{$RMON.IF.CRITICAL:"port3"}': "1"}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 60
MIN, HOUR, HOURS = 60, 3600, 29 * 24
EPOCH = 1_760_000_000  # the counters started then, so that two calls of timeline() agree
ES, HC, IF, IFX = "1.3.6.1.2.1.16.1.1.1", "1.3.6.1.2.1.16.1.7.1", "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1"
EMPTY = f".{ES} = No Such Object available on this agent at this OID"

SILENT, LESS, FULL, DUPLEX, DAMAGED, HOURLY, PEAK, SMALL, WRAP, PLAIN, LOST = 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, (12, 13)
# Unusual rates for 3 hours; the same ones already seen one week earlier (SEEN); a port without any previous week (NEW)
MORE_BITS, MORE_PKTS, MORE_BCAST, MORE_MCAST, MORE_ERRORS, SEEN, NEW = range(14, 21)
SURGES = {MORE_BITS: {"octets": 2_500_000}, MORE_PKTS: {"octets": 500_000, "pkts": 5000, "s1024": 4900}, MORE_BCAST: {"bcast": 80},
          MORE_MCAST: {"mcast": 150}, MORE_ERRORS: {"crc": 0.008, "frag": 0.008, "under": 0.008}, SEEN: {"octets": 2_500_000}}
QUIET = [f"RMON [port{p}]: Abnormal {what} compared to previous weeks" for p in (SEEN, NEW) for what in ("traffic", "packet rate")]
PORTS = range(1, 21)
# PLAIN: no HC-RMON-MIB, no ifXTable, no speed, no frame size. WRAP: 10 Gbit/s with 32-bit counters.
COLUMNS = {"drops": 3, "octets": 4, "pkts": 5, "bcast": 6, "mcast": 7, "crc": 8, "under": 9, "over": 10, "frag": 11, "jab": 12, "coll": 13,
           "s64": 14, "s65": 15, "s128": 16, "s256": 17, "s512": 18, "s1024": 19}
WIDE = {"octets": 4, "pkts": 2, "s64": 6, "s65": 8, "s128": 10, "s256": 12, "s512": 14, "s1024": 16}
USUAL = {"octets": 125000, "pkts": 1000, "bcast": 10, "mcast": 5, "s64": 100, "s1024": 900}


def usual(port: int) -> dict[str, float]:
    if port in (LESS, NEW):
        return USUAL | {"octets": 12_500_000, "pkts": 10000, "s64": 1000, "s1024": 9000}
    return USUAL | {"pkts": 100, "octets": 12500, "bcast": 1} if port == DAMAGED else USUAL


def control(wide_wrap: bool = False) -> str:
    out = []
    for p in PORTS:
        out += [f".{ES}.2.{p} = OID: .1.3.6.1.2.1.2.2.1.1.{p}", f'.{ES}.20.{p} = STRING: "test"', f".{ES}.21.{p} = INTEGER: 1", f'.{IF}.2.{p} = STRING: "port{p}"']
        if p == PLAIN:
            continue
        if p != WRAP or wide_wrap:
            out.append(f".{HC}.4.{p} = Counter64: 1")
        out += [f'.{IFX}.1.{p} = STRING: "port{p}"', f'.{IFX}.18.{p} = STRING: ""', f".{IFX}.15.{p} = Gauge32: {10000 if p == WRAP else 1000}"]
    return "\n".join(out)


class Switch:
    """Counters that go up with time; ``faults`` replaces the usual rates of some ports."""

    def __init__(self, clock: int) -> None:
        self.last = clock
        self.count = {(p, c): usual(p).get(c, 0) * (clock - EPOCH) for p in PORTS for c in COLUMNS}

    def advance(self, clock: int, faults: dict[int, dict[str, float]], still: bool = False) -> None:
        for (p, c) in self.count:
            if not still:
                self.count[p, c] += (usual(p) | faults.get(p, {})).get(c, 0) * (clock - self.last)
        self.last = clock

    def restart(self) -> None:
        self.count = dict.fromkeys(self.count, 0)

    def walk(self, absent: tuple = ()) -> str:
        out = []
        for p in PORTS:
            if p in absent:
                continue
            for c, column in COLUMNS.items():
                value = int(self.count[p, c] + 1e-6)
                if not (p == PLAIN and c.startswith("s")):
                    out.append(f".{ES}.{column}.{p} = Counter32: {value % 2 ** 32}")
                if p not in (PLAIN, WRAP) and c in WIDE:
                    out.append(f".{HC}.{WIDE[c]}.{p} = Counter64: {value}")
        return "\n".join(out)


DISCOVERY = {g.CONTROL: control()}
PORT_FAULTS = {
    SILENT: dict.fromkeys(COLUMNS, 0),
    FULL: {"octets": 120e6, "pkts": 80000, "s1024": 79900},
    DUPLEX: {"coll": 5, "crc": 0.05, "frag": 0.05},
    DAMAGED: {"crc": 0.5},
    PEAK: {"bcast": 150},
    SMALL: {"octets": 9.6e6, "pkts": 150000, "s64": 145000, "s1024": 5000},
}
# (minutes, what happens). "rest" is an ordinary time.
PHASES = [(75, "rest"), (25, "ports"), (30, "rest"), (5, "loop"), (10, "rest"), (14, "errors"), (15, "rest"), (9, "frozen"), (10, "rest"),
          (14, "stopped"), (15, "restarted"), (14, "gone"), (20, "rest"), (22, "lost"), (15, "rest"), (66, "holes"), (30, "rest")]


def timeline(now: int) -> list[tuple]:
    minutes = [what for n, what in PHASES for _ in range(n)]
    start = now - (len(minutes) + 3) * MIN
    first = start - HOURS * HOUR
    switch, out = Switch(first), []

    def values(clock: int, walk: str | None, storm: int = 0, bad: int = 0, active: int = 20) -> None:
        up = clock - first + 5000
        out.extend((clock, k, v) for k, v in ((g.STATS, walk), (g.UPTIME, up * 100), (g.STORM, storm), (g.ERRORS, bad), (g.ACTIVE, active)) if v is not None)

    out.append((first, g.CONTROL, control()))
    for h in range(HOURS):
        faults = {}
        if HOURS - 17 <= h < HOURS - 10:
            faults[HOURLY] = {"crc": 10 / HOUR}
        if HOURS - 8 <= h < HOURS - 3:
            faults[LESS] = {"octets": 125000, "pkts": 100}
            faults |= SURGES
        if HOURS - 8 <= h + 7 * 24 < HOURS - 3:
            faults[SEEN] = SURGES[SEEN]
        switch.advance(first + h * HOUR, faults)
        values(first + h * HOUR, switch.walk(() if h > HOURS - 48 else (NEW,)))
    before = ""
    for i, what in enumerate(minutes):
        clock = start + i * MIN
        switch.advance(clock, PORT_FAULTS if what == "ports" else {}, still=what == "frozen")
        if what == "restarted" and before == "stopped":
            switch.restart()
        before = what
        walk = switch.walk(LOST if what == "lost" else ())
        if what == "gone":
            walk = EMPTY
        elif what == "stopped" or what == "holes" and i % 3:
            walk = None
        values(clock, walk, 3 if what == "loop" else 0, 4 if what == "errors" else 0, 0 if what in ("frozen", "stopped", "gone") else 20)
    return out


def live(second: int) -> list[tuple]:
    """The device now offers 64-bit counters for the fast port: the discovery rule corrects the counter width."""
    return [(g.CONTROL, control(wide_wrap=True))]


def defaults():
    return {}, ["port10]: Counters wrap between two readings"]


# A walk without the error counters, a table that is gone, an answer that is not a walk
UNREADABLE = [(g.STATS, "\n".join(line for line in Switch(EPOCH + HOUR).walk().split("\n") if f".{ES}.5." in line)), (g.STATS, EMPTY), (g.STATS, "timeout"), (g.STATS, ""),
              (g.CONTROL, f".{ES}.2 = No Such Object available on this agent at this OID")]


# --- A device with the etherStats table only: no HC-RMON-MIB, no name, no speed, no frame size; port 2 has no error counter either
def bare_control() -> str:
    return "\n".join(f".{ES}.2.{p} = OID: .1.3.6.1.2.1.2.2.1.1.{p}\n.{ES}.21.{p} = INTEGER: 1" for p in (1, 2))


def bare_timeline(now: int) -> list[tuple]:
    out = [(now - 91 * MIN, g.CONTROL, bare_control())]
    for i in range(90):
        clock, lines = now - (90 - i) * MIN, []
        for p in (1, 2):
            for c, column in COLUMNS.items():
                if c.startswith("s") or p == 2 and c not in ("octets", "pkts", "bcast", "mcast"):
                    continue
                lines.append(f".{ES}.{column}.{p} = Counter32: {int(USUAL.get(c, 0) * i * MIN)}")
        out += [(clock, k, v) for k, v in ((g.STATS, "\n".join(lines)), (g.UPTIME, (1000 + i * MIN) * 100), (g.STORM, 0), (g.ERRORS, 0), (g.ACTIVE, 2))]
    return out
