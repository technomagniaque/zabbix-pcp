"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT

A simulated router answers the SNMP walks. Nine normal days feed the trends, then every fault comes on its own interface, sensor or
module and goes away, then more than one day passes so that the alerts that look 24 hours back close too.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MACROS = {"{$MIKROTIK.SILENT.TIME}": "150s", '{$MIKROTIK.IF.CRITICAL:"ether2"}': "1", '{$MIKROTIK.IF.TUNNEL:"wg-site"}': "1",
          "{$MIKROTIK.DHCP.LEASES.MAX}": "20"}
MAX_PROBLEMS: dict[str, int] = {}
LIVE_SECONDS = 330
MIN, HOUR, DAY = 60, 3600, 86400
PRELUDE, FAULTS, AFTER = 75, 75, 75  # minutes
MT, IF, IFX, STO = "1.3.6.1.4.1.14988.1.1", g.O_IF, g.O_IFX, "1.3.6.1.2.1.25.2.3.1"

PORTS = {2: "ether2", 3: "ether3", 4: "ether4", 5: "ether5", 6: "ether6", 7: "ether7", 8: "ether8", 9: "ether9",
         21: "pppoe-out1", 22: "pppoe-out2", 23: "pppoe-out3", 24: "wg-site"}
MODULES = (31, 32, 33, 34, 35, 36)


