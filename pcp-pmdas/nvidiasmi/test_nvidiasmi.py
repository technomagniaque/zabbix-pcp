#!/usr/bin/env python3
"""Unit tests for nvidiasmi PCP PMDA collector and metric definitions."""
from __future__ import annotations

import io
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

PMDA_DIR = pathlib.Path(__file__).resolve().parent
if str(PMDA_DIR) not in sys.path:
    sys.path.insert(0, str(PMDA_DIR))

import nvidiasmi_collector as nc  # noqa: E402


SAMPLE_HELP_MODERN = """
List of valid properties to query for the switch "--query-gpu":

"timestamp"
"driver_version"
"kmd_version"
"count"
"name" or "gpu_name"
"serial" or "gpu_serial"
"uuid" or "gpu_uuid"
"pci.bus_id" or "gpu_bus_id"
"pcie.link.gen.current"
"pcie.link.gen.gpucurrent"
"pcie.link.gen.max"
"pcie.link.width.current"
"pcie.link.width.max"
"index"
"display_active"
"persistence_mode"
"vbios_version"
"fan.speed"
"pstate"
"clocks_event_reasons.active" or "clocks_throttle_reasons.active"
"clocks_event_reasons.gpu_idle" or "clocks_throttle_reasons.gpu_idle"
"clocks_event_reasons.applications_clocks_setting" or "clocks_throttle_reasons.applications_clocks_setting"
"clocks_event_reasons.sw_power_cap" or "clocks_throttle_reasons.sw_power_cap"
"clocks_event_reasons.hw_slowdown" or "clocks_throttle_reasons.hw_slowdown"
"clocks_event_reasons.hw_thermal_slowdown" or "clocks_throttle_reasons.hw_thermal_slowdown"
"clocks_event_reasons.hw_power_brake_slowdown" or "clocks_throttle_reasons.hw_power_brake_slowdown"
"clocks_event_reasons.sw_thermal_slowdown" or "clocks_throttle_reasons.sw_thermal_slowdown"
"clocks_event_reasons.sync_boost" or "clocks_throttle_reasons.sync_boost"
"clocks_event_reasons.board_limit" or "clocks_throttle_reasons.board_limit"
"clocks_event_reasons.reliability" or "clocks_throttle_reasons.reliability"
"memory.total"
"memory.reserved"
"memory.used"
"memory.free"
"utilization.gpu"
"utilization.memory"
"utilization.encoder"
"utilization.decoder"
"ecc.mode.current"
"ecc.errors.corrected.volatile.total"
"ecc.errors.uncorrected.volatile.total"
"ecc.errors.corrected.aggregate.total"
"ecc.errors.uncorrected.aggregate.total"
"temperature.gpu"
"temperature.gpu.tlimit"
"temperature.memory"
"power.draw"
"power.limit" or "gpu.power.requested_limit"
"enforced.power.limit" or "gpu.power.current_limit"
"power.default_limit" or "gpu.power.default_limit"
"power.max_limit" or "gpu.power.max_limit"
"clocks.current.graphics" or "clocks.gr"
"clocks.current.sm" or "clocks.sm"
"clocks.current.memory" or "clocks.mem"
"clocks.current.video" or "clocks.video"
"clocks.max.graphics" or "clocks.max.gr"
"clocks.max.sm" or "clocks.max.sm"
"clocks.max.memory" or "clocks.max.mem"
"""

SAMPLE_HELP_LEGACY = """
"timestamp"
"driver_version"
"count"
"gpu_name"
"gpu_uuid"
"gpu_bus_id"
"index"
"fan.speed"
"pstate"
"clocks_throttle_reasons.active"
"clocks_throttle_reasons.sw_power_cap"
"clocks_throttle_reasons.hw_slowdown"
"memory.total"
"memory.used"
"memory.free"
"utilization.gpu"
"utilization.memory"
"temperature.gpu"
"power.draw"
"power.limit"
"clocks.gr"
"clocks.sm"
"clocks.mem"
"pcie.link.gen.current"
"pcie.link.gen.max"
"pcie.link.width.current"
"pcie.link.width.max"
"""


