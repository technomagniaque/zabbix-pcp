"""Scenarios of the added alerts, played by ../../tools/live_test.py. SPDX-License-Identifier: MIT"""
from __future__ import annotations

import copy
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

CONFIG = 'nut.exporter.config["{$NUT.SERVERS}","{$NUT.USERNAME}","{$NUT.PASSWORD}"]'
# The values are pushed far faster than real time and one per hour at first: only the windows that detect silence are longer.
MACROS = {"{$NUT.NODATA.TIME}": "3h", "{$NUT.EXPORTER.STALE.TIME}": "3h", "{$NUT.LLD.HEARTBEAT}": "30d"}
LIVE_SECONDS = 120  # time to process everything
MAX_PROBLEMS: dict[str, int] = {}
MIN, HOUR, DAY = 60, 3600, 86400
S1, S2, S3 = "192.0.2.1", "192.0.2.2", "192.0.2.3"

UPS = {"device.type": "ups", "device.mfr": "ACME", "device.model": "Line 900", "device.serial": "SN1", "driver.name": "usbhid-ups", "ups.status": "OL",
       "battery.charge": "100", "battery.runtime": "1600", "battery.voltage": "27.0", "battery.voltage.nominal": "24", "battery.temperature": "25",
       "battery.date": "2025/06/01", "input.voltage": "120", "input.voltage.nominal": "120", "output.voltage": "120", "ups.load": "40",
       "ups.realpower.nominal": "540", "ups.test.result": "Done and passed", "ups.timer.shutdown": "-60", "ups.alarm": "", "upsd.clients": "1"}
PSU = {"device.type": "psu", "device.serial": "P1", "driver.name": "nut-ipmipsu", "ups.status": "OL", "input.voltage": "120", "input.current": "1.0"}
PDU = {"device.type": "pdu", "device.serial": "B1", "driver.name": "nut-ipmi", "ups.status": "OL", "ups.realpower": "230", "input.voltage": "120",
       "experimental.chassis.power": "on", "experimental.sel.entries": "10", "experimental.sel.last.1": "Memory | Correctable ECC | Asserted",
       "experimental.redundancy.psu": "Fully Redundant",
       **{f"experimental.psu.{n}.{k}": v for n in (1, 2) for k, v in
          {"voltage": "120", "current": "1", "power": "120", "present": "yes", "state": "ok", "status": "Presence detected"}.items()},
       "experimental.fan.1.speed": "2520", "experimental.fan.1.speed.low.critical": "600", "experimental.fan.1.state": "ok",
       "experimental.ipmi.sensor.inlet.value": "23", "experimental.ipmi.sensor.inlet.unit": "degrees C", "experimental.ipmi.sensor.inlet.state": "ok"}
# One UPS per family of scenarios: mains, battery, output, trust; "bare" publishes almost nothing.
BASE = {f"mains@{S1}": UPS, f"battery@{S1}": UPS, f"output@{S1}": UPS, f"trust@{S2}": UPS, f"psu1@{S1}": PSU, f"server@{S1}": PDU,
        f"bare@{S2}": {"device.type": "ups", "device.serial": "SN9", "ups.status": "OL"}, f"gone@{S3}": UPS}


def document(now: float, changes: dict[str, dict] | None = None, *, seq: int | None = None, lost: tuple[str, ...] = (), down: tuple[str, ...] = (),
             missing: tuple[str, ...] = ()) -> str:
    """Document of the exporter; ``changes`` = {device: {variable: value}}, None removes a variable."""
    devices = {}
    for i, (did, base) in enumerate(BASE.items()):
        if did in missing:
            continue
        name, server = did.split("@")
        values = {k: v for k, v in (copy.deepcopy(base) | (changes or {}).get(did, {})).items() if v is not None}
        up = server not in down
        ok = up and did not in lost
        devices[did] = {"name": name, "server": server, "description": "", "available": int(ok), "server_connected": int(up),
                        "error": "" if ok else "DATA-STALE" if up else "NUT server unreachable", "vars": values if ok else {},
                        "known_vars": sorted(values), "type": base["device.type"]}
    servers = {s: {"address": s, "port": 3493, "connected": int(s not in down), "error": "" if s not in down else "refused", "version": "upsd 2.8.1",
                   "protocol": "1.3", "response_time": 0.01, "devices": sum(d["server"] == s for d in devices.values())} for s in (S1, S2, S3)}
    return json.dumps({"exporter": {"name": "zabbix-nut-exporter", "version": "1.1.0", "seq": seq if seq is not None else int(now) - 1700000000,
                                    "interval": 1.0, "timestamp": now}, "servers": servers, "devices": devices})


DISCOVERY = {g.MASTER: document(time.time())}


def date(clock: float) -> str:
    return datetime.fromtimestamp(clock, timezone.utc).strftime("%Y/%m/%d")


