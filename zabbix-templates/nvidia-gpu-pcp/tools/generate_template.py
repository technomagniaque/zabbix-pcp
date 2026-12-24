#!/usr/bin/env python3
"""Deterministic generator for NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2."""
from __future__ import annotations

import argparse
import pathlib
import sys
import uuid
import yaml

NS = uuid.UUID("7f3b9c4a-4e82-4a1d-9b3e-2d1c0a9f8e77")
EXPORT_VERSION = "7.0"
TEMPLATE_NAME = "NVIDIA GPU by PCP nvidia-smi PMDA and Zabbix agent 2"
TEMPLATE_HOST_ACTIVE = f"{TEMPLATE_NAME} active"
TEMPLATE_NAME_ACTIVE = f"{TEMPLATE_NAME} (active)"
GROUP_NAME = "Templates/Operating systems"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "template_nvidia_gpu_pcp_agent2.yaml"
OUT_PATH_ACTIVE = ROOT / "template_nvidia_gpu_pcp_agent2_active.yaml"

FAST_MASTER = "pcp.fetch[nvidiasmi-fast]"
SLOW_MASTER = "pcp.fetch[nvidiasmi-slow]"

JS_GPU_DISCOVERY = """
var d = JSON.parse(value);
var m = d.metrics || {};
var names = m['nvidiasmi.gpu.name'] || {};
var uuids = m['nvidiasmi.gpu.uuid'] || {};
var idxs = m['nvidiasmi.gpu.index'] || {};
var seen = {};
Object.keys(names).forEach(function (k) { seen[k] = 1; });
Object.keys(uuids).forEach(function (k) { seen[k] = 1; });
Object.keys(idxs).forEach(function (k) { seen[k] = 1; });
return JSON.stringify(Object.keys(seen).sort().map(function (inst) {
  return {
    '{#GPU.INST}': inst,
    '{#GPU.NAME}': String(names[inst] || inst),
    '{#GPU.UUID}': String(uuids[inst] || inst),
    '{#GPU.INDEX}': idxs[inst] !== undefined ? String(idxs[inst]) : inst
  };
}));
"""

JS_VRAM_PCT = """
var d = JSON.parse(value);
var m = d.metrics || {};
var used = (m['nvidiasmi.gpu.memory.used'] || {})['{#GPU.INST}'];
var total = (m['nvidiasmi.gpu.memory.total'] || {})['{#GPU.INST}'];
if (used === undefined || !total || total <= 0) {
  throw 'VRAM metrics absent';
}
return Math.round((used / total) * 10000) / 100;
"""


def uid(seed: str, *, active: bool = False) -> str:
    actual = f"active:{seed}" if active else seed
    raw = bytearray(uuid.uuid5(NS, actual).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


def ref(key: str, template_name: str = TEMPLATE_NAME) -> str:
    return f"/{template_name}/{key}"


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def jp(path: str, discard: bool = True) -> dict:
    s: dict = {"type": "JSONPATH", "parameters": [path]}
    if discard:
        s["error_handler"] = "DISCARD_VALUE"
    return s


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code.strip()]}


def js_or_discard(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"}]


def heartbeat(period: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}


def dep_ref(tr: dict) -> dict:
    return {"name": tr["name"], "expression": tr["expression"]}


def dep_item(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$NVGPU.HISTORY.FAST}",
    trends: str = "{$NVGPU.TRENDS}",
    comp: str = "gpu",
    triggers: list[dict] | None = None,
    active: bool = False,
) -> dict:
    it: dict = {
        "uuid": uid(f"item:{key}", active=active),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "value_type": value_type,
        "history": history,
        "trends": "0" if value_type in ("TEXT", "CHAR") else trends,
        "description": description,
        "master_item": {"key": master_key},
        "preprocessing": pre,
        "tags": tags(("component", comp), ("collector", "pcp")),
    }
    if units:
        it["units"] = units
    if triggers:
        it["triggers"] = triggers
    return it


def proto(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$NVGPU.HISTORY.FAST}",
    comp: str = "gpu",
    triggers: list[dict] | None = None,
    active: bool = False,
) -> dict:
    p: dict = {
        "uuid": uid(f"proto:{key}", active=active),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "value_type": value_type,
        "history": history,
        "trends": "0" if value_type in ("TEXT", "CHAR") else "{$NVGPU.TRENDS}",
        "description": description,
        "master_item": {"key": master_key},
        "preprocessing": pre,
        "tags": tags(("component", comp), ("collector", "pcp"), ("gpu", "{#GPU.INST}")),
    }
    if units:
        p["units"] = units
    if triggers:
        p["trigger_prototypes"] = triggers
    return p


def trig(
    seed: str,
    name: str,
    expr: str,
    prio: str,
    desc: str,
    *,
    opdata: str = "{ITEM.LASTVALUE1}",
    scope: str = "availability",
    deps: list[dict] | None = None,
    manual_close: bool = False,
    active: bool = False,
) -> dict:
    t: dict = {
        "uuid": uid(f"trigger:{seed}", active=active),
        "expression": expr,
        "name": name,
        "opdata": opdata,
        "priority": prio,
        "description": desc,
        "tags": [{"tag": "scope", "value": scope}],
    }
    if deps:
        t["dependencies"] = deps
    if manual_close:
        t["manual_close"] = "YES"
    return t


