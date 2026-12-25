"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated switch answers the SNMP walks. Four days of one reading per hour come first: they feed the trends, and hold the alerts that need a day to
close. Then one reading per minute: every fault of a port comes on its own port, and the faults of the whole switch come one after the other.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

HALF, DOWN, DISABLED, UNSTABLE, FLAPS, SLOW, NO_POWER = 1, 2, 3, 5, 6, 7, 8
FAULT, FAULT_ONLY = 15, 16
OFF, OVERLOAD, DENIED, LOSSES, HANGS, VOLTAGE, COMPUTER = 4, 9, 10, 11, 12, 13, 14
PORTS, SHARED = range(1, 27), range(14, 27)  # SHARED: ports that lose their link together
MACROS = {f'{{$SG300.{name}:"gi{p}"}}': "1" for name, p in (("IF.CRITICAL", DOWN), ("IF.CRITICAL", DISABLED), ("IF.CRITICAL", UNSTABLE), ("IF.SPEEDCONTROL", SLOW), ("POE.CRITICAL", NO_POWER), ("POE.CRITICAL", FAULT))}
MAX_PROBLEMS: dict[str, int] = {"Cisco SG300: PoE PSE {#SNMPINDEX}: Power is cut on all the ports": 2}  # switched off, then faulty
# (alert, alert that waits for it): one value closes both. The second one must stay open until then, and close within CLOSED_WITHIN seconds.
TOGETHER = [(f"Interface gi{DOWN}(): Important port is down", f"Interface gi{DOWN}(): Link down"),
            (f"Interface gi{FAULT}: Important powered device has no power", f"Interface gi{FAULT}: PoE fault"),
            (f"Interface gi{FAULT}: Important powered device has no power", f"Interface gi{FAULT}: PoE stopped delivering power"),
            (f"Interface gi{FAULT_ONLY}: PoE fault", f"Interface gi{FAULT_ONLY}: PoE stopped delivering power"),
            ("PoE PSE 1: Power is cut on all the ports", "PoE PSE 1: PSE is off"), ("PoE PSE 1: Power is cut on all the ports", "PoE PSE 1: PSE is faulty")]
CLOSED_WITHIN = 180
LIVE_SECONDS = 0
MIN, HOUR, HOURS = 60, 3600, 104
IF, IFX, PSE, POE_PORT, ENV = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1", "1.3.6.1.2.1.105.1.3.1.1", "1.3.6.1.4.1.9.6.1.101.108.1.1", "1.3.6.1.4.1.9.6.1.101.83.1"
NONE = "No Such Object available on this agent at this OID"


def index(port: int) -> int:
    return 48 + port


def text(rows: list[tuple[str, str]]) -> str:
    return "\n".join(f".{oid} = {value}" for oid, value in rows)


