"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated switch answers the SNMP walks, in the form seen on a real one. One reading per hour comes first: a few days 4 weeks ago, then the last 104
hours, for the trends and for the alerts that need hours to close. Then one reading per minute: every fault of a port comes on its own port, and the
faults of the whole switch come one after the other. Some calm hours end the timeline.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

DOWN, DISABLED, UNSTABLE, FLAPS, SLOW, COMPUTER, OFF = 2, 3, 4, 5, 6, 7, 8
PORTS, SHARED = range(1, 9), (1, 5, 6, 7, 8)  # SHARED: ports that lose their link together


def name(port: int) -> str:
    return f"Ethernet1/0/{port}"


MACROS = {f'{{$SKS8300.{macro}:"{name(p)}"}}': "1" for macro, p in (("IF.CRITICAL", DOWN), ("IF.CRITICAL", DISABLED), ("IF.CRITICAL", UNSTABLE), ("IF.SPEEDCONTROL", SLOW))}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 0
# Zabbix ignores a pushed value that is older than the history period of its item, and builds no trend from it. Values that arrive in time are not concerned.
MACROS["{$SKS8300.HISTORY}"] = "60d"
MIN, HOUR, HOURS, CALM_HOURS = 60, 3600, 104, 8
IF, IFX, ENTITY = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1", "1.3.6.1.2.1.47.1.1.1.1"
NONE = "No Such Object available on this agent at this OID"
TOTAL = 536870912


def text(rows: list[tuple[str, str]]) -> str:
    return "\n".join(f".{oid} = {value}" for oid, value in rows)


def unipoe(cpu: int, memory: float, config: int = 2149, image: int = 14706767, flash: bool = True) -> str:
    files = "".join(f"-rw-        {size}            {file}\n" for size, file in ((image, "nos.img"), (config, "startup.cfg"), (120, "log.txt")) if size)
    values = {1: 'STRING: "RTL8390"', 6: f"INTEGER: {TOTAL}", 7: f"INTEGER: {int(TOTAL * memory / 100)}", 8: "INTEGER: 30", 9: "INTEGER: 0", 10: f"INTEGER: {cpu}",
              12: f'STRING: "total  14365K\n{files}\nDrive : flash:\nSize:30.0M  Used:14.9M  Available:15.1M  Use:50%\n"', 13: f"INTEGER: {cpu}",
              14: f"INTEGER: {cpu}", 15: f"INTEGER: {cpu}", 16: f"INTEGER: {cpu}", 17: "INTEGER: 11"}
    return text([(f"{g.UNIPOE}.{n}.0", v) for n, v in values.items() if flash or n != 12])


class Switch:
    def __init__(self) -> None:
        self.link = {p: 1 for p in PORTS}
        self.admin = {p: 1 for p in PORTS}
        self.speed = {p: 10000 for p in PORTS}
        self.half = {p: False for p in PORTS}
        self.serial, self.cpu, self.memory, self.name = "SERIAL0000", 12, 44.0, "switch"
        self.config, self.image = 2149, 14706767

    def interfaces(self) -> str:
        columns = [(f"{IFX}.1", lambda p: f'STRING: "{name(p)}"'), (f"{IFX}.18", lambda p: 'STRING: ""'), (f"{IF}.3", lambda p: "INTEGER: 6"),
                   (f"{IF}.7", lambda p: f"INTEGER: {self.admin[p]}"), (f"{IF}.8", lambda p: f"INTEGER: {self.link[p]}"),
                   (f"{IFX}.15", lambda p: f"Gauge32: {self.speed[p] if self.link[p] == 1 else 0}"),
                   ("1.3.6.1.2.1.10.7.2.1.19", lambda p: f"INTEGER: {3 if self.link[p] == 1 and not self.half[p] else 2}")]
        rows = [(f"{oid}.{p}", value(p)) for oid, value in columns for p in PORTS]
        return text(rows + [(f"{IFX}.1.100", 'STRING: "Vlan1"'), (f"{IF}.3.100", "INTEGER: 136"), (f"{IF}.8.100", "INTEGER: 1")])  # neither discovered nor counted

    def entity(self) -> str:
        values = {2: '"Switch"', 7: '"Switch"', 8: '"N/A"', 9: '"V2.00"', 10: '"250312"', 11: f'"{self.serial}"', 13: '"Switch"'}
        return text([(f"{ENTITY}.5.1", "INTEGER: 3")] + [(f"{ENTITY}.{c}.1", f"STRING: {v}") for c, v in values.items()])

    def fast(self, uptime: int) -> dict[str, object]:
        return {g.UPTIME: uptime * 100, g.IF_WALK: self.interfaces(), g.UNIPOE_WALK: unipoe(self.cpu, self.memory, self.config, self.image)}

    def slow(self) -> dict[str, object]:
        return {g.ENTITY_WALK: self.entity(), "sks8300.system.name": self.name, "sks8300.system.location": "room", "sks8300.system.contact": "admin",
                "sks8300.system.descr": "Switch", "sks8300.system.objectid": ".1.3.6.1.4.1.52208.1.1.1.1024"}


