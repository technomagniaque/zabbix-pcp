#!/usr/bin/env python3
"""Tests of the added readings of files/linux-hw-gpu-exporter on a made-up /sys tree. SPDX-License-Identifier: MIT"""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
loader = importlib.machinery.SourceFileLoader("exporter", str(ROOT / "files" / "linux-hw-gpu-exporter"))
spec = importlib.util.spec_from_loader("exporter", loader)
exporter = importlib.util.module_from_spec(spec)
loader.exec_module(exporter)


def metrics(version: tuple[int, int], size: int, status: int) -> bytes:
    raw = bytearray(size)
    struct.pack_into("<HBB", raw, 0, size, *version)
    if version in exporter.THROTTLE_OFFSETS:
        struct.pack_into("<Q", raw, exporter.THROTTLE_OFFSETS[version], status)
    return bytes(raw)


class Collector(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, path: str, value) -> Path:
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(value) if isinstance(value, bytes) else p.write_text(f"{value}\n")
        return p

    def pci(self, path: str, vendor: str, cls: str, width=None, speed=None) -> Path:
        self.write(f"{path}/vendor", vendor)
        self.write(f"{path}/class", cls)
        if width:
            self.write(f"{path}/current_link_width", width)
            self.write(f"{path}/current_link_speed", speed)
        return self.root / path

    def test_throttle_reasons(self):
        for version, size in (((1, 3), 120), ((2, 2), 128), ((2, 3), 152), ((2, 4), 168)):
            for status, wanted in ((0, (0, 0)), (1 << 36, (1, 0)), (1 << 0, (0, 1)), (1 << 34 | 1 << 16, (1, 1)), (1 << 56, (0, 0))):
                got = exporter.gpu_throttle(self.write("m", metrics(version, size, status)))
                self.assertEqual((got["throttle_heat"], got["throttle_power"]), wanted, (version, status))

    def test_throttle_unknown(self):
        for raw in (metrics((1, 1), 96, 1), metrics((3, 0), 264, 1), metrics((1, 3), 120, 2**64 - 1), metrics((1, 3), 120, 1)[:60], b"", b"\x01"):
            self.assertEqual(exporter.gpu_throttle(self.write("m", raw)), {})
        self.assertEqual(exporter.gpu_throttle(self.root / "absent"), {})

    def test_link_of_the_slot_behind_the_switch_of_the_card(self):
        self.pci("root", "0x8086", "0x060400", 16, "8.0 GT/s PCIe")
        self.pci("root/up", "0x1002", "0x060400", 8, "8.0 GT/s PCIe")
        self.pci("root/up/down", "0x1002", "0x060400", 16, "16.0 GT/s PCIe")
        dev = self.pci("root/up/down/gpu", "0x1002", "0x030000", 16, "16.0 GT/s PCIe")
        self.assertEqual(exporter.pcie_link(dev), {"pcie_width": 8, "pcie_speed_gts": 8.0})

    def test_link_without_switch_or_unknown(self):
        self.pci("root", "0x1022", "0x060400", 16, "16.0 GT/s PCIe")
        self.assertEqual(exporter.pcie_link(self.pci("root/gpu", "0x1002", "0x030000", 4, "2.5 GT/s PCIe")), {"pcie_width": 4, "pcie_speed_gts": 2.5})
        self.assertEqual(exporter.pcie_link(self.pci("root/bad", "0x1002", "0x030000", 255, "Unknown")), {})
        self.assertEqual(exporter.pcie_link(self.root / "absent"), {})

    def test_memory_errors(self):
        self.write("ras/umc_err_count", "ue: 1\nce: 5")
        self.write("ras/gfx_err_count", "ue: 0\nce: 2")
        self.assertEqual(exporter.gpu_memory_errors(self.root / "ras"), {"ecc_ue": 1, "ecc_ce": 7})
        self.assertEqual(exporter.gpu_memory_errors(self.root / "none"), {})

    def test_crash_dump_of_this_card_only(self):
        card, wifi, dumps = self.root / "pci/card", self.root / "pci/wifi", self.root / "dumps"
        self.assertIsNone(exporter.gpu_crash_dump(card, dumps))
        for d in (card, wifi, dumps / "devcd1", dumps / "devcd2"):
            d.mkdir(parents=True)
        self.assertEqual(exporter.gpu_crash_dump(card, dumps), 0)
        (dumps / "devcd1/failing_device").symlink_to(wifi)
        self.assertEqual(exporter.gpu_crash_dump(card, dumps), 0)
        (dumps / "devcd2/failing_device").symlink_to(card)
        self.assertEqual(exporter.gpu_crash_dump(card, dumps), 1)

    def test_card_with_every_reading(self):
        dev = self.root / "drm/card1/device"
        for f, v in {"gpu_busy_percent": 5, "hwmon/hwmon3/temp1_input": 41000, "hwmon/hwmon3/fan1_input": 0,
                     "pp_dpm_sclk": "0: 500Mhz *\n1: 700Mhz\n2: 2600Mhz", "gpu_metrics": metrics((1, 3), 120, 1 << 36)}.items():
            self.write(f"drm/card1/device/{f}", v)
        self.pci("drm/card1/device", "0x1002", "0x030000", 8, "16.0 GT/s PCIe")
        self.write("drm/card1-DP-1/status", "connected")
        got = exporter.poll_amd_gpus_slow(self.root / "drm")
        got["card1"].pop("crash_dump", None)  # depends on the computer that runs the test
        self.assertEqual(got, {"card1": {"temp_edge_c": 41.0, "fan_rpm": 0, "throttle_heat": 1, "throttle_power": 0,
                                         "sclk_max_hz": 2600000000, "pcie_width": 8, "pcie_speed_gts": 16.0}})
        self.assertTrue(dev.is_dir())

    def test_interface_speeds(self):
        for name, speed in (("eth0", 10000), ("eth1", -1)):
            self.write(f"net/{name}/speed", speed)
            (self.root / f"net/{name}/device").mkdir()
        self.write("net/veth0/speed", 10000)  # not a physical interface
        (self.root / "net/wlan0/device").mkdir(parents=True)  # no speed
        self.assertEqual(exporter.poll_nic_speeds(self.root / "net"), {"eth0": {"speed_bps": 10**10}})

    def test_rdma_rate_and_errors(self):
        for f, v in {"state": "4: ACTIVE", "rate": "2.5 Gb/sec (1X SDR)", "counters/symbol_error": 3, "counters/link_downed": 1, "counters/port_xmit_wait": 99}.items():
            self.write(f"ib/a/ports/1/{f}", v)
        for f, v in {"state": "1: DOWN", "rate": "10 Gb/sec (4X SDR)"}.items():
            self.write(f"ib/b/ports/1/{f}", v)
        got = exporter.poll_rdma(self.root / "ib")
        self.assertEqual(got["a:1"], {"active": 1, "state": "4: ACTIVE", "rate_bps": 2500000000, "errors": 4})
        self.assertEqual(got["b:1"], {"active": 0, "state": "1: DOWN"})

    def test_systemctl_failure_is_logged_and_counts_zero(self):
        failed = subprocess.CompletedProcess([], 1, "", "Failed to list units: Transport endpoint is not connected")
        with mock.patch.object(exporter.shutil, "which", return_value="/usr/bin/systemctl"), mock.patch.object(exporter.subprocess, "run", return_value=failed), \
                contextlib.redirect_stderr(io.StringIO()) as log:
            self.assertEqual(exporter.poll_system_slow(True, False)["systemd_active"], 0)
        self.assertIn("Transport endpoint", log.getvalue())

    def test_document_on_this_computer(self):
        doc = exporter.Exporter(dict(exporter.DEFAULTS, CHECK_SYSTEMD="0")).poll_once(force_slow=True)
        self.assertEqual(doc["exporter_version"], "1.1.0")
        self.assertGreater(doc["seq"], 0)

    def test_service_uses_the_user_of_the_agent(self):
        unit = (ROOT / "files/linux-hw-gpu-exporter.service").read_text()
        self.assertIn("\nUser=zabbix\n", unit)


if __name__ == "__main__":
    os.umask(0o022)
    unittest.main()
