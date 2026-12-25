"""Scenarios of the added alerts, played by run_live.py. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

# Only the windows that detect silence are shortened: the history is pushed far faster than real time.
MACROS = {"{$IDRAC6.SILENT.TIME}": "150s", "{$IDRAC6.STATUS.NODATA}": "5m", "{$IDRAC6.TRAP.KEEP}": "6m",
          "{$IDRAC6.STATUS.CHANGES.MAX}": "5"}  # the phases of live() change the status too
DISCOVERY: dict[str, str] = {}
MAX_PROBLEMS: dict[str, int] = {"Dell iDRAC6: Controller has been restarted": 3}
LIVE_SECONDS = 800
MIN, HOUR, DAY = 60, 3600, 86400
AVAILABLE = "zabbix[host,snmp,available]"
# {clock: [(alert, expected state)]}, checked by run_live.py right after the values of that clock.
EXPECT: dict[int, list[tuple[str, int]]] = {}


def trap(number: int, oid: str | None = None) -> str:
    """Text written by zabbix_trap_receiver.pl, without the address line."""
    return ("PDU INFO:\n  notificationtype               TRAP\n  version                        0\nVARBINDS:\n"
            "  DISMAN-EVENT-MIB::sysUpTimeInstance type=67 value=Timeticks: (3183) 0:00:31.83\n"
            f"  SNMPv2-MIB::snmpTrapOID.0      type=6  value=OID: {oid or f'SNMPv2-SMI::enterprises.3183.1.1.0.{number}'}\n"
            '  SNMPv2-SMI::enterprises.3183.1.1.1 type=4  value=Hex-STRING: 44 45 4C 4C 38 00 10 58\n'
            "  SNMPv2-MIB::snmpTrapEnterprise.0 type=6  value=OID: SNMPv2-SMI::enterprises.3183.1.1\n")


def timeline(now: int) -> list[tuple]:
    out: list[tuple] = []
    t = now - 8 * DAY
    boot = t - 40 * DAY

    def put(key: str, value, step: int = 0) -> None:
        nonlocal t
        t += step
        out.append((t, key, value))

    def alive() -> None:
        put(g.UPTIME, t - boot)

    def health(value: int, step: int = MIN) -> None:
        put(g.STATUS, value, step)
        alive()

    def expect(name: str, state: int) -> None:
        EXPECT.setdefault(t, []).append((g.P + name, state))

    # Start: identity, refused requests
    put(g.SERIAL, "ABC1234")
    put(g.URL, "https://192.0.2.10:443")
    put(g.SHORT, "iDRAC6")
    put(AVAILABLE, 1)
    put(g.BADCOMM, 100)
    health(3)
    put(g.SERIAL, "", HOUR)
    put(g.SHORT, "DRAC5")
    put(g.URL, "https://192.0.2.120:443")
    put(g.BADCOMM, 104)
    expect("SNMP requests are refused (wrong community)", 0)
    put(g.BADCOMM, 111, 5 * MIN)
    expect("SNMP requests are refused (wrong community)", 1)
    put(g.SERIAL, "ABC1234", HOUR)
    put(g.SHORT, "iDRAC6")
    put(g.URL, "https://192.0.2.120:443")
    t += 13 * HOUR  # heartbeat of the address
    put(g.URL, "https://192.0.2.120:443")
    # The counter starts again from 0 with the iDRAC6: this is not an increase.
    put(g.BADCOMM, 2, HOUR)
    put(g.BADCOMM, 2, 5 * MIN)
    expect("SNMP requests are refused (wrong community)", 0)

    # Unknown health: not while the iDRAC6 starts, even when the status is read before the new uptime
    t += DAY
    boot = t
    put(g.STATUS, 2, MIN)
    t += 1
    alive()
    expect("Health status is unknown", 0)
    expect("Controller has been restarted", 1)
    health(2, 15 * MIN)
    expect("Health status is unknown", 1)
    expect("Controller has been restarted", 0)
    health(3)

    # Critical state: 5 minutes, then for good
    t += DAY
    health(3)
    health(5)
    t += 5 * MIN
    alive()
    health(3)
    expect("System has been in critical state for {$IDRAC6.CRITICAL.TIME}", 0)
    health(5, HOUR)
    t += 11 * MIN
    alive()
    expect("System has been in critical state for {$IDRAC6.CRITICAL.TIME}", 1)
    expect("Health status changes again and again (>={$IDRAC6.STATUS.CHANGES.MAX} times in 24h)", 0)
    health(3)
    expect("System has been in critical state for {$IDRAC6.CRITICAL.TIME}", 0)
    health(5)
    expect("System has been in critical state for {$IDRAC6.CRITICAL.TIME}", 0)  # not the same critical state
    health(3)
    expect("Health status changes again and again (>={$IDRAC6.STATUS.CHANGES.MAX} times in 24h)", 1)

    # Warning, critical, then one value closes both. The warning waits for the critical state: it closes at the next reading, the same value.
    t += DAY + HOUR
    health(3)
    health(4)
    expect("System status is in warning state", 1)
    health(5)
    expect("System status is in critical state", 1)
    health(3)
    expect("System status is in critical state", 0)
    health(3)
    expect("System status is in warning state", 0)

    # Restarts: one more, then a third one within a day of the second
    t += DAY + HOUR
    alive()
    for n in range(3):
        boot = t = t + HOUR
        t += 30
        alive()
        expect("Controller has been restarted", int(n < 2))
        t += 20 * MIN
        alive()
    expect("Controller keeps restarting (>={$IDRAC6.RESTART.COUNT.MAX} times in 24h)", 1)
    t += DAY
    alive()
    t += MIN
    alive()

    # Traps: each level of each family, then the event that clears it. From here run_live.py sends each value with the real time,
    # because an event only opens its alert when it is recent.
    t = now + 1
    put(AVAILABLE, 1)
    health(3, 0)
    first = {}
    for number, (family, level, _) in g.PET.items():
        first.setdefault((family, level), number)
    for family, (_, alerts, _) in g.FAMILIES.items():
        for level in sorted(alerts, reverse=True):  # warning, then critical
            name = alerts[level][0]
            put(g.TRAPS, trap(first[family, level]), 1)
            expect(name, 1)
            if family == "psu" and level == g.C:
                # One supply is back, but the server is not healthy yet: the alert stays.
                health(5, 1)
                put(g.TRAPS, trap(first[family, g.OK]), 1)
                expect(name, 1)
                health(3, 1)
                expect(name, 0)
            elif (family, g.OK) in first:
                put(g.TRAPS, trap(first[family, g.OK]), 1)
                expect(name, 0)
    put(g.TRAPS, trap(999999), 1)
    expect("Platform event is not known by this template", 1)
    put(g.TRAPS, trap(1001), 1)
    put(g.TRAPS, "PDU INFO:\nVARBINDS:\n  SNMPv2-MIB::snmpTrapOID.0 type=6 value=OID: SNMPv2-MIB::coldStart", 1)
    expect("Platform event is not known by this template", 0)

    alive()
    return out


START = 10 ** 8


def live(second: int) -> list[tuple]:
    """Both answer; the health stops for 6 minutes; both answer; everything stops for 5 minutes; both answer."""
    up, status = (g.UPTIME, START + second), (g.STATUS, 4 if 390 <= second < 740 else 3)
    if second < 30 or 390 <= second < 420 or second >= 740:
        return [up, status]
    return [up] if second < 390 else []
