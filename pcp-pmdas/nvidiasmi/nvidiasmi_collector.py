"""Persistent nvidia-smi collector for the nvidiasmi PCP PMDA.

Runs a single persistent `nvidia-smi --query-gpu=... --loop-ms=...` child
process, adapts queried fields dynamically to `nvidia-smi --help-query-gpu`,
treats `[N/A]` / `[Not Supported]` fields as absent (never zero), and
restarts cleanly with bounded exponential backoff if the child exits.

SPDX-License-Identifier: GPL-2.0-or-later
"""
from __future__ import annotations

import configparser
import csv
from dataclasses import dataclass, field
import io
import os
import re
import subprocess
import threading
import time
from typing import Any, Callable

MIB_TO_BYTES = 1024 * 1024

_MISSING_TOKENS = frozenset({
    "",
    "n/a",
    "[n/a]",
    "[not supported]",
    "not supported",
    "[unknown error]",
    "unknown error",
    "err!",
    "[insufficient permissions]",
})

_HELP_FIELD_RE = re.compile(r'"([^"]+)"')
_PSTATE_RE = re.compile(r"^[Pp](\d+)$")


@dataclass(frozen=True)
class FieldSpec:
    """Mapping between a logical metric key and candidate nvidia-smi fields."""

    metric: str
    candidates: tuple[str, ...]
    kind: str  # str | int | float | bytes_mib | flag | hex_u64 | pstate