def alive(c: int) -> dict[str, dict]:
    """Small normal movements of a real UPS."""
    volts = str(119 + (c // 30) % 3)
    out = {d: {"input.voltage": volts, "output.voltage": volts} for d, b in BASE.items() if b is UPS}
    for d in out:
        out[d]["battery.date"] = date(c - 300 * DAY)
    return out


def timeline(now: int) -> list[tuple]:
    """66 days, one value per hour (runtime over a month, self-test, recharge); six hours in detail; then a quiet day."""
    v: list[tuple] = []
    start = now - 32 * HOUR
    start -= start % HOUR
    midnight = start - start % DAY
    mains, battery, output, trust, psu, server = (f"mains@{S1}", f"battery@{S1}", f"output@{S1}", f"trust@{S2}", f"psu1@{S1}", f"server@{S1}")

    def put(c: int, ch: dict, **kw) -> None:
        v.append((c, g.MASTER, document(c, ch, **kw)))

    for c in range(midnight - 66 * DAY, start, HOUR):
        day = (c - midnight) / DAY
        ch = alive(c)
        ch[battery]["battery.runtime"] = "1000" if -4 <= day < -3 else str(1600 + c // HOUR % 7)  # one bad day out of 66
        if -12 <= day < -4:
            ch[battery]["ups.test.result"] = "No test initiated"
        if -8 <= day < -6:
            ch[battery]["battery.charge"] = "70"
        put(c, ch)

    for c in range(start, start + 6 * HOUR, 30):
        t = (c - start) / MIN
        ch = alive(c)

        def during(a: float, b: float) -> bool:
            return a <= t < b

        # --- mains: three power failures, the second one with a battery that collapses
        if during(5, 5.5) or during(20, 30) or during(40, 40.5):
            ch[mains] |= {"ups.status": "OB DISCHRG", "input.voltage": "0"}
        if during(20, 30):
            ch[mains] |= {"battery.runtime": str(int(max(1600 - (t - 20) * 260, 620))), "battery.charge": "80"}
        if during(110, 175):
            ch[mains]["ups.status"] = "OL BOOST"
        # --- battery
        if during(10, 80):
            ch[battery]["battery.voltage"] = "23.0"
        if during(100, 170):
            ch[battery]["battery.voltage"] = "31.0"
        if during(190, 195):
            ch[battery]["battery.temperature"] = "38"
        if during(200, 210):
            ch[battery]["battery.date"] = date(c - 1500 * DAY)
        if during(220, 230):
            ch[battery]["upsd.clients"] = "0"
        if during(240, 243):
            ch[battery]["ups.timer.shutdown"] = "120"
        if during(250, 253):  # the order given by upsmon: only "Forced shutdown in progress"
            ch[battery] |= {"ups.timer.shutdown": "120", "ups.status": "FSD OL"}
        # --- output: ten short corrections, a wrong output, a load that stops, an unstable input, a dead input
        if during(10, 40) and (t - 10) % 3 < 1:
            ch[output]["ups.status"] = "OL TRIM"
        if during(60, 70):
            ch[output]["output.voltage"] = "95"
        if during(90, 100):
            ch[output]["ups.load"] = "5"
        if during(180, 181):
            ch[output]["input.voltage"] = "105"
        if during(260, 265):
            ch[output]["input.voltage"] = "0"
        # --- trust
        if during(10, 20):
            ch[trust]["ups.status"] = "WAIT"
        if during(30, 200):
            ch[trust] |= {"input.voltage": "120", "output.voltage": "120"}
        lost = (trust,) if during(210, 230) and (t - 210) % 4 < 2 else ()
        down = (S2,) if during(300, 320) and (t - 300) % 4 < 2 else ()
        # --- server
        if t >= 30:
            ch.setdefault(server, {}).update({"experimental.sel.entries": "11"})
        if during(60, 65):
            ch[server]["experimental.psu.1.status"] = "Presence detected, Power Supply AC lost"
            ch[server]["experimental.psu.1.voltage"] = "0"  # one alert only
        if during(80, 85):
            ch[server]["experimental.psu.2.voltage"] = "0"
        if during(100, 105):
            ch[server]["experimental.chassis.power"] = "off"
        # --- exporter: three crashes, 5 minutes apart
        seq = int((t - 100) % 5 * 60) + 1 if during(100, 115) else None
        put(c, ch, seq=seq, lost=lost, down=down, missing=(f"gone@{S3}",) if during(330, 340) else ())
    # The alerts that count over 24h close here. changecount() over 1h needs at least two values.
    for c in range(start + 6 * HOUR, now, 25 * MIN):
        put(c, alive(c))
    v.append((now - 1, CONFIG, "OK: 3 server(s)"))
    return v


def live(second: int) -> list[tuple]:
    return []


# For ../../tools/live_errors.py: a device that stops answering, then a server that stops answering.
UNREADABLE = [(g.MASTER, document(time.time(), lost=(f"trust@{S2}", f"battery@{S1}"))), (g.MASTER, document(time.time() + 5, down=(S1, S3)))]


def expected_when_lost():
    """The UPS goes on battery, then its NUT server disappears before the delay of the alert is over."""
    did = f"battery@{S1}"
    on_battery = {did: {"ups.status": "OB DISCHRG", "battery.charge": "90"}}
    steps = [(2, g.MASTER, document(time.time() + i, seq=1000 + 2 * i)) for i in range(20)]
    steps += [(2, g.MASTER, document(time.time() + i, on_battery, seq=1000 + 2 * i)) for i in range(20, 35)]
    steps += [(2, g.MASTER, document(time.time() + i, on_battery, seq=1000 + 2 * i, down=(S1,))) for i in range(35, 80)]
    return {"{$NUT.ONBATTERY.HEARTBEAT}": "5s"}, steps, {f"NUT [{did}]: On battery for more than 1m"}