def build(*, active: bool = False) -> dict:
    thost = TEMPLATE_HOST_ACTIVE if active else TEMPLATE_NAME
    tname = TEMPLATE_NAME_ACTIVE if active else TEMPLATE_NAME
    master_type = "ZABBIX_ACTIVE" if active else "ZABBIX_PASSIVE"

    def u(seed: str) -> str:
        return uid(seed, active=active)

    def r(key: str) -> str:
        return ref(key, thost)

    def mk_trig(
        seed: str,
        name: str,
        expr: str,
        prio: str,
        desc: str,
        *,
        opdata: str = "{ITEM.LASTVALUE1}",
        scope: str = "availability",
        deps: list[dict] | None = None,
        manual_close: bool = False,
    ) -> dict:
        return trig(
            seed, name, expr, prio, desc,
            opdata=opdata, scope=scope, deps=deps, manual_close=manual_close, active=active,
        )

    def mk_dep(
        key: str,
        name: str,
        master_key: str,
        pre: list[dict],
        description: str,
        *,
        units: str = "",
        value_type: str = "FLOAT",
        history: str = "{$NVGPU.HISTORY.FAST}",
        trends: str = "{$NVGPU.TRENDS}",
        comp: str = "gpu",
        triggers: list[dict] | None = None,
    ) -> dict:
        return dep_item(
            key, name, master_key, pre, description,
            units=units, value_type=value_type, history=history, trends=trends,
            comp=comp, triggers=triggers, active=active,
        )

    def mk_proto(
        key: str,
        name: str,
        master_key: str,
        pre: list[dict],
        description: str,
        *,
        units: str = "",
        value_type: str = "FLOAT",
        history: str = "{$NVGPU.HISTORY.FAST}",
        comp: str = "gpu",
        triggers: list[dict] | None = None,
    ) -> dict:
        return proto(
            key, name, master_key, pre, description,
            units=units, value_type=value_type, history=history,
            comp=comp, triggers=triggers, active=active,
        )

    tr_pmcd = mk_trig(
        "pmcd_down",
        "NVIDIA GPU: pmcd unreachable by Agent 2 plugin",
        f"max({r('nvidiasmi.collector.pmcd.ok')},30s)=0",
        "HIGH",
        "zabbix-agent2-plugin-pcp cannot reach local pmcd.",
        opdata="pmcd_ok={ITEM.LASTVALUE1}",
    )
    tr_coll_down = mk_trig(
        "collector_down",
        "NVIDIA GPU: nvidiasmi PMDA collector down or no GPU present",
        f"last({r('nvidiasmi.collector.pmcd.ok')})=1 and max({r('nvidiasmi.collector.up')},{{$NVGPU.NODATA.TIME}})=0",
        "HIGH",
        "The persistent nvidia-smi process inside the nvidiasmi PMDA is stopped, stale, or reports no GPU.",
        opdata="collector_up={ITEM.LASTVALUE1}",
        deps=[dep_ref(tr_pmcd)],
    )
    tr_coll_stale = mk_trig(
        "collector_stale",
        "NVIDIA GPU: nvidiasmi PMDA sample data stale",
        f"last({r('nvidiasmi.collector.pmcd.ok')})=1 and min({r('nvidiasmi.collector.age')},{{$NVGPU.NODATA.TIME}})>{{$NVGPU.COLLECTOR.MAX_AGE}}",
        "HIGH",
        "Last nvidia-smi sample age exceeded {$NVGPU.COLLECTOR.MAX_AGE} seconds (collector stalled).",
        opdata="age={ITEM.LASTVALUE1}s",
        scope="performance",
        deps=[dep_ref(tr_pmcd), dep_ref(tr_coll_down)],
    )
    tr_restarts = mk_trig(
        "collector_restarts",
        "NVIDIA GPU: persistent nvidia-smi process restarted",
        f"change({r('nvidiasmi.collector.restarts')})>0",
        "INFO",
        "The persistent nvidia-smi subprocess exited and was restarted by the nvidiasmi PMDA.",
        opdata="restarts={ITEM.LASTVALUE1}",
        deps=[dep_ref(tr_pmcd)],
    )

    items: list[dict] = [
        {
            "uuid": u(f"item:{FAST_MASTER}"),
            "name": "NVIDIA GPU (1s): Fast metrics JSON",
            "type": master_type,
            "key": FAST_MASTER,
            "delay": "{$NVGPU.FAST.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling nvidiasmi-fast PCP profile via zabbix-agent2-plugin-pcp.",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        {
            "uuid": u(f"item:{SLOW_MASTER}"),
            "name": "NVIDIA GPU (30s): Slow metrics JSON",
            "type": master_type,
            "key": SLOW_MASTER,
            "delay": "{$NVGPU.SLOW.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling nvidiasmi-slow PCP profile (inventory, power limits, ECC, compute apps).",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        mk_dep(
            "nvidiasmi.collector.pmcd.ok",
            "NVIDIA GPU: pmcd connection OK",
            FAST_MASTER,
            [jp("$.pmcd_ok", discard=False)],
            "1 when zabbix-agent2-plugin-pcp fetches successfully from pmcd, 0 otherwise.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_pmcd],
        ),
        mk_dep(
            "nvidiasmi.collector.up",
            "NVIDIA GPU: nvidiasmi collector active",
            FAST_MASTER,
            [jp("$.metrics['nvidiasmi.collector.up']")],
            "1 when persistent nvidia-smi process is alive and producing fresh samples.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_coll_down],
        ),
        mk_dep(
            "nvidiasmi.collector.gpu_present",
            "NVIDIA GPU: GPU hardware present",
            FAST_MASTER,
            [jp("$.metrics['nvidiasmi.collector.gpu_present']")],
            "1 when at least one NVIDIA GPU is visible to nvidia-smi, 0 otherwise.",
            value_type="UNSIGNED",
            comp="health",
        ),
        mk_dep(
            "nvidiasmi.collector.age",
            "NVIDIA GPU: Collector sample age",
            FAST_MASTER,
            [jp("$.metrics['nvidiasmi.collector.age']")],
            "Elapsed seconds since the last nvidia-smi sample arrived.",
            units="s",
            comp="health",
            triggers=[tr_coll_stale],
        ),
        mk_dep(
            "nvidiasmi.numcards",
            "NVIDIA GPU: Detected GPU count",
            FAST_MASTER,
            [jp("$.metrics['nvidiasmi.numcards']")],
            "Number of NVIDIA GPUs currently reported by nvidiasmi PMDA.",
            value_type="UNSIGNED",
            comp="inventory",
        ),
        mk_dep(
            "nvidiasmi.driver_version",
            "NVIDIA GPU: Driver version",
            SLOW_MASTER,
            [jp("$.metrics['nvidiasmi.driver_version']")],
            "Installed NVIDIA kernel/display driver version.",
            value_type="CHAR",
            history="{$NVGPU.HISTORY.SLOW}",
            comp="inventory",
        ),
        mk_dep(
            "nvidiasmi.collector.restarts",
            "NVIDIA GPU: Collector subprocess restarts",
            SLOW_MASTER,
            [jp("$.metrics['nvidiasmi.collector.restarts']")],
            "Cumulative restarts of the persistent nvidia-smi subprocess.",
            value_type="UNSIGNED",
            history="{$NVGPU.HISTORY.SLOW}",
            comp="health",
            triggers=[tr_restarts],
        ),
        mk_dep(
            "nvidiasmi.collector.samples",
            "NVIDIA GPU: Collector sample batches",
            SLOW_MASTER,
            [jp("$.metrics['nvidiasmi.collector.samples']")],
            "Total sample batches processed by the nvidiasmi PMDA.",
            value_type="UNSIGNED",
            history="{$NVGPU.HISTORY.SLOW}",
            comp="health",
        ),
        mk_dep(
            "nvidiasmi.collector.last_error",
            "NVIDIA GPU: Collector last error",
            SLOW_MASTER,
            [jp("$.metrics['nvidiasmi.collector.last_error']")],
            "Latest collector error string (empty when healthy).",
            value_type="TEXT",
            history="{$NVGPU.HISTORY.SLOW}",
            comp="health",
        ),
    ]

    g = "{#GPU.INST}"
    g_label = "GPU {#GPU.INDEX} ({#GPU.NAME})"
    base_deps = [dep_ref(tr_pmcd), dep_ref(tr_coll_down)]

    tr_missing = mk_trig(
        "gpu_missing",
        f"NVIDIA {g_label}: GPU disappeared from nvidia-smi",
        f"nodata({r(f'nvidiasmi.gpu.index[{g}]')},{{$NVGPU.NODATA.TIME}})=1",
        "HIGH",
        "This previously discovered NVIDIA GPU stopped reporting samples while the collector remained active.",
        opdata="nodata",
        deps=base_deps,
    )
    tr_temp_crit = mk_trig(
        "gpu_temp_crit",
        f"NVIDIA {g_label}: Core temperature critical (>{'{$NVGPU.TEMP.CRIT}'} °C)",
        f"min({r(f'nvidiasmi.gpu.temperature.gpu[{g}]')},1m)>{{$NVGPU.TEMP.CRIT}}",
        "HIGH",
        "GPU core temperature exceeded {$NVGPU.TEMP.CRIT} °C for 1 minute.",
        opdata="{ITEM.LASTVALUE1} °C",
        scope="performance",
        deps=base_deps,
    )
    tr_temp_warn = mk_trig(
        "gpu_temp_warn",
        f"NVIDIA {g_label}: Core temperature elevated (>{'{$NVGPU.TEMP.WARN}'} °C)",
        f"min({r(f'nvidiasmi.gpu.temperature.gpu[{g}]')},1m)>{{$NVGPU.TEMP.WARN}}",
        "WARNING",
        "GPU core temperature exceeded {$NVGPU.TEMP.WARN} °C for 1 minute.",
        opdata="{ITEM.LASTVALUE1} °C",
        scope="performance",
        deps=[dep_ref(tr_temp_crit)] + base_deps,
    )
    tr_mtemp_crit = mk_trig(
        "mem_temp_crit",
        f"NVIDIA {g_label}: Memory temperature critical (>{'{$NVGPU.MEM_TEMP.CRIT}'} °C)",
        f"min({r(f'nvidiasmi.gpu.temperature.memory[{g}]')},1m)>{{$NVGPU.MEM_TEMP.CRIT}}",
        "HIGH",
        "GPU memory temperature exceeded {$NVGPU.MEM_TEMP.CRIT} °C for 1 minute.",
        opdata="{ITEM.LASTVALUE1} °C",
        scope="performance",
        deps=base_deps,
    )
    tr_mtemp_warn = mk_trig(
        "mem_temp_warn",
        f"NVIDIA {g_label}: Memory temperature elevated (>{'{$NVGPU.MEM_TEMP.WARN}'} °C)",
        f"min({r(f'nvidiasmi.gpu.temperature.memory[{g}]')},1m)>{{$NVGPU.MEM_TEMP.WARN}}",
        "WARNING",
        "GPU memory temperature exceeded {$NVGPU.MEM_TEMP.WARN} °C for 1 minute.",
        opdata="{ITEM.LASTVALUE1} °C",
        scope="performance",
        deps=[dep_ref(tr_mtemp_crit)] + base_deps,
    )
    tr_therm_throttle = mk_trig(
        "thermal_throttle",
        f"NVIDIA {g_label}: Thermal throttling active",
        f"max({r(f'nvidiasmi.gpu.throttle.hw_thermal_slowdown[{g}]')},15s)=1 or max({r(f'nvidiasmi.gpu.throttle.sw_thermal_slowdown[{g}]')},15s)=1",
        "HIGH",
        "GPU clocks were reduced due to hardware or software thermal slowdown.",
        opdata="hw={ITEM.LASTVALUE1} sw={ITEM.LASTVALUE2}",
        scope="performance",
        deps=base_deps,
    )
    tr_power_throttle = mk_trig(
        "power_brake_throttle",
        f"NVIDIA {g_label}: Hardware power brake / slowdown active",
        f"max({r(f'nvidiasmi.gpu.throttle.hw_power_brake_slowdown[{g}]')},15s)=1 or max({r(f'nvidiasmi.gpu.throttle.hw_slowdown[{g}]')},15s)=1",
        "HIGH",
        "GPU reported hardware slowdown or external power brake assertion.",
        opdata="brake={ITEM.LASTVALUE1} hw={ITEM.LASTVALUE2}",
        scope="performance",
        deps=base_deps,
    )
    tr_sw_power_cap = mk_trig(
        "sw_power_cap",
        f"NVIDIA {g_label}: Sustained software power-cap throttling",
        f"min({r(f'nvidiasmi.gpu.throttle.sw_power_cap[{g}]')},5m)=1",
        "INFO",
        "GPU stayed continuously at its software power limit for 5 minutes.",
        opdata="sw_power_cap={ITEM.LASTVALUE1}",
        scope="performance",
        deps=base_deps,
    )
    tr_vram_crit = mk_trig(
        "vram_crit",
        f"NVIDIA {g_label}: VRAM usage critical (>{'{$NVGPU.VRAM.CRIT}'}%)",
        f"min({r(f'nvidiasmi.gpu.memory.used.pct[{g}]')},1m)>{{$NVGPU.VRAM.CRIT}}",
        "HIGH",
        "GPU framebuffer memory usage exceeded {$NVGPU.VRAM.CRIT}% for 1 minute.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=base_deps,
    )
    tr_vram_warn = mk_trig(
        "vram_warn",
        f"NVIDIA {g_label}: VRAM usage high (>{'{$NVGPU.VRAM.WARN}'}%)",
        f"min({r(f'nvidiasmi.gpu.memory.used.pct[{g}]')},1m)>{{$NVGPU.VRAM.WARN}}",
        "WARNING",
        "GPU framebuffer memory usage exceeded {$NVGPU.VRAM.WARN}% for 1 minute.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=[dep_ref(tr_vram_crit)] + base_deps,
    )
    tr_ecc_uncorr = mk_trig(
        "ecc_uncorrected",
        f"NVIDIA {g_label}: Uncorrectable ECC memory errors detected",
        f"last({r(f'nvidiasmi.gpu.ecc.uncorrected_volatile[{g}]')})>0",
        "DISASTER",
        "Uncorrectable double-bit volatile ECC errors occurred on GPU memory.",
        opdata="uncorrected={ITEM.LASTVALUE1}",
        scope="availability",
        # No collector dependency: this item comes from the slow fetch, so a stopped
        # fast collector must not mute a hardware memory-error alert.
        deps=[],
        manual_close=True,
    )
    tr_ecc_corr = mk_trig(
        "ecc_corrected_burst",
        f"NVIDIA {g_label}: Corrected ECC errors increasing",
        f"change({r(f'nvidiasmi.gpu.ecc.corrected_volatile[{g}]')})>{{$NVGPU.ECC.CORR.WARN}}",
        "WARNING",
        "Single-bit corrected ECC error count jumped by more than {$NVGPU.ECC.CORR.WARN} in a single interval.",
        opdata="corrected={ITEM.LASTVALUE1}",
        scope="availability",
        deps=base_deps,
    )

    gpu_protos: list[dict] = [
        # Fast (1s) prototypes
        mk_proto(f"nvidiasmi.gpu.index[{g}]", f"NVIDIA {g_label}: Index", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.index']['{g}']")],
                 "Zero-based NVIDIA GPU index.", value_type="UNSIGNED", comp="inventory", triggers=[tr_missing]),
        mk_proto(f"nvidiasmi.gpu.uuid[{g}]", f"NVIDIA {g_label}: UUID", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.uuid']['{g}']"), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
                 "Immutable NVIDIA GPU UUID.", value_type="CHAR", comp="inventory"),
        mk_proto(f"nvidiasmi.gpu.name[{g}]", f"NVIDIA {g_label}: Model name", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.name']['{g}']"), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
                 "Official NVIDIA GPU product name.", value_type="CHAR", comp="inventory"),
        mk_proto(f"nvidiasmi.gpu.utilization.gpu[{g}]", f"NVIDIA {g_label} (1s): GPU utilization", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.utilization.gpu']['{g}']")],
                 "GPU compute engine utilization percentage.", units="%"),
        mk_proto(f"nvidiasmi.gpu.utilization.memory[{g}]", f"NVIDIA {g_label} (1s): Memory utilization", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.utilization.memory']['{g}']")],
                 "GPU memory controller bandwidth utilization percentage.", units="%"),
        mk_proto(f"nvidiasmi.gpu.utilization.encoder[{g}]", f"NVIDIA {g_label} (1s): Encoder utilization", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.utilization.encoder']['{g}']")],
                 "NVENC hardware video encoder utilization percentage.", units="%"),
        mk_proto(f"nvidiasmi.gpu.utilization.decoder[{g}]", f"NVIDIA {g_label} (1s): Decoder utilization", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.utilization.decoder']['{g}']")],
                 "NVDEC hardware video decoder utilization percentage.", units="%"),
        mk_proto(f"nvidiasmi.gpu.memory.total[{g}]", f"NVIDIA {g_label}: VRAM total", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.memory.total']['{g}']"), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
                 "Total GPU framebuffer memory in bytes.", units="B", value_type="UNSIGNED", comp="memory"),
        mk_proto(f"nvidiasmi.gpu.memory.used[{g}]", f"NVIDIA {g_label} (1s): VRAM used", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.memory.used']['{g}']")],
                 "Allocated GPU framebuffer memory in bytes.", units="B", value_type="UNSIGNED", comp="memory"),
        mk_proto(f"nvidiasmi.gpu.memory.free[{g}]", f"NVIDIA {g_label} (1s): VRAM free", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.memory.free']['{g}']")],
                 "Free GPU framebuffer memory in bytes.", units="B", value_type="UNSIGNED", comp="memory"),
        mk_proto(f"nvidiasmi.gpu.memory.used.pct[{g}]", f"NVIDIA {g_label} (1s): VRAM used %", FAST_MASTER,
                 js_or_discard(JS_VRAM_PCT),
                 "Percentage of total GPU framebuffer memory currently allocated.",
                 units="%", comp="memory", triggers=[tr_vram_crit, tr_vram_warn]),
        mk_proto(f"nvidiasmi.gpu.temperature.gpu[{g}]", f"NVIDIA {g_label} (1s): Core temperature", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.temperature.gpu']['{g}']")],
                 "GPU core temperature in degrees Celsius.", units="°C", comp="temperature",
                 triggers=[tr_temp_crit, tr_temp_warn]),
        mk_proto(f"nvidiasmi.gpu.temperature.memory[{g}]", f"NVIDIA {g_label} (1s): Memory temperature", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.temperature.memory']['{g}']")],
                 "GPU memory temperature in degrees Celsius (discarded when not supported).",
                 units="°C", comp="temperature", triggers=[tr_mtemp_crit, tr_mtemp_warn]),
        mk_proto(f"nvidiasmi.gpu.temperature.tlimit[{g}]", f"NVIDIA {g_label} (1s): Thermal margin (tlimit)", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.temperature.tlimit']['{g}']")],
                 "Headroom to thermal slowdown limit in degrees Celsius when supported.",
                 units="°C", comp="temperature"),
        mk_proto(f"nvidiasmi.gpu.fan_speed[{g}]", f"NVIDIA {g_label} (1s): Fan speed", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.fan_speed']['{g}']")],
                 "GPU fan speed percentage (omitted on laptop/fanless GPUs reporting [N/A]).",
                 units="%", comp="cooling"),
        mk_proto(f"nvidiasmi.gpu.power.draw[{g}]", f"NVIDIA {g_label} (1s): Power draw", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.power.draw']['{g}']")],
                 "Instantaneous GPU power draw in watts.", units="W", comp="power"),
        mk_proto(f"nvidiasmi.gpu.clocks.graphics[{g}]", f"NVIDIA {g_label} (1s): Graphics clock", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.graphics']['{g}']")],
                 "Current graphics clock frequency in MHz.", units="MHz", value_type="UNSIGNED", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.clocks.sm[{g}]", f"NVIDIA {g_label} (1s): SM clock", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.sm']['{g}']")],
                 "Current streaming multiprocessor clock frequency in MHz.", units="MHz", value_type="UNSIGNED", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.clocks.memory[{g}]", f"NVIDIA {g_label} (1s): Memory clock", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.memory']['{g}']")],
                 "Current GPU memory clock frequency in MHz.", units="MHz", value_type="UNSIGNED", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.clocks.video[{g}]", f"NVIDIA {g_label} (1s): Video clock", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.video']['{g}']")],
                 "Current NVENC/NVDEC video clock frequency in MHz.", units="MHz", value_type="UNSIGNED", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.pstate[{g}]", f"NVIDIA {g_label} (1s): Performance state (P-state)", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pstate']['{g}']")],
                 "Numeric NVIDIA performance state (0=P0 max perf .. 15=idle).", value_type="UNSIGNED", comp="power"),
        mk_proto(f"nvidiasmi.gpu.pcie.gen_current[{g}]", f"NVIDIA {g_label} (1s): PCIe link gen", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pcie.gen_current']['{g}']")],
                 "Current negotiated PCIe link generation.", value_type="UNSIGNED", comp="pcie"),
        mk_proto(f"nvidiasmi.gpu.pcie.width_current[{g}]", f"NVIDIA {g_label} (1s): PCIe link width", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pcie.width_current']['{g}']")],
                 "Current negotiated PCIe lane count.", value_type="UNSIGNED", comp="pcie"),
        mk_proto(f"nvidiasmi.gpu.throttle.active_mask[{g}]", f"NVIDIA {g_label} (1s): Throttle active mask", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.active_mask']['{g}']")],
                 "Raw bitmask of active NVIDIA clock event/throttle reasons.", value_type="UNSIGNED", comp="throttle"),
        mk_proto(f"nvidiasmi.gpu.throttle.sw_power_cap[{g}]", f"NVIDIA {g_label} (1s): Throttle SW power cap", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.sw_power_cap']['{g}']")],
                 "1 when software power cap throttling is active.", value_type="UNSIGNED", comp="throttle",
                 triggers=[tr_sw_power_cap]),
        mk_proto(f"nvidiasmi.gpu.throttle.hw_slowdown[{g}]", f"NVIDIA {g_label} (1s): Throttle HW slowdown", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.hw_slowdown']['{g}']")],
                 "1 when hardware slowdown is active.", value_type="UNSIGNED", comp="throttle"),
        mk_proto(f"nvidiasmi.gpu.throttle.hw_thermal_slowdown[{g}]", f"NVIDIA {g_label} (1s): Throttle HW thermal", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.hw_thermal_slowdown']['{g}']")],
                 "1 when hardware thermal slowdown is active.", value_type="UNSIGNED", comp="throttle",
                 triggers=[tr_therm_throttle]),
        mk_proto(f"nvidiasmi.gpu.throttle.sw_thermal_slowdown[{g}]", f"NVIDIA {g_label} (1s): Throttle SW thermal", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.sw_thermal_slowdown']['{g}']")],
                 "1 when software thermal slowdown is active.", value_type="UNSIGNED", comp="throttle"),
        mk_proto(f"nvidiasmi.gpu.throttle.hw_power_brake_slowdown[{g}]", f"NVIDIA {g_label} (1s): Throttle HW power brake", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.hw_power_brake_slowdown']['{g}']")],
                 "1 when hardware power brake slowdown is active.", value_type="UNSIGNED", comp="throttle",
                 triggers=[tr_power_throttle]),
        mk_proto(f"nvidiasmi.gpu.throttle.board_limit[{g}]", f"NVIDIA {g_label} (1s): Throttle board limit", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.board_limit']['{g}']")],
                 "1 when board power/voltage limit throttling is active.", value_type="UNSIGNED", comp="throttle"),
        mk_proto(f"nvidiasmi.gpu.throttle.reliability[{g}]", f"NVIDIA {g_label} (1s): Throttle voltage reliability", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.throttle.reliability']['{g}']")],
                 "1 when reliability voltage limit throttling is active.", value_type="UNSIGNED", comp="throttle"),
        mk_proto(f"nvidiasmi.gpu.display_active[{g}]", f"NVIDIA {g_label} (1s): Display active", FAST_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.display_active']['{g}']")],
                 "1 when a display is initialized on this GPU.", value_type="UNSIGNED", comp="inventory"),

        # Slow (30s) prototypes
        mk_proto(f"nvidiasmi.gpu.pci_bus_id[{g}]", f"NVIDIA {g_label} (30s): PCI bus ID", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pci_bus_id']['{g}']"), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
                 "PCI bus ID in domain:bus:device.function hex format.", value_type="CHAR",
                 history="{$NVGPU.HISTORY.SLOW}", comp="inventory"),
        mk_proto(f"nvidiasmi.gpu.vbios_version[{g}]", f"NVIDIA {g_label} (30s): VBIOS version", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.vbios_version']['{g}']"), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
                 "Video BIOS version string.", value_type="CHAR", history="{$NVGPU.HISTORY.SLOW}", comp="inventory"),
        mk_proto(f"nvidiasmi.gpu.memory.reserved[{g}]", f"NVIDIA {g_label} (30s): VRAM reserved", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.memory.reserved']['{g}']")],
                 "Driver/firmware reserved GPU memory in bytes.", units="B", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="memory"),
        mk_proto(f"nvidiasmi.gpu.power.effective_limit[{g}]", f"NVIDIA {g_label} (30s): Effective power limit", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.power.effective_limit']['{g}']")],
                 "Effective GPU power limit in watts (power.limit or enforced.power.limit).",
                 units="W", history="{$NVGPU.HISTORY.SLOW}", comp="power"),
        mk_proto(f"nvidiasmi.gpu.power.max_limit[{g}]", f"NVIDIA {g_label} (30s): Max power limit", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.power.max_limit']['{g}']")],
                 "Maximum configurable GPU power limit in watts.",
                 units="W", history="{$NVGPU.HISTORY.SLOW}", comp="power"),
        mk_proto(f"nvidiasmi.gpu.clocks.max_graphics[{g}]", f"NVIDIA {g_label} (30s): Max graphics clock", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.max_graphics']['{g}']")],
                 "Maximum boost graphics clock frequency in MHz.", units="MHz", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.clocks.max_memory[{g}]", f"NVIDIA {g_label} (30s): Max memory clock", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.clocks.max_memory']['{g}']")],
                 "Maximum memory clock frequency in MHz.", units="MHz", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="clocks"),
        mk_proto(f"nvidiasmi.gpu.pcie.gen_max[{g}]", f"NVIDIA {g_label} (30s): PCIe max gen", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pcie.gen_max']['{g}']")],
                 "Maximum PCIe link generation supported.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="pcie"),
        mk_proto(f"nvidiasmi.gpu.pcie.width_max[{g}]", f"NVIDIA {g_label} (30s): PCIe max width", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.pcie.width_max']['{g}']")],
                 "Maximum PCIe link width supported.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="pcie"),
        mk_proto(f"nvidiasmi.gpu.ecc.mode[{g}]", f"NVIDIA {g_label} (30s): ECC mode", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.ecc.mode']['{g}']")],
                 "Current ECC memory mode (Enabled/Disabled) when supported.", value_type="CHAR",
                 history="{$NVGPU.HISTORY.SLOW}", comp="memory"),
        mk_proto(f"nvidiasmi.gpu.ecc.corrected_volatile[{g}]", f"NVIDIA {g_label} (30s): ECC corrected (volatile)", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.ecc.corrected_volatile']['{g}']")],
                 "Single-bit corrected volatile ECC errors since boot.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="memory", triggers=[tr_ecc_corr]),
        mk_proto(f"nvidiasmi.gpu.ecc.uncorrected_volatile[{g}]", f"NVIDIA {g_label} (30s): ECC uncorrected (volatile)", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.ecc.uncorrected_volatile']['{g}']")],
                 "Double-bit uncorrected volatile ECC errors since boot.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="memory", triggers=[tr_ecc_uncorr]),
        mk_proto(f"nvidiasmi.gpu.persistence_mode[{g}]", f"NVIDIA {g_label} (30s): Persistence mode", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.persistence_mode']['{g}']")],
                 "1 when nvidia-smi persistence mode is Enabled.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="inventory"),
        mk_proto(f"nvidiasmi.gpu.compute_processes[{g}]", f"NVIDIA {g_label} (30s): Compute processes", SLOW_MASTER,
                 [jp(f"$.metrics['nvidiasmi.gpu.compute_processes']['{g}']")],
                 "Active compute process PIDs on this GPU.", value_type="UNSIGNED",
                 history="{$NVGPU.HISTORY.SLOW}", comp="gpu"),
    ]

    graph_protos = [
        {
            "uuid": u("graph:util_power"),
            "name": f"NVIDIA {g_label}: Utilization & Power",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": thost, "key": f"nvidiasmi.gpu.utilization.gpu[{g}]"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": thost, "key": f"nvidiasmi.gpu.utilization.memory[{g}]"}},
                {"sortorder": "2", "color": "F63100", "item": {"host": thost, "key": f"nvidiasmi.gpu.power.draw[{g}]"}},
            ],
        },
        {
            "uuid": u("graph:temps"),
            "name": f"NVIDIA {g_label}: Temperatures",
            "graph_items": [
                {"color": "F63100", "item": {"host": thost, "key": f"nvidiasmi.gpu.temperature.gpu[{g}]"}},
                {"sortorder": "1", "color": "FFA059", "item": {"host": thost, "key": f"nvidiasmi.gpu.temperature.memory[{g}]"}},
            ],
        },
        {
            "uuid": u("graph:clocks"),
            "name": f"NVIDIA {g_label}: Clocks",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": thost, "key": f"nvidiasmi.gpu.clocks.graphics[{g}]"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": thost, "key": f"nvidiasmi.gpu.clocks.memory[{g}]"}},
                {"sortorder": "2", "color": "A54F10", "item": {"host": thost, "key": f"nvidiasmi.gpu.clocks.video[{g}]"}},
            ],
        },
        {
            "uuid": u("graph:vram"),
            "name": f"NVIDIA {g_label}: VRAM Usage",
            "graph_items": [
                {"color": "2774A4", "item": {"host": thost, "key": f"nvidiasmi.gpu.memory.used[{g}]"}},
                {"sortorder": "1", "color": "1A7C11", "item": {"host": thost, "key": f"nvidiasmi.gpu.memory.total[{g}]"}},
            ],
        },
    ]

    discovery_rules = [
        {
            "uuid": u("lld:nvidia_gpus"),
            "name": "NVIDIA GPU discovery",
            "type": "DEPENDENT",
            "key": "nvidiasmi.gpu.discovery",
            "delay": "0",
            "lifetime": "{$NVGPU.LLD.LIFETIME}",
            "enabled_lifetime_type": "DISABLE_NEVER",
            "description": "Discovers NVIDIA GPUs from the nvidiasmi PMDA snapshot with index, UUID, and model name.",
            "item_prototypes": gpu_protos,
            "graph_prototypes": graph_protos,
            "master_item": {"key": FAST_MASTER},
            "preprocessing": [js(JS_GPU_DISCOVERY), heartbeat("{$NVGPU.LLD.HEARTBEAT}")],
        }
    ]

    macros = [
        {"macro": "{$NVGPU.FAST.INTERVAL}", "value": "1s", "description": "Polling interval for fast (1s) GPU metrics."},
        {"macro": "{$NVGPU.SLOW.INTERVAL}", "value": "30s", "description": "Polling interval for slow (30s) GPU metrics."},
        {"macro": "{$NVGPU.LLD.HEARTBEAT}", "value": "1h", "description": "Discard-unchanged heartbeat for GPU discovery and static metadata."},
        {"macro": "{$NVGPU.LLD.LIFETIME}", "value": "7d", "description": "Retention period for lost discovered GPUs."},
        {"macro": "{$NVGPU.HISTORY.FAST}", "value": "60d", "description": "History retention for fast (1s) metrics."},
        {"macro": "{$NVGPU.HISTORY.SLOW}", "value": "60d", "description": "History retention for slow (30s) metrics."},
        {"macro": "{$NVGPU.TRENDS}", "value": "1095d", "description": "Trends retention period (3 years)."},
        {"macro": "{$NVGPU.NODATA.TIME}", "value": "30s", "description": "Window before triggering collector down or GPU missing alerts."},
        {"macro": "{$NVGPU.COLLECTOR.MAX_AGE}", "value": "15", "description": "Maximum allowed age (seconds) of the last nvidia-smi sample."},
        {"macro": "{$NVGPU.TEMP.WARN}", "value": "80", "description": "Warning threshold (°C) for GPU core temperature."},
        {"macro": "{$NVGPU.TEMP.CRIT}", "value": "90", "description": "High threshold (°C) for GPU core temperature."},
        {"macro": "{$NVGPU.MEM_TEMP.WARN}", "value": "90", "description": "Warning threshold (°C) for GPU memory temperature."},
        {"macro": "{$NVGPU.MEM_TEMP.CRIT}", "value": "100", "description": "High threshold (°C) for GPU memory temperature."},
        {"macro": "{$NVGPU.VRAM.WARN}", "value": "90", "description": "Warning threshold (%) for GPU VRAM utilization."},
        {"macro": "{$NVGPU.VRAM.CRIT}", "value": "98", "description": "High threshold (%) for GPU VRAM utilization."},
        {"macro": "{$NVGPU.ECC.CORR.WARN}", "value": "5", "description": "Delta threshold per slow interval for corrected volatile ECC errors."},
    ]

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid(f"group:{GROUP_NAME}"), "name": GROUP_NAME}],
            "templates": [
                {
                    "uuid": u(f"template:{TEMPLATE_NAME}"),
                    "template": thost,
                    "name": tname,
                    "description": (
                        "Monitors any NVIDIA GPU via the persistent Python nvidiasmi PCP PMDA and "
                        "zabbix-agent2-plugin-pcp (0 forks/s), including dynamic driver compatibility, "
                        "thermals, clocks, power, PCIe link, throttling reasons, ECC, and compute process counts."
                    ),
                    "vendor": {"name": "technomagniaque", "version": "7.0-1"},
                    "groups": [{"name": GROUP_NAME}],
                    "items": items,
                    "discovery_rules": discovery_rules,
                    "macros": macros,
                    "tags": [
                        {"tag": "class", "value": "hardware"},
                        {"tag": "target", "value": "nvidia-gpu-pcp"},
                        {"tag": "collector", "value": "zabbix-agent2-plugin-pcp"},
                    ],
                }
            ],
        }
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--active", action="store_true", help="Generate/check the active-checks variant")
    ap.add_argument("--all", action="store_true", help="Generate/check both passive and active variants")
    ap.add_argument("--output", type=pathlib.Path, default=None)
    args = ap.parse_args()
    if args.all and (args.active or args.output is not None):
        ap.error("--all cannot be combined with --active or --output")

    targets = (
        [(False, OUT_PATH), (True, OUT_PATH_ACTIVE)]
        if args.all
        else [(args.active, args.output or (OUT_PATH_ACTIVE if args.active else OUT_PATH))]
    )
    for is_active, out_path in targets:
        rendered = yaml.safe_dump(build(active=is_active), sort_keys=False, allow_unicode=True, width=1000)
        if args.check:
            if not out_path.is_file() or out_path.read_text(encoding="utf-8") != rendered:
                print(f"DRIFT: {out_path}", file=sys.stderr)
                return 1
            print(f"OK: {out_path.name} matches generator")
        else:
            out_path.write_text(rendered, encoding="utf-8")
            print(f"Wrote {out_path} ({len(rendered)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