class Switch:
    def __init__(self) -> None:
        self.link = {p: 1 for p in PORTS}
        self.admin = {p: 1 for p in PORTS}
        self.speed = {p: 1000 for p in PORTS}
        self.half = False
        self.moved = {p: 4000 for p in PORTS}
        self.detect = {p: 3 for p in PORTS}
        self.watts = {p: 5000 for p in PORTS}
        self.volts = {p: 53000 for p in PORTS}
        self.count = {(p, k): 0 for p in PORTS for k in g.COUNTERS}
        self.budget, self.used, self.pse = 382, 130, 1
        self.fans = {n: 1 for n in (1, 2, 3)}
        self.supplies: dict[int, int | None] = {n: 1 for n in (1, 2, 3, 4)}
        self.serial, self.cpu, self.saved, self.name = "SERIAL0000", 40, 1, "switch"

    def interfaces(self) -> str:
        columns = [(f"{IFX}.1", lambda p: f'STRING: "gi{p}"'), (f"{IFX}.18", lambda p: 'STRING: ""'), (f"{IF}.3", lambda p: "INTEGER: 6"),
                   (f"{IF}.7", lambda p: f"INTEGER: {self.admin[p]}"), (f"{IF}.8", lambda p: f"INTEGER: {self.link[p]}"),
                   (f"{IFX}.15", lambda p: f"Gauge32: {self.speed[p]}"), ("1.3.6.1.2.1.10.7.2.1.19", self.duplex)]
        rows = [(f"{oid}.{index(p)}", value(p)) for oid, value in columns for p in PORTS]
        # An unused link aggregation, always down: neither discovered nor counted
        return text(rows + [(f"{IFX}.1.1000", 'STRING: "Po1"'), (f"{IF}.3.1000", "INTEGER: 161"), (f"{IF}.8.1000", "INTEGER: 1")])

    def duplex(self, port: int) -> str:
        """A port without link answers half duplex (2), as real switches do."""
        return "INTEGER: 2" if self.link[port] != 1 or (port == HALF and self.half) else "INTEGER: 3"

    def poe(self) -> str:
        rows = [(f"{g.O_PSE_PORT}.{c}.1.{index(p)}", f"INTEGER: {v}") for p in PORTS for c, v in ((3, 1), (6, self.detect[p]), (10, 4))]
        rows += [(f"{PSE}.{c}.1", f"Gauge32: {v}") for c, v in ((2, self.budget), (3, self.pse), (4, self.used), (5, 95))]
        return text(rows + [(f"{IFX}.1.{index(p)}", f'STRING: "gi{p}"') for p in PORTS])

    def poe_ports(self) -> str:
        return text([(f"{POE_PORT}.{c}.1.{index(p)}", f"INTEGER: {v}") for p in PORTS for c, v in ((3, self.volts[p]), (4, 94), (5, self.watts[p]))])

    def counters(self) -> str:
        return text([(f"{g.O_PSE_PORT}.{c[0]}.1.{index(p)}", f"Counter32: {self.count[p, k]}") for k, c in g.COUNTERS.items() for p in PORTS])

    def changes(self) -> str:
        return text([(f"{g.O_LASTCHANGE}.{index(p)}", str(self.moved[p] * 100)) for p in PORTS])

    def environment(self) -> str:
        rows = []
        for table, name, parts in ((1, "fan", self.fans), (2, "ps", self.supplies)):
            for n, state in parts.items():
                if state is not None:
                    rows += [(f"{ENV}.{table}.1.2.{67109000 + n}", f'STRING: "{name}{n}_unit1"'), (f"{ENV}.{table}.1.3.{67109000 + n}", f"INTEGER: {state}")]
                    rows += [(f"{ENV}.2.1.4.{67109000 + n}", "INTEGER: 2")] if table == 2 else []
        return text(rows)

    def entity(self) -> str:
        values = {2: '"48-Port Gigabit PoE Managed Switch"', 7: '"1"', 8: '"V02"', 9: '"1.3.5.06"', 10: '"1.4.11.5"', 11: f'"{self.serial}"', 13: '"MODEL"'}
        return text([("1.3.6.1.2.1.47.1.1.1.1.5.67108992", "INTEGER: 3")] + [(f"1.3.6.1.2.1.47.1.1.1.1.{c}.67108992", f"STRING: {v}") for c, v in values.items()])

    def processor(self) -> str:
        return text([(f"1.3.6.1.4.1.9.6.1.101.1.{c}.0", f"INTEGER: {v}") for c, v in ((6, 1), (7, self.cpu), (8, self.cpu), (9, self.cpu))])

    def fast(self, uptime: int) -> dict[str, object]:
        return {g.UPTIME: uptime * 100, g.IF_WALK: self.interfaces(), g.IF_CHANGE: self.changes(), g.POE: self.poe(), g.POE_PORT: self.poe_ports(), g.ENV: self.environment(),
                "sg300.cpu.get": self.processor()}

    def slow(self) -> dict[str, object]:
        return {g.ENTITY: self.entity(), "sg300.system.name": self.name, "sg300.system.location": "room", "sg300.system.contact": "admin",
                "sg300.system.descr": "48-Port Gigabit PoE Managed Switch", "sg300.system.objectid": ".1.3.6.1.4.1.9.6.1.83.48.5"}


def reachable(loss: float = 0) -> dict[str, object]:
    return {g.PING: 1, g.LOSS: loss, "icmppingsec": 0.002}


_s = Switch()
DISCOVERY = {g.IF_WALK: _s.interfaces(), g.POE: _s.poe(), g.ENV: _s.environment(), g.ENTITY: _s.entity()}
AVAILABLE = {"zabbix[host,snmp,available]": 1}
PHASES = [(12, "rest"), (36, "ports"), (12, "rest"), (4, "shared"), (12, "rest"), (7, "full"), (8, "rest"), (4, "smaller"), (4, "rest"), (5, "off"), (6, "rest"), (5, "faulty"), (6, "rest"),
          (18, "unread"), (12, "rest"), (18, "mute"), (50, "rest")]