class ParseHelpersTest(unittest.TestCase):
    def test_parse_help_query_gpu_extracts_primary_and_aliases(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_MODERN)
        self.assertIn("kmd_version", supported)
        self.assertIn("name", supported)
        self.assertIn("gpu_name", supported)
        self.assertIn("clocks_event_reasons.active", supported)
        self.assertIn("clocks_throttle_reasons.active", supported)
        self.assertNotIn("nonexistent.field", supported)

    def test_select_query_fields_adapts_to_legacy_driver(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_LEGACY)
        plan = nc.build_query_plan(supported)
        self.assertEqual(plan.metric_to_field["driver_version"], "driver_version")
        self.assertEqual(plan.metric_to_field["name"], "gpu_name")
        self.assertEqual(plan.metric_to_field["clocks.graphics"], "clocks.gr")
        self.assertEqual(plan.metric_to_field["throttle.active_mask"], "clocks_throttle_reasons.active")
        self.assertEqual(plan.metric_to_field["pcie.gen_current"], "pcie.link.gen.current")
        self.assertNotIn("temperature.memory", plan.metric_to_field)
        self.assertNotIn("utilization.encoder", plan.metric_to_field)

    def test_na_and_not_supported_values_return_none(self) -> None:
        for raw in ("", "  ", "N/A", "[N/A]", "[Not Supported]", "Not Supported", "[Unknown Error]", "ERR!"):
            self.assertIsNone(nc.clean_csv_token(raw), msg=f"Expected None for {raw!r}")
        self.assertEqual(nc.clean_csv_token(" 38.26 "), "38.26")

    def test_parse_pstate_and_hex_and_bool(self) -> None:
        self.assertEqual(nc.parse_pstate("P0"), 0)
        self.assertEqual(nc.parse_pstate("P8"), 8)
        self.assertEqual(nc.parse_pstate("p12"), 12)
        self.assertIsNone(nc.parse_pstate("[N/A]"))
        self.assertIsNone(nc.parse_pstate("unknown"))

        self.assertEqual(nc.parse_hex_u64("0x0000000000000001"), 1)
        self.assertEqual(nc.parse_hex_u64("0x24"), 36)
        self.assertIsNone(nc.parse_hex_u64("[Not Supported]"))

        self.assertEqual(nc.parse_flag("Active"), 1)
        self.assertEqual(nc.parse_flag("Not Active"), 0)
        self.assertEqual(nc.parse_flag("Enabled"), 1)
        self.assertEqual(nc.parse_flag("Disabled"), 0)
        self.assertIsNone(nc.parse_flag("[N/A]"))


