"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated access point end of a bridge, with two stations, answers the SNMP walks with the tables of a real device. First some hours 4 to 5 weeks
ago, then five days of one reading per hour, for the faults that last, then one reading per minute for the others.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MACROS: dict[str, str] = {}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 0
MIN, HOUR, HOURS = 60, 3600, 110
UBNT, IF, RES = "1.3.6.1.4.1.41112.1.4", "1.3.6.1.2.1.2.2.1", "1.3.6.1.4.1.10002.1.1.1"
NONE = "No Such Object available on this agent at this OID"
NAMES = {1: "lo", 2: "eth0", 3: "gre0", 4: "wifi1", 5: "teql0", 6: "wifi0", 7: "ath0", 9: "br0", 11: "airview1"}
ETH = 2
PEERS = {"1.2.0.0.0.0.17": ("Station A", "192.0.2.11"), "1.2.0.0.0.0.18": ("Station B", "192.0.2.12")}
CAPACITY = 655200  # kbit/s


def text(rows: list[tuple[str, object]]) -> str:
    return "\n".join(f".{oid} = {value}" for oid, value in rows)


def columns(walk: str, *keep: str) -> str:
    """Only these columns or rows of a walk."""
    return "\n".join(line for line in walk.split("\n") if any(line.startswith(f".{k}.") for k in keep))


class Device:
    def __init__(self) -> None:
        self.signal, self.noise, self.chains, self.capacity, self.air = -40, -87, (54, 53), (CAPACITY, CAPACITY), (4, 3)
        self.peers, self.frequency, self.eth, self.speed = list(PEERS), 5180, 1, 1_000_000_000
        self.octets, self.errors = 1000, 0

    def pass_minute(self, errors: int = 0) -> None:
        self.octets += 1_000_000
        self.errors += errors

    def status(self) -> list[tuple[str, object]]:
        return [(f"{UBNT}.5.1.{c}.1", v) for c, v in (
            (2, 'STRING: "bridge"'), (4, "Hex-STRING: 02 00 00 00 00 01"), (5, f"INTEGER: {self.signal}"), (6, f"INTEGER: {self.signal + 96}"), (7, "INTEGER: 33"), (8, f"INTEGER: {self.noise}"),
            (9, "INTEGER: 866700032"), (10, "INTEGER: 866700032"), (11, 'STRING: "WPA2"'), (12, "INTEGER: 1"), (14, "INTEGER: 80"), (15, f"Gauge32: {len(self.peers)}"))]

    def stations(self, connected: int) -> list[tuple[str, object]]:
        cells = ((2, lambda p: f'STRING: "{PEERS[p][0]}"'), (3, lambda p: f"INTEGER: {self.signal}"), (4, lambda p: f"INTEGER: {self.noise}"), (10, lambda p: f"IpAddress: {PEERS[p][1]}"),
                 (11, lambda p: "INTEGER: 866700032"), (12, lambda p: "INTEGER: 866700032"), (13, lambda p: f"Counter64: {self.octets}"), (14, lambda p: f"Counter64: {self.octets}"),
                 (15, lambda p: str(connected * 100)), (16, lambda p: "INTEGER: 35"), (17, lambda p: f"INTEGER: {self.capacity[0]}"), (18, lambda p: f"INTEGER: {self.capacity[1]}"),
                 (19, lambda p: f"INTEGER: {self.air[0]}"), (20, lambda p: f"INTEGER: {self.air[1]}"), (21, lambda p: "INTEGER: 0"))
        return [(f"{UBNT}.7.1.{c}.{p}", value(p)) for c, value in cells for p in self.peers]

    def fast(self, connected: int) -> str:
        return text([(f"{UBNT}.2.1.2.1.{n}", f"INTEGER: {v}") for n, v in enumerate(self.chains, 1)] + self.status() + self.stations(connected) + [(f"{UBNT}.8.3.0", "INTEGER: 1540")])

    def slow(self, connected: int) -> str:
        config = ((2, "INTEGER: 4"), (4, f"INTEGER: {self.frequency}"), (5, "INTEGER: 2"), (6, "INTEGER: -4"), (8, "INTEGER: 3"), (9, 'STRING: "23"'))
        memory = ((1, 61960), (2, 15536), (3, 3196), (4, 0))
        return text([(f"{UBNT}.1.1.{c}.1", v) for c, v in config] + self.status() + self.stations(connected) + [(f"{UBNT}.8.2.0", "INTEGER: 1")]
                    + [(f"{RES}.1.{n}.0", f"Gauge32: {v}") for n, v in memory] + [(f"{RES}.4.2.1.3.{n}", "Gauge32: 2") for n in (1, 2, 3)])

    def config(self) -> str:
        cells = ((2, lambda i: f'STRING: "{NAMES[i]}"'), (3, lambda i: "INTEGER: 6"), (4, lambda i: "INTEGER: 1500"), (5, lambda i: f"Gauge32: {self.speed if i == ETH else 0}"),
                 (6, lambda i: "STRING: 2:0:0:0:0:1"), (7, lambda i: "INTEGER: 1"), (8, lambda i: f"INTEGER: {self.eth if i == ETH else 1}"))
        return text([(f"{IF}.{c}.{i}", value(i)) for c, value in cells for i in NAMES])

    def stats(self) -> str:
        return text([(f"{IF}.{c}.{i}", f"Counter32: {self.octets if c in (10, 11, 16, 17) else self.errors if c == 14 and i == ETH else 0}") for c in (10, 11, 13, 14, 16, 17, 19, 20) for i in NAMES])

    def answers(self, uptime: int, connected: int) -> dict[str, object]:
        return {g.UPTIME: uptime * 100, g.FAST: self.fast(connected), g.SLOW: self.slow(connected), g.CONFIG: self.config(), g.STATS: self.stats()} | IDENTITY | AVAILABLE