class Router:
    """Counters go up with time; ``minute`` counts from the first fault and is None on a normal day."""

    def __init__(self) -> None:
        self.count = {(p, c): 10 ** 9 for p in PORTS for c in ("rx", "tx", "rxe", "txd", "bc")}
        self.last = None

    def walks(self, clock: int, minute: int | None, ramp: float, uptime: int | None) -> dict[str, str]:
        f = -1 if minute is None else minute
        on = 5 <= f < 50
        odd = on and f % 2 == 1
        dt = clock - self.last if self.last else 0
        self.last = clock
        rate = {(p, c): (125000 if c in ("rx", "tx") else 0) for p in PORTS for c in ("rx", "tx", "rxe", "txd", "bc")}
        rate |= {(p, "bc"): 2 for p in PORTS}
        if on:
            rate |= {(22, "rx"): 0, (24, "rx"): 0, (4, "rx"): 120e6, (6, "rxe"): 10, (7, "rxe"): 1 / 30, (8, "txd"): 1000, (9, "bc"): 5000}
        for k, v in rate.items():
            self.count[k] += round(v * dt)
        state = {p: 1 for p in PORTS}
        if on:
            state |= {2: 2, 21: 2, 5: 2 if odd else 1, 23: 2 if odd and f < 15 else 1}
        cores = [100 if 5 <= f < 30 else 5] * 4
        fast, watch, system, services = [], [], [], []

        def put(out: list, oid: str, value) -> None:
            out.append(f'.{oid} = STRING: "{value}"' if isinstance(value, str) else f".{oid} = INTEGER: {value}")

        for p, name in PORTS.items():
            for out in (fast, watch):
                put(out, f"{IFX}.6.{p}", self.count[p, "rx"])
                put(out, f"{IFX}.10.{p}", self.count[p, "tx"])
                put(out, f"{IF}.14.{p}", self.count[p, "rxe"])
                put(out, f"{IF}.20.{p}", 0)
                put(out, f"{IF}.13.{p}", 0)
                put(out, f"{IF}.19.{p}", self.count[p, "txd"])
            put(fast, f"{IF}.8.{p}", state[p])
            put(fast, f"{IFX}.7.{p}", 1)
            put(fast, f"{IFX}.11.{p}", 1)
            put(watch, f"{IFX}.9.{p}", self.count[p, "bc"])
            put(watch, f"{IF}.7.{p}", 1)
            put(system, f"{IFX}.1.{p}", name)
            put(system, f"{IF}.2.{p}", name)
            put(system, f"{IF}.7.{p}", 1)
            put(system, f"{IFX}.15.{p}", 0 if p > 20 else 100 if p == 3 and on else 1000)
        for n, load in enumerate(cores, 1):
            for out in (fast, watch):
                put(out, f"{g.O_CPU}.{n}", load)
        connections = 10000 if 5 <= f < 20 else 900000 if 20 <= f < 40 else 1000
        for n, value in ((1, connections), (2, connections), (3, 0)):
            put(fast, f"{MT}.22.{n}.0", value)
        put(fast, f"{MT}.6.1.0", 19 if 5 <= f < 15 else 0 if 20 <= f < 40 else 10)

        if uptime is not None:
            put(system, "1.3.6.1.2.1.1.3.0", uptime * 100)
        put(system, f"{MT}.4.4.0", "7.24.7" if f >= 5 else "7.24.6")
        put(system, f"{MT}.7.3.0", "SERIAL2" if f >= 5 else "SERIAL1")
        for n, descr, kind in ((1, "main memory", "1.3.6.1.2.1.25.2.1.2"), (2, "system disk", "1.3.6.1.2.1.25.2.1.4"), (3, "disk: usb", "1.3.6.1.2.1.25.2.1.4")):
            if n == 3 and on:
                continue
            put(system, f"{STO}.3.{n}", descr)
            system.append(f".{STO}.2.{n} = OID: .{kind}")
            for column, value in ((4, 1024), (5, 1000), (6, 300)):
                put(system, f"{STO}.{column}.{n}", value)
        sensors = ((17, "cpu-temperature", 1, 42, 58), (41, "fan1-speed", 2, 3000, 0), (42, "fan2-speed", 2, 3000, 1500),
                   (43, "psu1-voltage", 3, 240, 0), (44, "psu2-voltage", 3, 240, 200), (45, "psu1-state", 6, 0, 1))
        for n, name, unit, good, bad in sensors:
            put(system, f"{MT}.3.100.1.2.{n}", name)
            put(system, f"{MT}.3.100.1.3.{n}", bad if on else good)
            put(system, f"{MT}.3.100.1.4.{n}", unit)
        put(system, f"{MT}.15.1.1.2.2", "ether2")
        for column, value in ((3, 10 if on else 3), (4, 240), (5, 100), (6, 24)):
            put(system, f"{MT}.15.1.1.{column}.2", value)
        for n in MODULES:
            row = {2: f"sfp{n}", 3: 0, 4: 0, 6: 40, 7: 3300, 9: -2000, 10: -5000, 11: "ACME", 12: f"M{n}", 13: 1}
            if on:
                row |= {31: {10: -9000}, 32: {9: -7000}, 33: {10: 4000}, 34: {6: 90}, 35: {7: 3900}, 36: {13: 0}}[n]
            for column, value in row.items():
                put(system, f"{MT}.19.1.1.{column}.{n}", value)
        put(system, f"{MT}.17.1.1.2.1", "part0")
        for column, value in ((3, 1024), (4, "7.24.6"), (6, 1)):
            put(system, f"{MT}.17.1.1.{column}.1", value)

        put(services, f"{MT}.20.1.0", 0 if on else 1)
        put(services, f"{MT}.23.1.1.2.1", "pool")
        for column, value in ((3, 100), (4, 100 if on else 50), (5, 0 if on else 50)):
            put(services, f"{MT}.23.1.1.{column}.1", value)
        for n in (1, 2):
            put(services, f"{MT}.26.1.1.2.{n}", f"probe{n}")
            put(services, f"{MT}.26.1.1.3.{n}", f"192.0.2.{n}")
            put(services, f"{MT}.26.1.1.5.{n}", 1 if n == 1 and odd and f < 20 else 2)
            put(services, f"{MT}.26.1.1.13.{n}", 500000 if n == 2 and on else 20000)
        put(services, f"{MT}.25.1.1.2.1", "vrrp1")
        put(services, f"{MT}.25.1.1.4.1", 100)
        put(services, f"{MT}.25.1.1.5.1", 2 if odd and f < 15 else 1)
        for column, value in ((2, -70), (3, -10), (4, -120 if on else -90), (7, 10)):
            put(services, f"{MT}.16.1.1.{column}.1", value)
        for column, value in ((2, "wifi1"), (3, "net"), (5, "5180")):
            put(services, f"{MT}.21.5.1.{column}.1", value)
        for column, value in ((3, "net"), (6, -60), (8, "5GHz"), (9, 100), (10, 100)):
            put(services, f"{MT}.21.4.1.{column}.1", value)
        put(services, f"{MT}.11.1.1.2.1", "192.0.2.9")
        for column, value in ((4, "7.24.6"), (5, "MikroTik"), (6, "neighbor")):
            put(services, f"{MT}.11.1.1.{column}.1", value)
        put(services, f"{MT}.2.1.1.2.1", "queue1")
        for column in (8, 9, 14, 15):
            put(services, f"{MT}.2.1.1.{column}.1", 1)
        stats = [f'.{MT}.14.1.1.2.2 = STRING: "ether2"', f".{MT}.14.1.1.33.2 = INTEGER: 0", f".{MT}.14.1.1.41.2 = INTEGER: 0"]
        out = {g.FAST: fast, g.WATCH: watch, g.SYSTEM: system, g.SERVICES: services, "mikrotik.ifstats.get": stats}
        values = {k: "\n".join(v) for k, v in out.items()}
        for n in (1, 2, 3):
            values[f"mikrotik.storage.util[{n}]"] = str(round(ramp, 3) if n == 2 and f < 5 else 30)
        values["mikrotik.ippool.util[1]"] = "100" if on else "50"
        values["icmppingloss"] = "40" if odd else "0"
        return values