# Order matters: mandatory header fields are resolved alongside metric specs.
METRIC_FIELD_SPECS: tuple[FieldSpec, ...] = (
    FieldSpec("index", ("index",), "int"),
    FieldSpec("uuid", ("uuid", "gpu_uuid"), "str"),
    FieldSpec("name", ("name", "gpu_name"), "str"),
    FieldSpec("pci_bus_id", ("pci.bus_id", "gpu_bus_id"), "str"),
    FieldSpec("driver_version", ("kmd_version", "driver_version"), "str"),
    FieldSpec("vbios_version", ("vbios_version",), "str"),
    FieldSpec("serial", ("serial", "gpu_serial"), "str"),
    FieldSpec("utilization.gpu", ("utilization.gpu",), "float"),
    FieldSpec("utilization.memory", ("utilization.memory",), "float"),
    FieldSpec("utilization.encoder", ("utilization.encoder",), "float"),
    FieldSpec("utilization.decoder", ("utilization.decoder",), "float"),
    FieldSpec("memory.total", ("memory.total",), "bytes_mib"),
    FieldSpec("memory.used", ("memory.used",), "bytes_mib"),
    FieldSpec("memory.free", ("memory.free",), "bytes_mib"),
    FieldSpec("memory.reserved", ("memory.reserved",), "bytes_mib"),
    FieldSpec("temperature.gpu", ("temperature.gpu",), "float"),
    FieldSpec("temperature.memory", ("temperature.memory",), "float"),
    FieldSpec("temperature.tlimit", ("temperature.gpu.tlimit",), "float"),
    FieldSpec("fan_speed", ("fan.speed",), "float"),
    FieldSpec("power.draw", ("power.draw", "power.draw.average", "power.draw.instant"), "float"),
    FieldSpec("power.limit", ("power.limit", "gpu.power.requested_limit"), "float"),
    FieldSpec("power.enforced_limit", ("enforced.power.limit", "gpu.power.current_limit"), "float"),
    FieldSpec("power.default_limit", ("power.default_limit", "gpu.power.default_limit"), "float"),
    FieldSpec("power.max_limit", ("power.max_limit", "gpu.power.max_limit"), "float"),
    FieldSpec("clocks.graphics", ("clocks.current.graphics", "clocks.gr"), "int"),
    FieldSpec("clocks.sm", ("clocks.current.sm", "clocks.sm"), "int"),
    FieldSpec("clocks.memory", ("clocks.current.memory", "clocks.mem"), "int"),
    FieldSpec("clocks.video", ("clocks.current.video", "clocks.video"), "int"),
    FieldSpec("clocks.max_graphics", ("clocks.max.graphics", "clocks.max.gr"), "int"),
    FieldSpec("clocks.max_sm", ("clocks.max.sm",), "int"),
    FieldSpec("clocks.max_memory", ("clocks.max.memory", "clocks.max.mem"), "int"),
    FieldSpec("pstate_str", ("pstate",), "pstate"),
    FieldSpec("pcie.gen_current", ("pcie.link.gen.gpucurrent", "pcie.link.gen.current"), "int"),
    FieldSpec("pcie.gen_max", ("pcie.link.gen.max",), "int"),
    FieldSpec("pcie.width_current", ("pcie.link.width.current",), "int"),
    FieldSpec("pcie.width_max", ("pcie.link.width.max",), "int"),
    FieldSpec("throttle.active_mask", ("clocks_event_reasons.active", "clocks_throttle_reasons.active"), "hex_u64"),
    FieldSpec("throttle.gpu_idle", ("clocks_event_reasons.gpu_idle", "clocks_throttle_reasons.gpu_idle"), "flag"),
    FieldSpec("throttle.applications_clocks", ("clocks_event_reasons.applications_clocks_setting", "clocks_throttle_reasons.applications_clocks_setting"), "flag"),
    FieldSpec("throttle.sw_power_cap", ("clocks_event_reasons.sw_power_cap", "clocks_throttle_reasons.sw_power_cap"), "flag"),
    FieldSpec("throttle.hw_slowdown", ("clocks_event_reasons.hw_slowdown", "clocks_throttle_reasons.hw_slowdown"), "flag"),
    FieldSpec("throttle.hw_thermal_slowdown", ("clocks_event_reasons.hw_thermal_slowdown", "clocks_throttle_reasons.hw_thermal_slowdown"), "flag"),
    FieldSpec("throttle.hw_power_brake_slowdown", ("clocks_event_reasons.hw_power_brake_slowdown", "clocks_throttle_reasons.hw_power_brake_slowdown"), "flag"),
    FieldSpec("throttle.sw_thermal_slowdown", ("clocks_event_reasons.sw_thermal_slowdown", "clocks_throttle_reasons.sw_thermal_slowdown"), "flag"),
    FieldSpec("throttle.sync_boost", ("clocks_event_reasons.sync_boost", "clocks_throttle_reasons.sync_boost"), "flag"),
    FieldSpec("throttle.board_limit", ("clocks_event_reasons.board_limit", "clocks_throttle_reasons.board_limit"), "flag"),
    FieldSpec("throttle.reliability", ("clocks_event_reasons.reliability", "clocks_throttle_reasons.reliability"), "flag"),
    FieldSpec("ecc.mode", ("ecc.mode.current",), "str"),
    FieldSpec("ecc.corrected_volatile", ("ecc.errors.corrected.volatile.total",), "int"),
    FieldSpec("ecc.uncorrected_volatile", ("ecc.errors.uncorrected.volatile.total",), "int"),
    FieldSpec("ecc.corrected_aggregate", ("ecc.errors.corrected.aggregate.total",), "int"),
    FieldSpec("ecc.uncorrected_aggregate", ("ecc.errors.uncorrected.aggregate.total",), "int"),
    FieldSpec("persistence_mode", ("persistence_mode",), "flag"),
    FieldSpec("display_active", ("display_active",), "flag"),
)


@dataclass(frozen=True)
class CollectorConfig:
    """Runtime settings for NvidiaSmiCollector."""

    nvidia_smi_bin: str = "nvidia-smi"
    loop_ms: int = 1000
    stale_seconds: float = 5.0
    restart_backoff_min: float = 1.0
    restart_backoff_max: float = 30.0
    compute_apps_interval: float = 30.0
    instance_key: str = "uuid"  # "uuid" or "index"

    @classmethod
    def from_file(cls, path: str | os.PathLike[str] | None) -> "CollectorConfig":
        cfg = cls()
        if not path or not os.path.isfile(path):
            return cfg
        parser = configparser.ConfigParser()
        parser.read(path, encoding="utf-8")
        if not parser.has_section("nvidiasmi"):
            return cfg
        sec = parser["nvidiasmi"]
        inst_key = sec.get("instance_key", cfg.instance_key).strip().lower()
        if inst_key not in ("uuid", "index"):
            inst_key = cfg.instance_key
        return cls(
            nvidia_smi_bin=sec.get("nvidia_smi_bin", cfg.nvidia_smi_bin).strip() or cfg.nvidia_smi_bin,
            loop_ms=max(200, sec.getint("loop_ms", cfg.loop_ms)),
            stale_seconds=max(1.0, sec.getfloat("stale_seconds", cfg.stale_seconds)),
            restart_backoff_min=max(0.1, sec.getfloat("restart_backoff_min", cfg.restart_backoff_min)),
            restart_backoff_max=max(1.0, sec.getfloat("restart_backoff_max", cfg.restart_backoff_max)),
            compute_apps_interval=max(0.0, sec.getfloat("compute_apps_interval", cfg.compute_apps_interval)),
            instance_key=inst_key,
        )