class RowParsingTest(unittest.TestCase):
    def test_parse_laptop_gpu_row_with_na_fields(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_MODERN)
        plan = nc.build_query_plan(supported)
        sample_values = {
            "count": "1",
            "timestamp": "2026/12/14 17:10:00.123",
            "index": "0",
            "uuid": "GPU-aafb6b71-f85d-4cce-372b-e73044f140f4",
            "name": "NVIDIA GeForce RTX 4070 Laptop GPU",
            "pci.bus_id": "00000000:01:00.0",
            "kmd_version": "620.85.02",
            "vbios_version": "95.06.15.00.d1",
            "serial": "[N/A]",
            "utilization.gpu": "12",
            "utilization.memory": "4",
            "utilization.encoder": "0",
            "utilization.decoder": "0",
            "memory.total": "8188",
            "memory.used": "1024",
            "memory.free": "6833",
            "memory.reserved": "331",
            "temperature.gpu": "45.5",
            "temperature.gpu.tlimit": "N/A",
            "temperature.memory": "N/A",
            "fan.speed": "[N/A]",
            "power.draw": "18.42",
            "power.limit": "[N/A]",
            "enforced.power.limit": "115.00",
            "power.default_limit": "[Not Supported]",
            "power.max_limit": "[N/A]",
            "clocks.current.graphics": "210",
            "clocks.current.sm": "210",
            "clocks.current.memory": "405",
            "clocks.current.video": "765",
            "clocks.max.graphics": "3105",
            "clocks.max.sm": "3105",
            "clocks.max.memory": "8001",
            "pstate": "P8",
            "pcie.link.gen.gpucurrent": "1",
            "pcie.link.gen.max": "4",
            "pcie.link.width.current": "8",
            "pcie.link.width.max": "8",
            "clocks_event_reasons.active": "0x0000000000000001",
            "clocks_event_reasons.gpu_idle": "Active",
            "clocks_event_reasons.applications_clocks_setting": "Not Active",
            "clocks_event_reasons.sw_power_cap": "Not Active",
            "clocks_event_reasons.hw_slowdown": "Not Active",
            "clocks_event_reasons.hw_thermal_slowdown": "Not Active",
            "clocks_event_reasons.hw_power_brake_slowdown": "Not Active",
            "clocks_event_reasons.sw_thermal_slowdown": "Not Active",
            "clocks_event_reasons.sync_boost": "Not Active",
            "clocks_event_reasons.board_limit": "Not Active",
            "clocks_event_reasons.reliability": "Not Active",
            "ecc.mode.current": "[N/A]",
            "ecc.errors.corrected.volatile.total": "[N/A]",
            "ecc.errors.uncorrected.volatile.total": "[N/A]",
            "ecc.errors.corrected.aggregate.total": "[N/A]",
            "ecc.errors.uncorrected.aggregate.total": "[N/A]",
            "persistence_mode": "Disabled",
            "display_active": "Disabled",
        }
        line = ", ".join(sample_values[f] for f in plan.query_fields)
        parsed = nc.parse_gpu_csv_line(line, plan)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.count, 1)
        self.assertEqual(parsed.inst_key, "GPU-aafb6b71-f85d-4cce-372b-e73044f140f4")
        m = parsed.metrics
        self.assertEqual(m["index"], 0)
        self.assertEqual(m["driver_version"], "620.85.02")
        self.assertEqual(m["temperature.gpu"], 45.5)
        self.assertEqual(m["memory.total"], 8188 * 1024 * 1024)
        self.assertEqual(m["pstate"], 8)
        self.assertEqual(m["pstate_str"], "P8")
        self.assertEqual(m["throttle.gpu_idle"], 1)
        self.assertEqual(m["throttle.hw_thermal_slowdown"], 0)
        self.assertEqual(m["throttle.active_mask"], 1)
        self.assertEqual(m["power.effective_limit"], 115.0)
        # Missing / [N/A] fields must be omitted, never 0
        self.assertNotIn("fan_speed", m)
        self.assertNotIn("temperature.memory", m)
        self.assertNotIn("power.limit", m)
        self.assertNotIn("ecc.mode", m)
        self.assertNotIn("ecc.corrected_volatile", m)
        self.assertNotIn("serial", m)

    def test_multi_gpu_line_without_uuid_falls_back_to_gpu_index(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_LEGACY)
        plan = nc.build_query_plan(supported)
        vals = {
            "count": "2",
            "timestamp": "2026/12/14 17:11:00.000",
            "index": "1",
            "gpu_uuid": "[N/A]",
            "gpu_name": "Tesla K80",
            "gpu_bus_id": "0000:83:00.0",
            "driver_version": "470.256.02",
            "utilization.gpu": "99",
            "utilization.memory": "80",
            "memory.total": "11441",
            "memory.used": "9000",
            "memory.free": "2441",
            "temperature.gpu": "72",
            "fan.speed": "[Not Supported]",
            "power.draw": "140.5",
            "power.limit": "149.0",
            "clocks.gr": "823",
            "clocks.sm": "823",
            "clocks.mem": "2505",
            "pstate": "P0",
            "pcie.link.gen.current": "3",
            "pcie.link.gen.max": "3",
            "pcie.link.width.current": "16",
            "pcie.link.width.max": "16",
            "clocks_throttle_reasons.active": "0x0000000000000004",
            "clocks_throttle_reasons.sw_power_cap": "Active",
            "clocks_throttle_reasons.hw_slowdown": "Not Active",
        }
        line = ", ".join(vals[f] for f in plan.query_fields)
        parsed = nc.parse_gpu_csv_line(line, plan)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.inst_key, "gpu1")
        self.assertEqual(parsed.metrics["power.effective_limit"], 149.0)
        self.assertEqual(parsed.metrics["throttle.sw_power_cap"], 1)

    def test_malformed_csv_line_returns_none(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_LEGACY)
        plan = nc.build_query_plan(supported)
        self.assertIsNone(nc.parse_gpu_csv_line("No devices were found", plan))
        self.assertIsNone(nc.parse_gpu_csv_line("", plan))
        self.assertIsNone(nc.parse_gpu_csv_line("1, 2", plan))