def reachable(loss: float = 0) -> dict[str, object]:
    return {g.PING: int(loss < 100), g.LOSS: loss, "icmppingsec": 0.002 if loss < 100 else 0}


_s = Switch()
DISCOVERY = {g.IF_WALK: _s.interfaces(), g.ENTITY_WALK: _s.entity()}
AVAILABLE = {g.SNMP: 1}
PHASES = [(12, "rest"), (36, "ports"), (12, "rest"), (4, "shared"), (12, "rest"), (34, "busy"), (10, "rest"), (18, "unread"), (12, "rest"), (18, "mute"), (12, "rest")]


def faults(s: Switch, minute: int) -> float:
    """The faults of the phase "ports"; ``minute`` counts from its start. Returns the packet loss."""
    def during(first: int, last: int) -> bool:
        return first <= minute < last

    s.link[DOWN] = 2 if during(1, 7) else 1
    for p, first in ((DISABLED, 1), (OFF, 10)):
        s.admin[p] = s.link[p] = 2 if during(first, first + 6) else 1
    s.link[UNSTABLE] = 2 if minute in (2, 5, 8) else 1
    s.link[FLAPS] = 2 if minute < 10 and minute % 2 else 1
    s.speed[SLOW] = 1000 if during(1, 20) else 10000
    s.cpu = 100 if during(0, 33) else 12
    s.memory = 75.0 if during(0, 33) else 44.0
    s.config = 0 if during(1, 20) else 2149
    return 100 if minute in (3, 7, 11, 15) else 0 if minute % 2 else 33.3


def timeline(now: int) -> list[tuple]:
    minutes = [(what, i) for n, what in PHASES for i in range(n)]
    start = now - CALM_HOURS * HOUR - (len(minutes) + 2) * MIN
    s, out, boot = Switch(), [], start - 2000 * HOUR

    def send(clock: int, values: dict) -> None:
        out.extend((clock, k, v) for k, v in values.items())

    for back in [*range(740, 670, -1), *range(HOURS, 0, -1)]:  # hours before the minutes start
        clock = start - back * HOUR
        if back in (98, 96, 94, 70):  # three restarts in a day, then one that loses the settings
            boot = clock - 600
        s.name = "Switch" if 69 >= back > 50 else "renamed" if back <= 50 else "switch"
        s.serial = "SERIAL0001" if back <= 45 else "SERIAL0000"
        # trendavg() counts every reading. A real switch gives as many each hour; here an hour of the hourly part has one, and an hour of the minutes has 60: the faults
        # of the minutes would weigh as much as a whole day of high memory, and open the alert about its growth again. Its reference of 4 weeks ago is high at that time.
        s.memory = 80.0 if 685 >= back > HOURS else 56.0 if 40 >= back > 18 else 44.0
        night = 20 >= back > 10  # a computer that is switched off, then sleeps with a slow link
        s.link[COMPUTER], s.speed[COMPUTER] = (2, 0) if night and back % 5 else (1, 1000 if night else 10000)
        send(clock, reachable() | AVAILABLE | s.fast(clock - boot) | s.slow())
    for i, (what, minute) in enumerate(minutes):
        clock, loss = start + i * MIN, 0.0
        if what == "ports":
            loss = faults(s, minute)
        for p in SHARED:
            if what in ("shared", "rest"):
                s.link[p] = 2 if what == "shared" else 1
        s.half[OFF] = what == "busy" and 1 <= minute < 10
        if what == "busy":
            s.cpu, s.memory, s.image = 80 if minute < 33 else 12, 98.0 if minute < 14 else 44.0, 0 if 1 <= minute < 20 else 14706767
        values = reachable(loss)
        if what != "mute":
            values |= AVAILABLE | s.fast(clock - boot)
        if what == "unread":
            values.pop(g.IF_WALK)
            values.pop(g.UNIPOE_WALK)
        send(clock, values)
    for half in range(1, 2 * CALM_HOURS + 1):
        s.config = 2311 if half >= 4 else 2149
        clock = start + len(minutes) * MIN + half * HOUR // 2
        send(clock, reachable() | AVAILABLE | s.fast(clock - boot))
    return out