IDENTITY = {"airmax.system.name": "bridge-a", "airmax.system.location": "mast", "airmax.system.contact": "admin", "airmax.system.objectid": ".1.3.6.1.4.1.10002.1", "airmax.system.descr": "Linux airOS"}
AVAILABLE = {"zabbix[host,snmp,available]": 1}


def reachable(loss: float = 0) -> dict[str, object]:
    return {g.PING: int(loss < 100), g.LOSS: loss, "icmppingsec": 0.002}


_d = Device()
DISCOVERY = {g.SLOW: _d.slow(1000), g.CONFIG: _d.config()}
PHASES = [(40, "rest"), (12, "slow"), (8, "rest"), (8, "unplugged"), (4, "rest"), (20, "saturated"), (12, "rest"), (35, "chain"), (35, "rest"), (18, "missing"), (5, "rest"), (18, "unread"), (8, "rest"),
          (18, "no table"), (8, "rest"), (18, "uncounted"), (8, "rest"), (18, "mute"), (8, "rest"), (6, "dead"), (8, "rest"), (20, "rain"), (20, "rest"), (18, "noise"), (18, "rest")]
LOSSES, ERRORS = range(45, 90), range(100, 165)  # these two last long and go on during the others
RAIN: list[int] = []  # start and end of the shower: no alert may open