@dataclass(frozen=True)
class QueryPlan:
    """Resolved list of nvidia-smi --query-gpu columns for the host driver."""

    query_fields: tuple[str, ...]
    field_index: dict[str, int]
    metric_to_field: dict[str, str]
    metric_specs: dict[str, FieldSpec]
    has_count: bool
    has_timestamp: bool


@dataclass(frozen=True)
class ParsedGpuRow:
    """One parsed GPU row from nvidia-smi CSV output."""

    inst_key: str
    count: int | None
    timestamp: str | None
    metrics: dict[str, Any]


@dataclass(frozen=True)
class NvidiaSnapshot:
    """Immutable point-in-time snapshot shared between collector and PMDA."""

    gpus: dict[str, dict[str, Any]] = field(default_factory=dict)
    driver_version: str | None = None
    last_sample_monotonic: float | None = None
    process_alive: bool = False
    restarts: int = 0
    samples: int = 0
    last_error: str = ""

    @property
    def numcards(self) -> int:
        return len(self.gpus)

    @property
    def gpu_present(self) -> bool:
        return len(self.gpus) > 0

    def age(self, now: float | None = None) -> float | None:
        if self.last_sample_monotonic is None:
            return None
        cur = time.monotonic() if now is None else now
        return max(0.0, cur - self.last_sample_monotonic)

    def is_up(self, now: float | None = None, stale_seconds: float = 5.0) -> bool:
        if not self.process_alive:
            return False
        age = self.age(now)
        return age is not None and age <= stale_seconds


def clean_csv_token(raw: str) -> str | None:
    """Return stripped value or None when nvidia-smi reports missing/unsupported."""
    val = raw.strip()
    if val.lower() in _MISSING_TOKENS:
        return None
    return val


def parse_pstate(raw: str) -> int | None:
    """Extract numeric P-state from 'P0'..'P15', returning None otherwise."""
    tok = clean_csv_token(raw)
    if tok is None:
        return None
    match = _PSTATE_RE.match(tok)
    return int(match.group(1)) if match else None


def parse_hex_u64(raw: str) -> int | None:
    """Parse a hexadecimal mask like '0x0000000000000001' into an integer."""
    tok = clean_csv_token(raw)
    if tok is None:
        return None
    try:
        return int(tok, 16) if tok.lower().startswith("0x") else int(tok, 10)
    except ValueError:
        return None


def parse_flag(raw: str) -> int | None:
    """Parse nvidia-smi boolean status tokens ('Active'/'Enabled' -> 1, else 0)."""
    tok = clean_csv_token(raw)
    if tok is None:
        return None
    low = tok.lower()
    if low in ("active", "enabled", "yes", "true", "1"):
        return 1
    if low in ("not active", "disabled", "no", "false", "0"):
        return 0
    return None


def parse_help_query_gpu(help_text: str) -> set[str]:
    """Extract all supported --query-gpu property names from --help-query-gpu."""
    supported: set[str] = set()
    for line in help_text.splitlines():
        stripped = line.lstrip()
        if not stripped.startswith('"'):
            continue
        # Only lines starting with a quoted field name (optional 'or "alias"')
        if " means " in stripped:
            continue
        for match in _HELP_FIELD_RE.finditer(stripped):
            supported.add(match.group(1))
    return supported


def build_query_plan(supported_fields: set[str]) -> QueryPlan:
    """Build an ordered --query-gpu plan using only fields supported by this driver."""
    query_fields: list[str] = []
    seen_fields: set[str] = set()
    metric_to_field: dict[str, str] = {}
    metric_specs: dict[str, FieldSpec] = {}

    def add_field(fname: str) -> None:
        if fname not in seen_fields:
            seen_fields.add(fname)
            query_fields.append(fname)

    has_count = "count" in supported_fields
    has_timestamp = "timestamp" in supported_fields
    if has_count:
        add_field("count")
    if has_timestamp:
        add_field("timestamp")

    for spec in METRIC_FIELD_SPECS:
        metric_specs[spec.metric] = spec
        for cand in spec.candidates:
            if cand in supported_fields:
                metric_to_field[spec.metric] = cand
                add_field(cand)
                break

    field_index = {fname: idx for idx, fname in enumerate(query_fields)}
    return QueryPlan(
        query_fields=tuple(query_fields),
        field_index=field_index,
        metric_to_field=metric_to_field,
        metric_specs=metric_specs,
        has_count=has_count,
        has_timestamp=has_timestamp,
    )