def faults(s: Switch, minute: int, uptime: int) -> None:
    """The faults of the ports and parts, all within the phase "ports"; ``minute`` counts from its start."""
    def during(first: int, last: int) -> bool:
        return first <= minute < last

    s.link[DOWN] = 2 if during(1, 7) else 1
    for p in (DISABLED, OFF):
        s.admin[p] = s.link[p] = 2 if during(1, 7) else 1
    if during(0, 12):
        s.moved[FLAPS] = uptime - 5
    s.half = during(1, 12)
    s.speed[SLOW] = 100 if during(1, 20) else 1000
    s.detect[NO_POWER] = 2 if during(1, 8) else 3
    for p in (FAULT, FAULT_ONLY):  # the power stops, then the switch finds a fault
        s.detect[p] = 2 if during(1, 2) else 4 if during(2, 8) else 3
    s.count[OVERLOAD, "overload"] = int(minute >= 5)
    s.count[DENIED, "denied"] = int(minute >= 5)
    s.count[LOSSES, "lost"] = min(minute // 5, 3)
    s.watts[HANGS] = 500 if during(0, 34) else 5000
    s.volts[VOLTAGE] = 40000 if during(0, 13) else 53000
    s.cpu = 100 if during(0, 33) else 40
    s.fans[1] = 5 if during(1, 9) else 1
    s.fans[3] = 9 if during(1, 4) else 1
    s.supplies[1] = None if during(1, 9) else 1
    s.supplies[3] = 7 if during(1, 4) else 1
    s.supplies[4] = 8 if during(1, 4) else 1


def timeline(now: int) -> list[tuple]:
    minutes = [what for n, what in PHASES for _ in range(n)]
    start = now - (len(minutes) + 2) * MIN
    s, out, boot = Switch(), [], start - (HOURS + 100) * HOUR

    def send(clock: int, values: dict) -> None:
        out.extend((clock, k, v) for k, v in values.items())

    for back in range(HOURS, 0, -1):  # hours before the minutes start
        clock = start - back * HOUR
        if back in (98, 96, 94, 70):  # three restarts in a day, then one that loses the settings
            boot = clock - 600
        s.name = "switchdefault" if back <= 69 else "switch"
        s.name = "renamed" if back <= 50 else s.name
        s.serial = "SERIAL0001" if back <= 45 else s.serial
        s.saved = 2 if 90 >= back > 55 else 1
        s.fans[2] = 2 if 90 >= back > 82 and back % 2 else 1
        s.supplies[2] = 2 if 90 >= back > 82 and back % 2 else 1
        if 40 >= back > 32:
            s.moved[UNSTABLE] = clock - boot - 30
        night = 20 >= back > 10  # a computer that is switched off, then sleeps with a slow link
        s.link[COMPUTER], s.speed[COMPUTER] = (2, 10) if night and back % 5 else (1, 10 if night else 1000)
        send(clock, reachable() | AVAILABLE | s.fast(clock - boot) | s.slow() | {g.SAVED: f".{g.O_SAVED}.0 = INTEGER: {s.saved}", g.POE_COUNTERS: s.counters()})
    first = 0
    for i, what in enumerate(minutes):
        clock = start + i * MIN
        if what == "ports":
            first = first or i
            faults(s, i - first, clock - boot)
        for p in SHARED:
            s.link[p] = 2 if what == "shared" else 1
        s.used = {"full": 376, "off": 0, "faulty": 0}.get(what, 130)
        s.budget = 300 if what == "smaller" else 382
        s.pse = {"off": 2, "faulty": 3}.get(what, 1)
        values = reachable(33.3 if what == "ports" and (i - first) % 2 == 0 else 0)
        if what != "mute":
            values |= AVAILABLE | s.fast(clock - boot)
            if i % 5 == 0:
                values[g.POE_COUNTERS] = s.counters()
            if i % 10 == 0:
                values[g.SAVED] = f".{g.O_SAVED}.0 = INTEGER: 1"
        if what == "unread":
            values.pop(g.IF_WALK)
            values.pop(g.POE)
        send(clock, values)
    return out


# A computer that is switched off, or sleeps, may only open "Information" alerts.
CALM = f"Interface gi{COMPUTER}("


def live(second: int) -> list[tuple]:
    return []


def defaults():
    s = Switch()
    s.fans[3], s.supplies[4] = 9, 8
    return {g.ENV: s.environment()}, ["Fan fan3_unit1: State cannot be read", "Power supply ps4_unit1: Backup supply is in use"]


def _columns(walk: str, *keep: str) -> str:
    return "\n".join(line for line in walk.split("\n") if any(line.startswith(f".{k}.") for k in keep))


# Walks without some of their columns, a table that is gone, answers that are not a walk
UNREADABLE = [(g.IF_WALK, _columns(_s.interfaces(), f"{IFX}.1", f"{IF}.3", f"{IF}.8")), (g.IF_WALK, _columns(_s.interfaces(), f"{IFX}.1", f"{IF}.3")),
              (g.POE, _columns(_s.poe(), f"{g.O_PSE_PORT}.3", f"{IFX}.1", f"{PSE}.2")), (g.POE, _columns(_s.poe(), f"{IFX}.1"))]
UNREADABLE += [(key, bad) for key, oid in ((g.POE, g.O_PSE_PORT), (g.POE_PORT, f"{POE_PORT}.3"), (g.POE_COUNTERS, f"{g.O_PSE_PORT}.8"), (g.IF_CHANGE, g.O_LASTCHANGE), (g.ENV, ENV),
                                           ("sg300.cpu.get", "1.3.6.1.4.1.9.6.1.101.1.6"), (g.SAVED, g.O_SAVED)) for bad in (f".{oid} = {NONE}", "timeout", "")]


# --- A small model: no PoE, no fan, no power supply table, no state of the configuration; port 2 has neither speed, duplex nor last change.
#     It is busy, loses packets, and restarts.
def bare_discovery() -> dict[str, str]:
    return {g.IF_WALK: bare_interfaces(1), g.POE: f'.{IFX}.1.49 = STRING: "gi1"\n.{IFX}.1.50 = STRING: "gi2"', g.ENV: f".{ENV} = {NONE}", g.ENTITY: _s.entity()}


def bare_interfaces(state: int) -> str:
    rows = [(f"{oid}.{index(p)}", v) for p in (1, 2) for oid, v in ((f"{IFX}.1", f'STRING: "gi{p}"'), (f"{IFX}.18", 'STRING: ""'), (f"{IF}.3", "INTEGER: 6"),
                                                                 (f"{IF}.7", "INTEGER: 1"), (f"{IF}.8", f"INTEGER: {state}"))]
    return text(rows + [(f"{IFX}.15.49", "Gauge32: 100")])


BARE_MACROS = {'{$SG300.IF.CRITICAL}': "1", '{$SG300.POE.CRITICAL}': "1", '{$SG300.IF.SPEEDCONTROL}': "1"}
BARE_OPEN = {"Cisco SG300: CPU is saturated", "Cisco SG300: Interface gi1(): Important port is down", "Cisco SG300: Interface gi2(): Important port is down"}


def bare_timeline(now: int) -> list[tuple]:
    out, total, restart = [], 100, 50
    for i in range(total):
        clock = now - (total - i) * MIN
        up = i * MIN + 100_000 if i < restart else (i - restart) * MIN + 60
        values = reachable(33.3 if i % 4 == 0 else 0) | bare_discovery() | {
            g.UPTIME: up * 100, "sg300.cpu.get": text([(f"1.3.6.1.4.1.9.6.1.101.1.{c}.0", f"INTEGER: {v}") for c, v in ((6, 1), (7, 100), (8, 100), (9, 100))]),
            g.IF_WALK: bare_interfaces(1 if i < total - 10 else 2), g.IF_CHANGE: f".{g.O_LASTCHANGE}.49 = Timeticks: (500) 0:00:05.00",
            g.POE_PORT: f".{POE_PORT}.3 = {NONE}", g.POE_COUNTERS: f".{g.O_PSE_PORT}.8 = {NONE}", g.SAVED: f".{g.O_SAVED} = {NONE}"}
        if i % 50 == 0:
            values |= {"sg300.system.name": "switch", "sg300.system.location": "", "sg300.system.contact": ""}
        out += [(clock, k, v) for k, v in values.items()]
    return out
