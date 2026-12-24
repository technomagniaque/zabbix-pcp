"""Scenarios of the added alerts, played by run_live.py (../../tools/live_test.py). SPDX-License-Identifier: MIT"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_template as g  # noqa: E402

MACROS = {"{$LHW.ALWAYS.ON}": "1", "{$LHW.SILENT.TIME}": "1m", "{$LHW.COLLECTOR.TIME}": "1m"}
LIVE_SECONDS = 390
# This one also opens before the first value, since the test host is declared as always on.
MAX_PROBLEMS = {"Host does not answer for {$LHW.SILENT.TIME}": 2}
MIN, HOUR, DAY = 60, 3600, 86400
DETAIL = 390  # minutes

# One object per family of scenarios. "late" is not in the discovery document, so that the number of cards changes afterwards.
GPUS = ["gone", "driver", "reset", "mem", "old", "paste", "fan", "heat", "power", "clock", "link", "vram", "ecc"]
NICS = ["lost", "missing", "flap", "slow", "errors", "drops", "usb0"]
PORTS = ["gone:1", "flap:1", "slow:1", "errors:1"]
DRIVES = ["nvme0", "nvme1"]


def card(name: str) -> dict:
    c = {"busy_pct": 5, "vram_used": 10**9, "vram_total": 4 * 10**9, "gtt_used": 10**8, "gtt_total": 32 * 10**9, "sclk_hz": 80 * 10**6, "mclk_hz": 10**9,
         "vdd_mv": 350, "power_w": 9.0, "temp_edge_c": 41.0, "temp_junction_c": 43.0, "temp_mem_c": 46.0, "fan_rpm": 0, "throttle_heat": 0, "throttle_power": 0,
         "sclk_max_hz": 2600 * 10**6, "crash_dump": 0, "pcie_width": 16, "pcie_speed_gts": 16.0, "ecc_ue": 0, "ecc_ce": 0}
    if name == "old":
        del c["temp_junction_c"], c["temp_mem_c"]
        c["fan_rpm"] = 1500
    return c


def base(clock: float) -> dict:
    return {
        "schema": 1, "exporter_version": "1.1.0", "seq": int(clock) - 1700000000, "ts": int(clock), "poll_fast_ms": 3.2,
        "gpus": {n: card(n) for n in [*GPUS, "late"]},
        "cpu_freq": {"avg_hz": 30 * 10**8, "min_hz": 17 * 10**8, "max_hz": 36 * 10**8, "cores": {"0": 36 * 10**8}},
        "cpu_temp": {"package_c": 42.0, "cores": {"0": 41.0}},
        "nvme": {n: {"model": "ACME", "temp_composite_c": 31.0, "temp_sensor1_c": 31.0, "temp_alarm": 0} for n in DRIVES},
        "thermal": {"nic_1": {"name": "nic", "label": "nic:temp1", "temp_c": 70.0}},
        "nics": {n: {"operstate": "up", "tx_dropped": 0, "rx_errors": 0, "tx_errors": 0, "speed_bps": 10**9} for n in NICS},
        "rdma": {n: {"active": 1, "state": "4: ACTIVE", "rate_bps": 4 * 10**10, "errors": 0} for n in PORTS},
        "vm": dict.fromkeys(("pswpin", "pswpout", "pgfault", "pgmajfault"), 0),
        "net_snmp": dict.fromkeys(("tcp_curr_estab", "tcp_in_segs", "tcp_out_segs", "tcp_retrans_segs", "udp_in_dgrams", "udp_out_dgrams", "udp_rcvbuf_errs"), 0),
        "kernel": {"entropy_avail": 256, "file_nr_alloc": 14000},
        "system": {"systemd_active": 200, "systemd_failed": 0, "libvirt_available": 0, "libvirt_running": 0}}


def discovery() -> str:
    """Same objects as base() without their values: "discard unchanged" would drop the older values of the timeline if they were equal."""
    d = base(time.time())
    d |= {"exporter_version": "0", "gpus": {n: {} for n in GPUS}, "nics": {n: {} for n in NICS}, "rdma": {n: {} for n in PORTS} | {"CHANGE_IF_NEEDED:1": {}},
          "nvme": {n: {"model": "ACME"} for n in DRIVES}, "cpu_temp": {"cores": {"0": 1.0}}, "thermal": {"nic_1": {"label": "nic:temp1", "temp_c": 1.0}}}
    d["system"] = {"systemd_active": 1, "systemd_failed": 9, "libvirt_running": 9}
    return json.dumps(d)


DISCOVERY = {g.MASTER: discovery()}
POWER = 'vfs.file.contents["/sys/class/drm/%s/device/power/runtime_status"]'
NVME = 'vfs.file.contents["/sys/class/nvme/%s/%s"]'


def native(states: dict[str, str] | None = None, lanes: int = 4) -> list[tuple]:
    """Files read by the agent itself."""
    states = states or {}
    out = [(POWER % n, states.get(n, "active")) for n in GPUS]
    for n in DRIVES:
        out += [(NVME % (n, "state"), states.get(n, "live")), (NVME % (n, "device/current_link_speed"), "8.0 GT/s PCIe"),
                (NVME % (n, "device/current_link_width"), lanes if n == "nvme1" else 4)]
    return out


def timeline(now: int) -> list[tuple]:
    """Three days with one value per hour (best values), a day off, six hours and a half in detail, then a quiet day."""
    v: list[tuple] = []
    start = now - 33 * HOUR
    start -= start % HOUR

    def put(c: int, doc: dict, files: list[tuple]) -> None:
        v.extend([(c, g.MASTER, json.dumps(doc)), *((c, k, x) for k, x in files)])

    for c in range(start - 4 * DAY, start - 25 * HOUR, HOUR):
        doc = base(c)
        for gpu in doc["gpus"].values():
            gpu["sclk_hz"] = 2500 * 10**6
        put(c, doc, native())

    seq = 0
    for c in range(start, start + DETAIL * MIN, 30):
        t = (c - start) / MIN
        doc = base(c)
        gpu, nic, rdma = doc["gpus"], doc["nics"], doc["rdma"]

        def during(a: float, b: float) -> bool:
            return a <= t < b

        # --- graphics cards
        states = {}
        if during(300, 320):
            states["gone"] = "gone"
            del gpu["gone"]
        if during(100, 120):
            del gpu["driver"]
        if during(10, 15) or during(40, 45) or during(70, 75):
            gpu["reset"]["crash_dump"] = 1
        if during(10, 20):
            gpu["mem"]["temp_mem_c"] = 97.0
            gpu["old"]["temp_edge_c"] = 97.0
            gpu["fan"] |= {"temp_edge_c": 75.0, "temp_junction_c": 80.0}
        if during(20, 30):
            gpu["mem"]["temp_mem_c"] = 108.0
        if during(10, 30):
            gpu["paste"] |= {"temp_edge_c": 40.0, "temp_junction_c": 84.0}
            gpu["heat"]["throttle_heat"] = 1
        if during(10, 40):
            gpu["power"] |= {"busy_pct": 99, "throttle_power": 1, "sclk_hz": 300 * 10**6}
            gpu["clock"] |= {"busy_pct": 99, "sclk_hz": 300 * 10**6}
        if t < 350:
            gpu["link"]["pcie_width"] = 8
        if during(10, 45):
            gpu["vram"]["vram_used"] = 39 * 10**8
        if during(30, 45):
            gpu["vram"]["gtt_used"] = 31 * 10**9
        if t >= 10:
            gpu["ecc"] |= {"ecc_ue": 1, "ecc_ce": 20}
        # --- NVMe drives
        if during(10, 20):
            states["nvme0"] = "dead"
        # --- interfaces; the USB one must stay silent
        if during(60, 80):
            nic["lost"]["operstate"] = nic["usb0"]["operstate"] = "down"
            del nic["missing"]
        if during(10, 20) and t % 2 < 1:
            nic["flap"]["operstate"] = "down"
        if during(60, 90):
            nic["slow"]["speed_bps"] = 10**8
            rdma["slow:1"]["rate_bps"] = 10**10
        lost = int(min(max(t - 60, 0), 20) * 200)
        nic["errors"]["rx_errors"] = nic["drops"]["tx_dropped"] = lost
        # --- RDMA ports
        if during(60, 80):
            del rdma["gone:1"]
        if any(during(a, a + 1) for a in (10, 20, 30)):
            rdma["flap:1"] |= {"active": 0, "state": "1: DOWN"}
        if t >= 60:
            rdma["errors:1"]["errors"] = 20
        # --- computer and collector
        if during(60, 80):
            doc["system"]["systemd_active"] = 0
        if during(60, 70):
            doc["exporter_version"] = "1.0.0"
        if during(100, 150):
            doc["cpu_freq"]["max_hz"] = 12 * 10**8
        if during(100, 110):
            doc["poll_fast_ms"] = 800.0
        if during(200, 212):
            doc["seq"] = int((t - 200) % 2 * 60) + 1
        if during(260, 266):
            doc["seq"] = seq
        seq = doc["seq"]
        put(c, doc, native(states, lanes=2 if during(100, 200) else 4))

    def quiet(c: int) -> dict:
        doc = base(c)
        doc["gpus"]["ecc"] |= {"ecc_ue": 1, "ecc_ce": 20}
        doc["nics"]["errors"]["rx_errors"] = doc["nics"]["drops"]["tx_dropped"] = 4000
        doc["rdma"]["errors:1"]["errors"] = 20
        return doc
    for c in range(start + DETAIL * MIN, now - 10 * MIN, 25 * MIN):
        put(c, quiet(c), native())
    return v


def live(second: int) -> list[tuple]:
    """Real time: all is well, collector stopped, all is well, computer silent, all is well."""
    if second < 30 or 160 <= second < 200 or second >= 340:
        doc = base(time.time())
        doc["gpus"]["ecc"] |= {"ecc_ue": 1, "ecc_ce": 20}
        doc["nics"]["errors"]["rx_errors"] = doc["nics"]["drops"]["tx_dropped"] = 4000
        doc["rdma"]["errors:1"]["errors"] = 20
        return [(g.EXISTS, 1), (g.MASTER, json.dumps(doc))]
    return [(g.EXISTS, 0)] if second < 160 else []


def empty() -> str:
    """Document of a computer where every device has vanished."""
    return json.dumps(base(time.time()) | {"gpus": {}, "nics": {}, "rdma": {}, "nvme": {}, "thermal": {}, "cpu_temp": {"cores": {}}, "cpu_freq": {"avg_hz": 0, "min_hz": 0, "max_hz": 0, "cores": {}}})


# For ../../tools/live_errors.py: a collector of the standard version, then every device lost.
UNREADABLE = [(g.MASTER, json.dumps(base(time.time()) | {"gpus": {n: {"busy_pct": 1} for n in GPUS}, "nics": {n: {"operstate": "down"} for n in NICS}})),
              (g.MASTER, empty()), *[(k, "gone") for k, _ in native() if "current_link" not in k]]
