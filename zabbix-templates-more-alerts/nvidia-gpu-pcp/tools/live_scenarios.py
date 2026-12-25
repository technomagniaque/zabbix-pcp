"""Scenarios of the added and corrected alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

FAST, SLOW = "pcp.fetch[nvidiasmi-fast]", "pcp.fetch[nvidiasmi-slow]"
# One value a minute stands for both collectors, then one every 5 seconds during the live phase.
MACROS = {"{$NVGPU.FAST.INTERVAL}": "60s", "{$NVGPU.SLOW.INTERVAL}": "60s", "{$NVGPU.NODATA.VALUES}": "40m", "{$NVGPU.NODATA.SLOW}": "40m"}
LIVE_MACROS = {"{$NVGPU.FAST.INTERVAL}": "5s", "{$NVGPU.SLOW.INTERVAL}": "5s", "{$NVGPU.NODATA.VALUES}": "1m", "{$NVGPU.NODATA.SLOW}": "90s"}
LIVE_SECONDS, MINUTES, HISTORY = 780, 300, 72
# One card per outage. The laptop has no fan, no memory temperature, no ECC and no power cap flag: it must never raise anything.
# The bare card is hot and busy all the time, and its driver gives almost nothing: a recovery expression that reads a missing value would leave
# its alert in the unknown state, because Zabbix also evaluates it while the alert is closed.
CARDS = ["temp", "memory", "fan", "heat", "halved", "brake", "slowdown", "cap", "clock", "link", "vram", "ecc", "sensor", "gone", "laptop", "bare"]
LACKS = {"laptop": ("fan_speed", "temperature.memory", "temperature.tlimit", "ecc.mode", "ecc.corrected_volatile", "ecc.uncorrected_volatile", "throttle.sw_power_cap")}
LACKS["bare"] = (*LACKS["laptop"], "clocks.max_graphics", "pcie.gen_current", "pcie.width_current", "throttle.hw_power_brake_slowdown", "throttle.sw_thermal_slowdown")
ALWAYS = {"bare": {"temperature.gpu": 80, "utilization.gpu": 99}}
GIB = 2**30
LOST = "Unable to determine the device handle for GPU0000:01:00.0: GPU is lost.  Reboot the system to recover this GPU"
MISMATCH = "Failed to initialize NVML: Driver/library version mismatch"
NO_DRIVER = "NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver. Make sure that the latest NVIDIA driver is installed and running."

FAST_CARD = {"utilization.gpu": 5, "utilization.memory": 2, "utilization.encoder": 0, "utilization.decoder": 0, "memory.total": 8 * GIB, "memory.used": GIB,
             "memory.free": 7 * GIB, "temperature.gpu": 45.5, "temperature.memory": 50, "temperature.tlimit": 41, "fan_speed": 30, "power.draw": 15.2,
             "clocks.graphics": 2000, "clocks.sm": 2000, "clocks.memory": 8000, "clocks.video": 1500, "pstate": 0, "pcie.gen_current": 4, "pcie.width_current": 16,
             "throttle.active_mask": 1, "display_active": 1,
             **{f"throttle.{k}": 0 for k in ("sw_power_cap", "hw_slowdown", "hw_thermal_slowdown", "hw_power_brake_slowdown", "sw_thermal_slowdown", "board_limit", "reliability")}}
SLOW_CARD = {"pci_bus_id": "00000000:01:00.0", "vbios_version": "1.0", "memory.reserved": GIB // 4, "power.effective_limit": 115, "power.max_limit": 140,
             "clocks.max_graphics": 3000, "clocks.max_memory": 8000, "pcie.gen_max": 4, "pcie.width_max": 16, "ecc.mode": "Enabled", "ecc.corrected_volatile": 0,
             "ecc.uncorrected_volatile": 0, "persistence_mode": 0, "compute_processes": 1}


def answer(values: dict, ok: int = 1) -> str:
    return json.dumps({"pmcd_ok": ok, "pmcd_error": "" if ok else "Connection refused", "fetch_ms": 5, "timestamp": 1, "metrics": values if ok else {}})


def cards(usual: dict, changes: dict | None, lack: tuple = (), only: tuple = ()) -> dict:
    """``changes`` = {card: {metric: value}}; None removes a metric. ``lack``: cards that are absent."""
    out: dict[str, dict] = {}
    for n, name in enumerate(CARDS):
        if name in lack:
            continue
        values = {"index": n, "uuid": f"GPU-{name}", "name": "NVIDIA RTX"} if only else {}
        values |= usual | {k: v for k, v in ALWAYS.get(name, {}).items() if k in usual} | (changes or {}).get(name, {})
        for metric, value in values.items():
            if value is not None and metric not in LACKS.get(name, ()):
                out.setdefault(f"nvidiasmi.gpu.{metric}", {})[f"GPU-{name}"] = value
    return out


def fast(changes: dict | None = None, up: int | None = 1, age: float = 0.5, ok: int = 1, lack: tuple = ()) -> str:
    found = cards(FAST_CARD, changes, lack, only=("identity",))
    n = len(CARDS) - len(lack)
    return answer({"nvidiasmi.numcards": n, **({} if up is None else {"nvidiasmi.collector.up": up}), "nvidiasmi.collector.gpu_present": int(n > 0), **({"nvidiasmi.collector.age": age} if n else {}), **found}, ok)


def slow(changes: dict | None = None, restarts: int = 0, error: str = "", ok: int = 1, lack: tuple = ()) -> str:
    return answer({"nvidiasmi.driver_version": "600.10", "nvidiasmi.collector.restarts": restarts, "nvidiasmi.collector.samples": 1000,
                   "nvidiasmi.collector.last_error": error, **cards(SLOW_CARD, changes, lack)}, ok)


def cut(restarts: int = 0) -> list[tuple]:
    """The computer has cut its card, or the driver is not loaded: nvidia-smi is started again every 30 seconds for nothing."""
    return [(FAST, fast(up=0, lack=tuple(CARDS))), (SLOW, slow(restarts=restarts, error=NO_DRIVER, lack=tuple(CARDS)))]


# Without collector.up: with one value a minute, this document alone would prove that the collector is running, and every card would "disappear".
DISCOVERY = {FAST: fast(up=None)}


def timeline(now: int) -> list[tuple]:
    start = now - MINUTES * 60
    out = [(start - h * 3600, k, d) for h in range(HISTORY, 0, -1) for k, d in ((FAST, fast()), (SLOW, slow()))]
    for t in range(MINUTES):
        def during(a: int, b: int, value: dict) -> dict:
            return value if a <= t < b else {}

        clock = start + t * 60
        if 200 <= t < 212:                                 # card cut to save energy: nothing may fire
            out += [(clock, k, d) for k, d in cut(restarts=min(6 + t - 200, 16))]
            continue
        lost, mismatch, hung = 145 <= t < 151, 160 <= t < 167, 180 <= t < 187
        stalled = lost or mismatch or hung
        busy = {"utilization.gpu": 99}
        changes = {
            "temp": during(10, 15, {"temperature.gpu": 84}) | during(15, 20, {"temperature.gpu": 93}),
            "memory": during(10, 15, {"temperature.memory": 95}) | during(15, 20, {"temperature.memory": 104}),
            "fan": during(10, 20, {"fan_speed": 0, "temperature.gpu": 85}),   # "elevated" must wait for "Fan is stopped"
            "heat": during(10, 30, {"throttle.sw_thermal_slowdown": 1}),
            "halved": during(10, 14, {"throttle.hw_thermal_slowdown": 1, "throttle.hw_slowdown": 1}),
            "brake": during(10, 20, {"throttle.hw_power_brake_slowdown": 1}),
            "slowdown": during(10, 20, {"throttle.hw_slowdown": 1}),
            "cap": during(10, 40, busy | {"clocks.graphics": 600, "throttle.sw_power_cap": 1}),
            "clock": during(10, 40, busy | {"clocks.graphics": 300}),
            "link": during(0, 60, {"utilization.gpu": 60, "pcie.width_current": 8}),
            "vram": during(10, 15, {"memory.used": int(7.5 * GIB)}) | during(15, 20, {"memory.used": int(7.95 * GIB)}),
            "laptop": during(0, 60, busy | {"temperature.gpu": 75, "clocks.graphics": 900}),
        }
        age = 60 * (t - 180) + 10 if hung else 20 if 230 <= t < 233 else 4 if 250 <= t < 262 else 0.5
        out.append((clock, FAST, fast(changes, up=int(not stalled), age=age, ok=int(not 130 <= t < 135))))
        out.append((clock, SLOW, slow({"ecc": {"ecc.corrected_volatile": 10 if t >= 10 else 0} | during(100, 120, {"ecc.mode": "Disabled"})},
                                      restarts=min(max(t - 19, 0), 6) if t < 200 else 16,
                                      error=LOST if lost else MISMATCH if mismatch else "", ok=int(not 130 <= t < 135))))
    return out


def live(second: int) -> list[tuple]:
    """The module stops, a card loses its temperature and another one disappears, the slow profile goes silent, then the computer is switched off."""
    ecc = {"ecc": {"ecc.corrected_volatile": 10}}
    if 60 <= second < 150:
        return [(FAST, answer({})), (SLOW, answer({}))]
    if 490 <= second < 620:
        return []                                          # switched off: nothing may fire
    if 620 <= second < 640:
        return [(FAST, fast(ok=0)), (SLOW, slow(ok=0))]    # the agent is ready before pmcd: nothing may fire
    if 640 <= second < 660:
        return cut()                                       # the driver is not ready yet: nothing may fire
    failing = 200 <= second < 290
    lack = ("gone",) if failing else ()
    out = [(FAST, fast({"sensor": {"temperature.gpu": None}} if failing else None, lack=lack))]
    if not 340 <= second < 460:
        out.append((SLOW, slow(ecc, restarts=16 if second < 490 else 0, lack=lack)))
    return out


EMPTY = json.dumps({"pmcd_ok": 0, "pmcd_error": 'profile "nvidiasmi-slow" not found', "fetch_ms": 0.1, "timestamp": 0, "metrics": {}})
UNREADABLE = [(FAST, EMPTY), (SLOW, EMPTY), (FAST, answer({"nvidiasmi.gpu.name": {"GPU-temp": "x"}})), (SLOW, answer({"nvidiasmi.gpu.ecc.mode": {}})),
              *cut()]