def _convert_value(raw: str, kind: str) -> Any:
    tok = clean_csv_token(raw)
    if tok is None:
        return None
    try:
        if kind == "str":
            return tok
        if kind == "int":
            return int(float(tok)) if "." in tok else int(tok, 10)
        if kind == "float":
            return float(tok)
        if kind == "bytes_mib":
            return int(round(float(tok) * MIB_TO_BYTES))
        if kind == "flag":
            return parse_flag(tok)
        if kind == "hex_u64":
            return parse_hex_u64(tok)
        if kind == "pstate":
            return tok
    except ValueError:
        return None
    return None


def _sanitize_inst_key(raw: str) -> str:
    # Avoid spaces or quotes that complicate PCP instance lookup and Zabbix JSONPath
    cleaned = re.sub(r"[^A-Za-z0-9._:-]+", "_", raw.strip())
    return cleaned.strip("_") or "gpu0"


def parse_gpu_csv_line(
    line: str,
    plan: QueryPlan,
    instance_key_mode: str = "uuid",
) -> ParsedGpuRow | None:
    """Parse a single CSV line emitted by nvidia-smi --query-gpu."""
    stripped = line.strip()
    if not stripped:
        return None
    try:
        tokens = next(csv.reader(io.StringIO(stripped), skipinitialspace=True))
    except (csv.Error, StopIteration):
        return None
    if len(tokens) != len(plan.query_fields):
        return None

    count_val: int | None = None
    if plan.has_count:
        count_val = _convert_value(tokens[plan.field_index["count"]], "int")
        if count_val is None:
            return None

    ts_val: str | None = None
    if plan.has_timestamp:
        ts_val = clean_csv_token(tokens[plan.field_index["timestamp"]])

    metrics: dict[str, Any] = {}
    for metric, fname in plan.metric_to_field.items():
        spec = plan.metric_specs[metric]
        converted = _convert_value(tokens[plan.field_index[fname]], spec.kind)
        if converted is not None:
            metrics[metric] = converted

    if "pstate_str" in metrics:
        pnum = parse_pstate(metrics["pstate_str"])
        if pnum is not None:
            metrics["pstate"] = pnum

    # Laptop GPUs often report power.limit=[N/A] while enforced.power.limit is valid.
    if "power.limit" in metrics:
        metrics["power.effective_limit"] = metrics["power.limit"]
    elif "power.enforced_limit" in metrics:
        metrics["power.effective_limit"] = metrics["power.enforced_limit"]

    # Require at least one GPU identifier (index or uuid or name)
    if "index" not in metrics and "uuid" not in metrics and "name" not in metrics:
        return None

    idx_val = metrics.get("index")
    uuid_val = metrics.get("uuid")
    if instance_key_mode == "uuid" and isinstance(uuid_val, str) and uuid_val:
        inst_key = _sanitize_inst_key(uuid_val)
    elif idx_val is not None:
        inst_key = f"gpu{idx_val}"
    elif isinstance(uuid_val, str) and uuid_val:
        inst_key = _sanitize_inst_key(uuid_val)
    else:
        inst_key = "gpu0"

    return ParsedGpuRow(
        inst_key=inst_key,
        count=count_val,
        timestamp=ts_val,
        metrics=metrics,
    )


def parse_compute_apps(output: str, known_uuids: list[str]) -> dict[str, int]:
    """Parse `nvidia-smi --query-compute-apps=gpu_uuid,pid --format=csv,noheader,nounits`.

    Returns empty dict when unsupported; otherwise returns 0-initialized counts
    for each known GPU UUID plus distinct PIDs seen per UUID.
    """
    low = output.lower()
    if "[not supported]" in low or "not supported" in low or "invalid" in low:
        return {}
    if "no devices" in low or "has failed" in low:
        return {}

    pids_by_uuid: dict[str, set[str]] = {u: set() for u in known_uuids if u}
    for line in output.splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            parts = next(csv.reader(io.StringIO(s), skipinitialspace=True))
        except (csv.Error, StopIteration):
            continue
        if len(parts) < 2:
            continue
        gpu_uuid = clean_csv_token(parts[0])
        pid = clean_csv_token(parts[1])
        if gpu_uuid and pid and pid.isdigit():
            pids_by_uuid.setdefault(gpu_uuid, set()).add(pid)
    return {u: len(pids) for u, pids in pids_by_uuid.items()}