class FakeProcess:
    """Simulated persistent subprocess stdout pipe for deterministic collector tests."""

    def __init__(self, lines: list[str], returncode: int = 0, block_event: threading.Event | None = None) -> None:
        self.stdout = _LineStream(lines, block_event)
        self.stderr = io.StringIO("")
        self._rc = returncode
        self.terminated = False

    def poll(self) -> int | None:
        if self.stdout.closed or self.stdout.exhausted:
            return self._rc
        return None

    def terminate(self) -> None:
        self.terminated = True
        self.stdout.close()

    def kill(self) -> None:
        self.terminated = True
        self.stdout.close()

    def wait(self, timeout: float | None = None) -> int:
        return self._rc


class _LineStream:
    def __init__(self, lines: list[str], block_event: threading.Event | None = None) -> None:
        self._lines = list(lines)
        self._idx = 0
        self._block_event = block_event
        self.closed = False
        self.exhausted = False

    def readline(self) -> str:
        if self.closed:
            return ""
        if self._idx < len(self._lines):
            ln = self._lines[self._idx]
            self._idx += 1
            return ln
        if self._block_event is not None:
            self._block_event.wait(timeout=2.0)
        self.exhausted = True
        return ""

    def close(self) -> None:
        self.closed = True
        if self._block_event is not None:
            self._block_event.set()