# A computer that is switched off, or sleeps, may only open "Information" alerts.
CALM = f"Interface {name(COMPUTER)}("


def live(second: int) -> list[tuple]:
    return []


def defaults():
    s = Switch()
    s.serial = "SERIAL0002"
    return {g.ENTITY_WALK: s.entity(), "sks8300.system.location": "elsewhere"}, ["Device has been replaced", "Name, location or contact has changed"]


def _columns(walk: str, *keep: str) -> str:
    return "\n".join(line for line in walk.split("\n") if any(line.startswith(f".{k}.") for k in keep))


# Walks without some of their columns, a flash listing that says something else, answers that are not a walk
UNREADABLE = [(g.IF_WALK, _columns(_s.interfaces(), f"{IFX}.1", f"{IF}.3", f"{IF}.8")), (g.IF_WALK, _columns(_s.interfaces(), f"{IFX}.1", f"{IF}.3")),
              (g.UNIPOE_WALK, unipoe(12, 44, flash=False)), (g.UNIPOE_WALK, f'.{g.UNIPOE}.12.0 = STRING: "flash is busy"'),
              (g.UNIPOE_WALK, f".{g.UNIPOE}.6.0 = INTEGER: 0\n.{g.UNIPOE}.7.0 = INTEGER: 0"), (g.ENTITY_WALK, f".{ENTITY}.5.1 = INTEGER: 3")]
UNREADABLE += [(key, bad) for key, oid in ((g.IF_WALK, IFX), (g.UNIPOE_WALK, g.UNIPOE), (g.ENTITY_WALK, ENTITY)) for bad in (f".{oid} = {NONE}", "timeout", "")]


# --- A switch that gives only the basic values: no chassis table, flash listing, administrative state, duplex, location or contact; port 2 has no speed either.
#     It is busy, its memory is full, its port 1 is slower than declared; it loses packets, and restarts.
def bare_interfaces(state: int) -> str:
    rows = [(f"{oid}.{p}", v) for p in (1, 2) for oid, v in ((f"{IFX}.1", f'STRING: "{name(p)}"'), (f"{IFX}.18", 'STRING: ""'), (f"{IF}.3", "INTEGER: 6"), (f"{IF}.8", f"INTEGER: {state}"))]
    return text(rows + [(f"{IFX}.15.1", "Gauge32: 1000")])


def bare_discovery() -> dict[str, str]:
    return {g.IF_WALK: bare_interfaces(1)}


BARE_MACROS = {"{$SKS8300.IF.CRITICAL}": "1", "{$SKS8300.IF.SPEED.MIN}": "10000"}
BARE_OPEN = {g.LABEL + n for n in ("CPU is saturated", "Memory is exhausted", f"Interface {name(1)}(): Important port is down", f"Interface {name(2)}(): Important port is down",
                                   f"Interface {name(1)}(): Link is slower than expected")}


def bare_timeline(now: int) -> list[tuple]:
    out, total, restart = [], 100, 50
    for i in range(total):
        clock = now - (total - i) * MIN
        up = i * MIN + 100_000 if i < restart else (i - restart) * MIN + 60
        values = reachable(33.3 if i % 4 == 0 else 0) | {g.UPTIME: up * 100, g.UNIPOE_WALK: unipoe(100, 99, flash=False), g.ENTITY_WALK: f".{ENTITY} = {NONE}",
                                                         g.IF_WALK: bare_interfaces(1 if i < total - 10 else 2)}
        if i % 50 == 0:
            values["sks8300.system.name"] = "Switch"
        out += [(clock, k, v) for k, v in values.items()]
    return out
