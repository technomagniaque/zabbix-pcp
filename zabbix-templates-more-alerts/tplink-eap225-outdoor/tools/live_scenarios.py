"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated access point answers the SNMP walks, with the interface table of a real one. First the number of clients at the same hour of the last
3 weeks, then four days of one reading per hour, then one reading per minute: the faults come one after the other.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MACROS: dict[str, str] = {}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 0
MIN, HOUR, HOURS = 60, 3600, 104
IF = "1.3.6.1.2.1.2.2.1"
NONE = "No Such Object available on this agent at this OID"
NAMES = {1: "lo", 2: "eth0", 3: "sit0", 4: "br0", 5: "wifi0", 6: "wifi1", 7: "ath0", 8: "ath10"}
TYPES = {1: 24, 2: 6, 3: 131, 4: 6, 5: 1, 6: 1, 7: 6, 8: 6}
ETH, RADIOS = 2, (5, 6, 7, 8)
SCALARS = ("4.3", "4.4", "4.8", "4.10", "6.10", "6.11", "6.12", "7.1", "7.3", "7.4")


def text(rows: list[tuple[str, str]]) -> str:
    return "\n".join(f".{oid} = {value}" for oid, value in rows)


class AccessPoint:
    def __init__(self) -> None:
        self.state: dict[int, int | None] = {i: 2 if i == 3 else 1 for i in NAMES}  # None: the interface left the table
        self.speed: dict[int, int] = {i: 0 for i in NAMES} | {1: 10_000_000, ETH: 1_000_000_000}
        self.moved = {i: 20 for i in NAMES}
        self.count = {(c, i): 1000 for c in (10, 11, 12, 13, 14, 16, 17, 18, 19, 20) for i in NAMES}
        self.scalars, self.clients = 1000, 10

    def pass_minute(self, octets: int = 1_000_000, broadcast: int = 300, errors: int = 0) -> None:
        for i in NAMES:
            for c, step in ((10, octets), (16, octets // 2), (11, 600), (17, 600), (12, broadcast), (18, 60)):
                self.count[c, i] += step if i == ETH or c not in (10, 16) else 1000
        self.count[14, ETH] += errors
        self.scalars += 60

    def present(self) -> list[int]:
        return [i for i, state in self.state.items() if state is not None]

    def config(self) -> str:
        columns = [(2, lambda i: f'STRING: "{NAMES[i]}"'), (3, lambda i: f"INTEGER: {TYPES[i]}"), (4, lambda i: "INTEGER: 1500"), (5, lambda i: f"Gauge32: {self.speed[i]}"),
                   (6, lambda i: "STRING: 2:0:0:0:0:1" if i not in (1, 3) else "STRING: "), (7, lambda i: f"INTEGER: {2 if i == 3 else 1}"), (8, lambda i: f"INTEGER: {self.state[i]}")]
        return text([(f"{IF}.{c}.{i}", value(i)) for c, value in columns for i in self.present()])

    def stats(self) -> str:
        return text([(f"{IF}.{c}.{i}", f"Counter32: {v}") for (c, i), v in self.count.items() if i in self.present()])

    def changes(self) -> str:
        return text([(f"{IF}.{c}.{i}", v) for c in (2, 9) for i in self.present() for v in [f'STRING: "{NAMES[i]}"' if c == 2 else str(self.moved[i] * 100)]])

    def protocols(self) -> str:
        return text([(f"1.3.6.1.2.1.{oid}.0", f"Counter32: {self.scalars}") for oid in SCALARS] + [("1.3.6.1.2.1.6.9.0", "Gauge32: 0")])

    def answers(self, uptime: int) -> dict[str, object]:
        return {g.UPTIME: uptime * 100, g.CLIENTS: self.clients, g.CONFIG: self.config(), g.STATS: self.stats(), g.CHANGE_GET: self.changes(), g.PROTO: self.protocols(),
                "eap.wifi.extra.count": 0, "eap.snmp.engine_time": uptime, "eap.snmp.engine_boots": 1}


IDENTITY = {"eap.system.name": "accesspoint", "eap.system.location": "garden", "eap.system.contact": "admin", "eap.system.objectid": ".1.3.6.1.4.1.11863.3.2.10",
            "eap.system.descr": "Linux EAP225-Outdoor 3.3.8 mips"}
AVAILABLE = {"zabbix[host,snmp,available]": 1}


def reachable(loss: float = 0) -> dict[str, object]:
    return {g.PING: int(loss < 100), g.LOSS: loss, "icmppingsec": 0.002}


_ap = AccessPoint()
DISCOVERY = {g.CONFIG: _ap.config()}
PHASES = [(40, "rest"), (12, "slow"), (8, "rest"), (20, "saturated"), (12, "rest"), (7, "flood"), (8, "rest"), (17, "one off"), (5, "rest"), (7, "off"), (3, "rest"), (8, "flap"), (3, "rest"),
          (17, "many"), (35, "rest"), (8, "left"), (37, "few"), (63, "nobody"), (5, "few"), (18, "unread"), (8, "few"), (18, "uncounted"), (8, "few"), (18, "mute"), (8, "few")]
CROWD = {"many": 60, "left": 0, "few": 2, "nobody": 0, "unread": 2, "uncounted": 2, "off": 0}
LOSSES, ERRORS = range(45, 90), range(150, 215)  # these two last long and go on during the others


def timeline(now: int) -> list[tuple]:
    minutes = [what for n, what in PHASES for _ in range(n)]
    start = now - (len(minutes) + 2) * MIN
    ap, out, boot = AccessPoint(), [], start - (HOURS + 100) * HOUR

    def send(clock: int, values: dict) -> None:
        out.extend((clock, k, v) for k, v in values.items())

    empty = start + minutes.index("nobody") * MIN + HOUR
    for week in (3, 2, 1):  # somebody was always there at this hour
        for half in range(-6, 5):
            send(empty - week * 168 * HOUR + half * 1800, {g.CLIENTS: 3})
    for back in range(HOURS, 0, -1):  # hours before the minutes start
        clock = start - back * HOUR
        if back in (98, 96, 94):
            boot = clock - 600
        if 40 >= back > 32:
            ap.moved[ETH] = clock - boot - 30
        ap.pass_minute()
        send(clock, reachable(100 if back in (70, 68, 66, 64) else 0) | AVAILABLE | IDENTITY | ap.answers(clock - boot))
    for i, what in enumerate(minutes):
        clock = start + i * MIN
        ap.pass_minute(octets=7_200_000_000 if what == "saturated" else 1_000_000, broadcast=120_000 if what == "flood" else 300, errors=60 if i in ERRORS and i % 5 == 0 else 0)
        ap.speed[ETH] = 100_000_000 if what == "slow" else 1_000_000_000
        ap.clients = CROWD.get(what, 10)
        half = what == "one off" or (what == "flap" and i % 2)
        for n in RADIOS:
            ap.state[n] = 2 if what == "off" or (half and n == 6) else None if half and n == 8 else 1
        values = reachable(33.3 if i in LOSSES and i % 2 else 0)
        if what != "mute":
            values |= AVAILABLE | ap.answers(clock - boot)
        for key, when in ((g.CONFIG, "unread"), (g.STATS, "uncounted")):
            if what == when:
                values.pop(key)
        send(clock, values)
    return out


def live(second: int) -> list[tuple]:
    return []


def _columns(walk: str, *keep: int) -> str:
    return "\n".join(line for line in walk.split("\n") if any(line.startswith(f".{IF}.{k}.") for k in keep))


# Walks without some of their columns, a table that is gone, answers that are not a walk
UNREADABLE = [(g.CONFIG, _columns(_ap.config(), 2, 8)), (g.CONFIG, _columns(_ap.config(), 2, 3, 7)), (g.CONFIG, _columns(_ap.config(), 8)), (g.STATS, _columns(_ap.stats(), 10, 11))]
UNREADABLE += [(g.CHANGE_GET, _columns(_ap.changes(), 2)), (g.CHANGE_GET, _columns(_ap.changes(), 9))]
UNREADABLE += [(key, bad) for key, oid in ((g.CONFIG, IF), (g.STATS, IF), (g.CHANGE_GET, IF), (g.PROTO, "1.3.6.1.2.1.4.3.0")) for bad in (f".{oid} = {NONE}", "timeout", "")]


# --- Another firmware: no number of clients, no ifSpeed, no ifLastChange, no error counter, a single band. It is flooded, loses packets, loses its Wi-Fi, and restarts.
def bare_config(state: int) -> str:
    return text([(f"{IF}.{c}.{i}", v) for i in (ETH, 5, 7) for c, v in ((2, f'STRING: "{NAMES[i]}"'), (3, "INTEGER: 6"), (7, "INTEGER: 1"), (8, f"INTEGER: {1 if i == ETH else state}"))])


def bare_discovery() -> dict[str, str]:
    return {g.CONFIG: bare_config(1)}


BARE_MACROS: dict[str, str] = {}
BARE_OPEN = {"TP-Link EAP225: Wired link eth0: Flood of broadcast frames", "TP-Link EAP225: Wi-Fi is off, no radio is in service", "TP-Link EAP225: Packets are lost again and again"}

BARE_CLOSED = {"Contact is lost"}  # three cuts, then a restart, which is a fourth one for the ping only


def bare_timeline(now: int) -> list[tuple]:
    out, total, restart = [], 100, 50
    for i in range(total):
        clock = now - (total - i) * MIN
        since = i + 1000 if i < restart else i - restart
        if i in (10, 20, 30, 48, 49):
            out += [(clock, k, v) for k, v in reachable(100).items()]
            continue
        out += [(clock, k, v) for k, v in (reachable(33.3 if i % 2 else 0) | AVAILABLE | {
            g.UPTIME: (since * MIN + 60) * 100, g.CONFIG: bare_config(1 if i < total - 10 else 2), g.CHANGE_GET: _columns(bare_config(1), 2),
            g.STATS: text([(f"{IF}.{c}.{n}", f"Counter32: {since * 300_000}") for c in (10, 12, 16) for n in (ETH, 5, 7)]), g.PROTO: "",
            "eap.system.name": "accesspoint"}).items()]
    return out