class CollectorLifecycleTest(unittest.TestCase):
    def _make_sample_line(self, plan: nc.QueryPlan, count: int, index: int, uuid: str, temp: str) -> str:
        base = {
            "count": str(count),
            "timestamp": "2026/12/14 17:12:00.000",
            "index": str(index),
            "gpu_uuid": uuid,
            "gpu_name": f"RTX Test {index}",
            "gpu_bus_id": f"0000:0{index + 1}:00.0",
            "driver_version": "550.90.07",
            "utilization.gpu": "25",
            "utilization.memory": "10",
            "memory.total": "8192",
            "memory.used": "512",
            "memory.free": "7680",
            "temperature.gpu": temp,
            "fan.speed": "35",
            "power.draw": "30.0",
            "power.limit": "150.0",
            "clocks.gr": "1200",
            "clocks.sm": "1200",
            "clocks.mem": "5000",
            "pstate": "P2",
            "pcie.link.gen.current": "4",
            "pcie.link.gen.max": "4",
            "pcie.link.width.current": "16",
            "pcie.link.width.max": "16",
            "clocks_throttle_reasons.active": "0x0",
            "clocks_throttle_reasons.sw_power_cap": "Not Active",
            "clocks_throttle_reasons.hw_slowdown": "Not Active",
        }
        return ", ".join(base[f] for f in plan.query_fields) + "\n"

    def test_multi_gpu_snapshot_and_restart_after_process_death(self) -> None:
        supported = nc.parse_help_query_gpu(SAMPLE_HELP_LEGACY)
        plan = nc.build_query_plan(supported)
        gpu0_line = self._make_sample_line(plan, 2, 0, "GPU-0000", "41")
        gpu1_line = self._make_sample_line(plan, 2, 1, "GPU-1111", "44")
        gpu0_line_2 = self._make_sample_line(plan, 2, 0, "GPU-0000", "55")
        gpu1_line_2 = self._make_sample_line(plan, 2, 1, "GPU-1111", "58")

        hold = threading.Event()
        proc1 = FakeProcess([gpu0_line, gpu1_line], returncode=1)  # dies immediately after 1st sample
        proc2 = FakeProcess([gpu0_line_2, gpu1_line_2], returncode=0, block_event=hold)
        procs = [proc1, proc2]
        spawn_calls: list[list[str]] = []

        def fake_run(cmd, **kwargs):
            if "--help-query-gpu" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=SAMPLE_HELP_LEGACY, stderr="")
            if any(arg.startswith("--query-compute-apps") for arg in cmd):
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout="GPU-0000, 1001\nGPU-0000, 1002\nGPU-1111, 2001\n",
                    stderr="",
                )
            raise AssertionError(f"Unexpected subprocess.run: {cmd}")

        def fake_popen(cmd, **kwargs):
            spawn_calls.append(cmd)
            return procs.pop(0) if procs else FakeProcess([], returncode=0, block_event=hold)

        cfg = nc.CollectorConfig(
            nvidia_smi_bin="nvidia-smi",
            loop_ms=1000,
            stale_seconds=5.0,
            restart_backoff_min=0.05,
            restart_backoff_max=0.1,
            compute_apps_interval=60.0,
        )
        collector = nc.NvidiaSmiCollector(cfg, run_fn=fake_run, popen_fn=fake_popen)
        collector.start()
        try:
            deadline = time.monotonic() + 3.0
            snap = collector.get_snapshot()
            while time.monotonic() < deadline and not (
                snap.gpus.get("GPU-0000", {}).get("temperature.gpu") == 55.0
                and snap.restarts >= 1
            ):
                time.sleep(0.02)
                snap = collector.get_snapshot()

            self.assertEqual(len(snap.gpus), 2)
            self.assertEqual(snap.gpus["GPU-0000"]["temperature.gpu"], 55.0)
            self.assertEqual(snap.gpus["GPU-1111"]["temperature.gpu"], 58.0)
            self.assertEqual(snap.gpus["GPU-0000"]["compute_processes"], 2)
            self.assertEqual(snap.gpus["GPU-1111"]["compute_processes"], 1)
            self.assertGreaterEqual(snap.restarts, 1)
            self.assertTrue(snap.is_up(now=time.monotonic()))
            self.assertEqual(snap.driver_version, "550.90.07")
            self.assertGreaterEqual(len(spawn_calls), 2)
            self.assertIn("--loop-ms=1000", spawn_calls[0])
        finally:
            hold.set()
            collector.stop()

    def test_no_gpu_state_reports_absent_cleanly(self) -> None:
        def fake_run(cmd, **kwargs):
            if "--help-query-gpu" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=SAMPLE_HELP_LEGACY, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        def fake_popen(cmd, **kwargs):
            return FakeProcess(["No devices were found\n"], returncode=6)

        cfg = nc.CollectorConfig(
            nvidia_smi_bin="nvidia-smi",
            restart_backoff_min=0.05,
            restart_backoff_max=0.1,
            compute_apps_interval=0.0,
        )
        collector = nc.NvidiaSmiCollector(cfg, run_fn=fake_run, popen_fn=fake_popen)
        collector.start()
        try:
            deadline = time.monotonic() + 1.5
            snap = collector.get_snapshot()
            while time.monotonic() < deadline and not snap.last_error:
                time.sleep(0.02)
                snap = collector.get_snapshot()
            self.assertEqual(len(snap.gpus), 0)
            self.assertEqual(snap.numcards, 0)
            self.assertFalse(snap.gpu_present)
            self.assertFalse(snap.is_up(now=time.monotonic()))
            self.assertIn("No devices", snap.last_error)
        finally:
            collector.stop()

    def test_stale_snapshot_marks_collector_down(self) -> None:
        snap = nc.NvidiaSnapshot(
            gpus={"GPU-0": {"index": 0}},
            driver_version="550.90",
            last_sample_monotonic=100.0,
            process_alive=True,
        )
        self.assertTrue(snap.is_up(now=103.0, stale_seconds=5.0))
        self.assertFalse(snap.is_up(now=107.0, stale_seconds=5.0))

    def test_compute_apps_parsing_handles_empty_and_not_supported(self) -> None:
        self.assertEqual(nc.parse_compute_apps("", ["GPU-A"]), {"GPU-A": 0})
        self.assertEqual(
            nc.parse_compute_apps("GPU-A, 123\nGPU-A, 123\nGPU-A, 456\n", ["GPU-A", "GPU-B"]),
            {"GPU-A": 2, "GPU-B": 0},
        )
        self.assertEqual(nc.parse_compute_apps("[Not Supported]", ["GPU-A"]), {})

    def test_missing_nvidia_smi_binary_sets_error_without_crash(self) -> None:
        def missing_run(cmd, **kwargs):
            raise FileNotFoundError("nvidia-smi not found")

        cfg = nc.CollectorConfig(nvidia_smi_bin="/nonexistent/nvidia-smi", restart_backoff_min=0.05, restart_backoff_max=0.05)
        collector = nc.NvidiaSmiCollector(cfg, run_fn=missing_run)
        collector.start()
        try:
            time.sleep(0.15)
            snap = collector.get_snapshot()
            self.assertEqual(snap.numcards, 0)
            self.assertFalse(snap.is_up(now=time.monotonic()))
            self.assertTrue(snap.last_error)
        finally:
            collector.stop()