def timeline(now: int) -> list[tuple]:
    minutes = [what for n, what in PHASES for _ in range(n)]
    start, out = now - (len(minutes) + 2) * MIN, []
    d, boot = Device(), start - 1000 * HOUR
    connected = boot

    def send(clock: int, values: dict) -> None:
        out.extend((clock, k, v) for k, v in values.items())

    for back in (820, 819, 760, 759, 700, 699):  # 4 to 5 weeks ago
        send(start - back * HOUR, reachable() | d.answers(start - back * HOUR - boot, start - back * HOUR - connected))
    for back in range(HOURS, 0, -1):  # hours before the minutes start
        clock = start - back * HOUR
        if back in (98, 96, 94):
            boot = connected = clock - 600
        if back in (50, 48, 46, 44):
            connected = clock - 300
        d.frequency = {64: 5500, 63: 5600}.get(back, 5180)
        d.eth = 2 if back in (90, 88, 86) else 1
        d.signal = -50 if 36 >= back > 28 else -40
        d.noise = -77 if 26 >= back > 18 else -87
        d.capacity = (CAPACITY, 160_000) if 16 >= back > 5 else (CAPACITY, CAPACITY)
        d.pass_minute()
        send(clock, reachable(100 if back in (70, 68, 66, 64) else 0) | d.answers(clock - boot, clock - connected))
    RAIN[:] = [start + minutes.index("rain") * MIN, start + (minutes.index("rain") + 25) * MIN]
    for i, what in enumerate(minutes):
        clock = start + i * MIN
        d.pass_minute(errors=60 if i in ERRORS and i % 5 == 0 else 0)
        d.eth, d.speed = 2 if what == "unplugged" else 1, 100_000_000 if what == "slow" else 1_000_000_000
        d.air = (700, 250) if what == "saturated" else (4, 3)
        d.chains = (54, 30) if what == "chain" else (54, 53)
        d.peers = list(PEERS)[:1] if what == "missing" else list(PEERS)
        d.signal, d.capacity = (-60, (CAPACITY // 3, CAPACITY // 3)) if what == "rain" else (-40, (CAPACITY, CAPACITY))
        d.noise = -46 if what == "noise" else -87
        values = reachable(100 if what == "dead" else 33.3 if i in LOSSES and i % 2 else 0)
        if what not in ("mute", "dead"):
            values |= d.answers(clock - boot, clock - connected)
        for key, when in ((g.FAST, "unread"), (g.CONFIG, "no table"), (g.STATS, "uncounted")):
            if what == when:
                values.pop(key)
        send(clock, values)
    return out


def live(second: int) -> list[tuple]:
    return []


# Walks without some of their columns, tables that are gone, answers that are not a walk
UNREADABLE = [(g.FAST, columns(_d.fast(1), f"{UBNT}.5.1.5")), (g.FAST, columns(_d.fast(1), f"{UBNT}.7.1")), (g.FAST, columns(_d.fast(1), f"{UBNT}.8")), (g.SLOW, columns(_d.slow(1), f"{RES}.1.1", f"{RES}.1.2")),
              (g.SLOW, columns(_d.slow(1), f"{RES}.1.2")), (g.SLOW, columns(_d.slow(1), f"{UBNT}.7.1.10")), (g.CONFIG, columns(_d.config(), f"{IF}.2", f"{IF}.8")), (g.CONFIG, columns(_d.config(), f"{IF}.2")),
              (g.CONFIG, columns(_d.config(), f"{IF}.8")), (g.STATS, columns(_d.stats(), f"{IF}.10"))]
UNREADABLE += [(key, bad) for key, oid in ((g.FAST, f"{UBNT}.5.1"), (g.SLOW, f"{RES}.1.1.0"), (g.CONFIG, IF), (g.STATS, IF)) for bad in (f".{oid} = {NONE}", "timeout", "")]


# --- The station end with another firmware: no number of stations, a single chain, no noise, capacity, air time, connection time, speed nor cached memory.
#     It is busy, loses packets, restarts, has lost 7 dB little by little in 4 weeks, and ends without one of its walks.
def bare_fast(signal: int) -> str:
    rows = [(f"{UBNT}.2.1.2.1.1", "INTEGER: 48"), (f"{UBNT}.5.1.5.1", f"INTEGER: {signal}"), (f"{UBNT}.8.3.0", "INTEGER: 9700")]
    return text(rows + [(f"{UBNT}.7.1.{c}.1.2.0.0.0.0.1", v) for c, v in ((2, 'STRING: ""'), (3, f"INTEGER: {signal}"), (10, "IpAddress: 192.0.2.1"))])


def bare_slow() -> str:
    return text([(f"{UBNT}.1.1.4.1", "INTEGER: 5180"), (f"{UBNT}.7.1.2.1.2.0.0.0.0.1", 'STRING: ""'), (f"{UBNT}.7.1.10.1.2.0.0.0.0.1", "IpAddress: 192.0.2.1"),
                 (f"{RES}.1.1.0", "Gauge32: 61960"), (f"{RES}.1.2.0", "Gauge32: 2000"), (f"{RES}.4.2.1.3.1", "Gauge32: 300")])


def bare_config() -> str:
    return text([(f"{IF}.{c}.{i}", v) for i in (2, 7) for c, v in ((2, f'STRING: "{NAMES[i]}"'), (3, "INTEGER: 6"), (7, "INTEGER: 1"), (8, "INTEGER: 1"))])


def bare_discovery() -> dict[str, str]:
    return {g.SLOW: bare_slow(), g.CONFIG: bare_config()}


BARE_OPEN = {"Signal is weaker than usual", "Packets are lost again and again", "Radio values are no longer read", "High CPU utilization"}

BARE_CLOSED = {"Contact is lost"}  # three cuts, then a restart, which is a fourth one for the ping only


def bare_timeline(now: int) -> list[tuple]:
    total, restart = 100, 50
    start = now - total * MIN
    clocks = [start - h * HOUR for h in (820, 819, 700, 120, 119, 80, 50, *range(9, 0, -1))] + [start + i * MIN for i in range(total)]
    out = []
    for n, clock in enumerate(clocks):
        i = (clock - start) // MIN
        since = clock - (start - 2000 * HOUR) if i < restart else (i - restart) * MIN + 60
        if i in (10, 20, 30, 48, 49):
            out += [(clock, k, v) for k, v in reachable(100).items()]
            continue
        values = reachable(33.3 if i % 2 else 0) | AVAILABLE | {
            g.UPTIME: since * 100, g.FAST: bare_fast(-40 if i < -600 * MIN else -47), g.CONFIG: bare_config(), "airmax.system.name": "bridge-b",
            g.STATS: text([(f"{IF}.{c}.{p}", f"Counter32: {(n if i < restart else i - restart) * 300_000}") for c in (10, 16) for p in (2, 7)])}
        if i < total - 20:
            values[g.SLOW] = bare_slow()
        out += [(clock, k, v) for k, v in values.items()]
    return out


# --- Both ends of one bridge, a reading every 30 seconds: (near end, far end) at each clock. The link is cut for 10 minutes.
def bridge_timeline(now: int) -> list[tuple[int, dict, dict]]:
    out, near, far, total, cut = [], Device(), Device(), 80, range(30, 50)
    for i in range(total):
        clock = now - (total - i) * 30
        near.peers = [] if i in cut else list(PEERS)[:1]
        far.peers = list(PEERS)[:1]
        lost = i in cut
        out.append((clock, reachable() | near.answers(10**6 + i * 30, (i - cut.stop) * 30 if i >= cut.stop else 10**5 + i * 30),
                    reachable(100 if lost else 0) | ({} if lost else far.answers(10**6 + i * 30, 10**5 + i * 30))))
    return out