class NvidiaSmiCollector:
    """Manages a background reader thread around a single persistent nvidia-smi."""

    def __init__(
        self,
        config: CollectorConfig | None = None,
        *,
        run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
        popen_fn: Callable[..., subprocess.Popen[str]] = subprocess.Popen,
    ) -> None:
        self._cfg = config or CollectorConfig()
        self._run_fn = run_fn
        self._popen_fn = popen_fn

        self._lock = threading.Lock()
        self._snapshot = NvidiaSnapshot()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._proc: Any = None
        self._compute_counts: dict[str, int] = {}
        self._compute_last_poll: float = 0.0
        self._compute_supported: bool = True

    def start(self) -> None:
        """Start the background reader thread (idempotent)."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="nvidiasmi-collector",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the background reader thread and terminate any active subprocess."""
        self._stop_event.set()
        proc = self._proc
        if proc is not None:
            self._terminate_proc(proc)
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None

    def get_snapshot(self) -> NvidiaSnapshot:
        """Return the latest immutable snapshot."""
        with self._lock:
            return self._snapshot

    def _terminate_proc(self, proc: Any) -> None:
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=1.5)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
            except OSError:
                pass
        stdout = getattr(proc, "stdout", None)
        if stdout is not None:
            try:
                stdout.close()
            except OSError:
                pass

    def _discover_plan(self) -> tuple[QueryPlan | None, str]:
        try:
            res = self._run_fn(
                [self._cfg.nvidia_smi_bin, "--help-query-gpu"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=5.0,
                check=False,
            )
        except OSError as exc:
            return None, f"nvidia-smi unavailable: {exc}"
        except subprocess.TimeoutExpired:
            return None, "nvidia-smi --help-query-gpu timed out"

        if res.returncode != 0:
            msg = (res.stderr or res.stdout or f"exit {res.returncode}").strip()
            return None, f"nvidia-smi --help-query-gpu failed: {msg}"

        supported = parse_help_query_gpu(res.stdout)
        plan = build_query_plan(supported)
        if not ("index" in plan.metric_to_field or "uuid" in plan.metric_to_field or "name" in plan.metric_to_field):
            return None, "nvidia-smi --help-query-gpu returned no usable GPU identifier fields"
        return plan, ""

    def _poll_compute_apps(self, known_uuids: list[str]) -> None:
        if not self._compute_supported or self._cfg.compute_apps_interval <= 0 or not known_uuids:
            return
        now = time.monotonic()
        if self._compute_last_poll > 0 and (now - self._compute_last_poll) < self._cfg.compute_apps_interval:
            return
        self._compute_last_poll = now
        try:
            res = self._run_fn(
                [
                    self._cfg.nvidia_smi_bin,
                    "--query-compute-apps=gpu_uuid,pid",
                    "--format=csv,noheader,nounits",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=3.0,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return
        if res.returncode != 0:
            low = (res.stderr or res.stdout or "").lower()
            if "not supported" in low or "invalid" in low:
                self._compute_supported = False
            return
        low = res.stdout.lower()
        if "[not supported]" in low or "not supported" in low:
            self._compute_supported = False
            self._compute_counts = {}
            return
        self._compute_counts = parse_compute_apps(res.stdout, known_uuids)

    def _publish_batch(self, batch: dict[str, dict[str, Any]], *, alive: bool, restarts: int) -> None:
        if not batch:
            return
        uuids = [str(m["uuid"]) for m in batch.values() if isinstance(m.get("uuid"), str)]
        self._poll_compute_apps(uuids)

        enriched: dict[str, dict[str, Any]] = {}
        driver_ver: str | None = None
        for inst_key, metrics in batch.items():
            copied = dict(metrics)
            if driver_ver is None and isinstance(copied.get("driver_version"), str):
                driver_ver = copied["driver_version"]
            gpu_uuid = copied.get("uuid")
            if isinstance(gpu_uuid, str) and gpu_uuid in self._compute_counts:
                copied["compute_processes"] = self._compute_counts[gpu_uuid]
            enriched[inst_key] = copied

        now = time.monotonic()
        with self._lock:
            self._snapshot = NvidiaSnapshot(
                gpus=enriched,
                driver_version=driver_ver,
                last_sample_monotonic=now,
                process_alive=alive,
                restarts=restarts,
                samples=self._snapshot.samples + 1,
                last_error="",
            )

    def _set_error(self, message: str, *, clear_gpus: bool, restarts: int) -> None:
        with self._lock:
            prev = self._snapshot
            self._snapshot = NvidiaSnapshot(
                gpus={} if clear_gpus else prev.gpus,
                driver_version=None if clear_gpus else prev.driver_version,
                last_sample_monotonic=None if clear_gpus else prev.last_sample_monotonic,
                process_alive=False,
                restarts=restarts,
                samples=prev.samples,
                last_error=message,
            )

    def _run_loop(self) -> None:
        backoff = self._cfg.restart_backoff_min
        restarts = 0
        has_started_once = False

        while not self._stop_event.is_set():
            plan, err = self._discover_plan()
            if plan is None:
                self._set_error(err, clear_gpus=True, restarts=restarts)
                if self._stop_event.wait(backoff):
                    break
                backoff = min(self._cfg.restart_backoff_max, backoff * 2.0)
                continue

            if has_started_once:
                restarts += 1
            has_started_once = True

            cmd = [
                self._cfg.nvidia_smi_bin,
                f"--query-gpu={','.join(plan.query_fields)}",
                "--format=csv,noheader,nounits",
                f"--loop-ms={self._cfg.loop_ms}",
            ]
            try:
                proc = self._popen_fn(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
            except OSError as exc:
                self._set_error(f"failed to start nvidia-smi: {exc}", clear_gpus=True, restarts=restarts)
                if self._stop_event.wait(backoff):
                    break
                backoff = min(self._cfg.restart_backoff_max, backoff * 2.0)
                continue

            self._proc = proc
            last_msg, got_samples = self._consume_stream(proc, plan, restarts)
            self._proc = None
            rc = proc.poll()
            if rc is None:
                self._terminate_proc(proc)
                rc = proc.poll()

            if self._stop_event.is_set():
                break

            if got_samples:
                backoff = self._cfg.restart_backoff_min

            err_msg = last_msg or f"nvidia-smi exited with code {rc}"
            # If no GPU exists, clear stale GPUs immediately; otherwise keep last metrics briefly until stale_seconds.
            clear = "no devices" in err_msg.lower() or "has failed" in err_msg.lower()
            self._set_error(err_msg, clear_gpus=clear, restarts=restarts)
            if self._stop_event.wait(backoff):
                break
            backoff = min(self._cfg.restart_backoff_max, backoff * 2.0)

    def _consume_stream(self, proc: Any, plan: QueryPlan, restarts: int) -> tuple[str, bool]:
        batch: dict[str, dict[str, Any]] = {}
        batch_ts: str | None = None
        last_non_csv = ""
        got_samples = False
        stdout = proc.stdout
        if stdout is None:
            return "nvidia-smi stdout unavailable", False

        while not self._stop_event.is_set():
            line = stdout.readline()
            if line == "":
                break
            parsed = parse_gpu_csv_line(line, plan, self._cfg.instance_key)
            if parsed is None:
                s = line.strip()
                if s:
                    last_non_csv = s
                continue

            # Flush previous incomplete batch if a new sample cycle began
            if batch and (
                parsed.inst_key in batch
                or (parsed.timestamp is not None and batch_ts is not None and parsed.timestamp != batch_ts)
            ):
                self._publish_batch(batch, alive=True, restarts=restarts)
                got_samples = True
                batch = {}

            batch[parsed.inst_key] = parsed.metrics
            batch_ts = parsed.timestamp

            expected = parsed.count if parsed.count and parsed.count > 0 else 1
            if len(batch) >= expected:
                self._publish_batch(batch, alive=True, restarts=restarts)
                got_samples = True
                batch = {}
                batch_ts = None

        if batch and not self._stop_event.is_set():
            self._publish_batch(batch, alive=False, restarts=restarts)
            got_samples = True
        return last_non_csv, got_samples