class PmdaFilesAndDomainTest(unittest.TestCase):
    def test_pcp_setup_env_vars_produce_domain_and_pmns(self) -> None:
        pmda_script = PMDA_DIR / "pmdanvidiasmi.python"
        self.assertTrue(pmda_script.is_file())
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ)
            env["PCP_PYTHON_DOMAIN"] = "1"
            res_dom = subprocess.run([sys.executable, str(pmda_script)], cwd=td, env=env, capture_output=True, text=True, check=True)
            self.assertEqual(res_dom.stdout.strip(), "#define NVIDIASMI 240")
            self.assertEqual((PMDA_DIR / "domain.h").read_text(encoding="utf-8").strip(), "#define NVIDIASMI 240")

            env2 = dict(os.environ)
            env2["PCP_PYTHON_PMNS"] = "1"
            res_pmns = subprocess.run([sys.executable, str(pmda_script)], cwd=td, env=env2, capture_output=True, text=True, check=True)
            self.assertEqual(res_pmns.stdout.strip(), "nvidiasmi\t240:*:*")
            self.assertEqual((PMDA_DIR / "pmns").read_text(encoding="utf-8").strip(), "nvidiasmi\t240:*:*")

            env3 = dict(os.environ)
            env3["PCP_PYTHON_PROBE"] = "1"
            res_probe = subprocess.run([sys.executable, str(pmda_script)], cwd=td, env=env3, capture_output=True, text=True)
            self.assertIn(res_probe.returncode, (0, 1))

    def test_help_file_covers_all_metrics_and_compiles_with_newhelp(self) -> None:
        import importlib.machinery
        import importlib.util

        loader = importlib.machinery.SourceFileLoader("pmdanvidiasmi", str(PMDA_DIR / "pmdanvidiasmi.python"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        pm = importlib.util.module_from_spec(spec)
        loader.exec_module(pm)

        help_txt = (PMDA_DIR / "help").read_text(encoding="utf-8")
        expected_ids = ["NVIDIASMI.0"] + [f"NVIDIASMI.0.{i}" for i in range(8)] + [
            f"NVIDIASMI.1.{spec[0]}" for spec in pm.CLUSTER1_SPECS
        ]
        for ident in expected_ids:
            self.assertIn(f"@ {ident} ", help_txt, msg=f"Missing help entry for {ident}")

        newhelp = pathlib.Path("/usr/lib/pcp/bin/newhelp")
        if newhelp.is_file():
            with tempfile.TemporaryDirectory() as td:
                tp = pathlib.Path(td)
                for fn in ("domain.h", "pmns", "root"):
                    (tp / fn).write_text((PMDA_DIR / fn).read_text(encoding="utf-8"), encoding="utf-8")
                rendered_help = help_txt.replace("@ NVIDIASMI.", "@ 240.")
                res = subprocess.run(
                    [str(newhelp), "-n", str(tp / "root"), "-o", str(tp / "help")],
                    input=rendered_help,
                    cwd=tp,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)
                self.assertTrue((tp / "help.dir").is_file())
                self.assertTrue((tp / "help.pag").is_file())

    def test_config_from_file_and_invalid_instance_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "test.conf"
            cfg_path.write_text(
                "[nvidiasmi]\nloop_ms = 2000\nstale_seconds = 9\ncompute_apps_interval = 45\ninstance_key = bad\n",
                encoding="utf-8",
            )
            cfg = nc.CollectorConfig.from_file(cfg_path)
            self.assertEqual(cfg.loop_ms, 2000)
            self.assertEqual(cfg.stale_seconds, 9.0)
            self.assertEqual(cfg.compute_apps_interval, 45.0)
            self.assertEqual(cfg.instance_key, "uuid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