DISCOVERY = {k: v for k, v in Router().walks(0, None, 30, None).items() if k.endswith(".get")}


def timeline(now: int) -> list[tuple]:
    out: list[tuple] = []
    router = Router()
    end_faults = now - 30 * HOUR
    fault = end_faults - FAULTS * MIN
    start = fault - PRELUDE * MIN
    first = start - 9 * DAY

    def step(clock: int, minute: int | None = None, uptime: int | None = None) -> None:
        ramp = 30 + 50 * (clock - first) / (fault - first)
        out.extend((clock, k, v) for k, v in router.walks(clock, minute, ramp, uptime).items())

    for hour in range(9 * 24):
        step(first + hour * HOUR)
    for i in range(PRELUDE + FAULTS + AFTER):
        clock, minute = start + i * MIN, i - PRELUDE
        boot = max([first] + [fault + b * MIN for b in (52, 60, 68) if clock >= fault + b * MIN])
        # The first walks come without the uptime: the items of one walk are not stored in a fixed order.
        step(clock, minute, clock - boot + 30 if i > 3 else None)
    for hour in range(1, 28):
        step(start + (PRELUDE + FAULTS + AFTER) * MIN + hour * HOUR, 10 ** 6)
    for i in range(12):
        clock = now - (12 - i) * MIN
        step(clock, 10 ** 6, clock - fault - 68 * MIN if i > 3 else None)
    return out


def live(second: int) -> list[tuple]:
    """Ping and SNMP answer; SNMP stops for 4 minutes; both answer."""
    global router
    if second == 0:
        router = Router()
    walks = router.walks(second + 1, 10 ** 6, 30, 10 ** 5 + second if second >= 10 else None)
    # The ping starts after the uptime, and the walks without the uptime come first (see timeline).
    out = [(k, v) for k, v in walks.items() if k in (g.SYSTEM, g.FAST)]
    if 40 <= second < 270:
        out = [(k, "\n".join(line for line in v.split("\n") if not line.startswith(".1.3.6.1.2.1.1.3.0 "))) for k, v in out]
    return out + ([("icmpping", 1)] if second >= 20 else [])
