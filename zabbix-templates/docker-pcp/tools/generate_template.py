#!/usr/bin/env python3
"""Deterministic generator for Docker containers by PCP docker PMDA and Zabbix agent 2."""
from __future__ import annotations

import argparse
import functools
import pathlib
import sys
import uuid
import yaml

NS = uuid.UUID("a4f8c210-7b3d-4c9a-8e12-6d5f4b3a9c01")
EXPORT_VERSION = "7.0"
TEMPLATE_NAME = "Docker containers by PCP docker PMDA and Zabbix agent 2"
TEMPLATE_HOST_ACTIVE = f"{TEMPLATE_NAME} active"
TEMPLATE_NAME_ACTIVE = f"{TEMPLATE_NAME} (active)"
GROUP_NAME = "Templates/Applications"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "template_docker_pcp_agent2.yaml"
OUT_PATH_ACTIVE = ROOT / "template_docker_pcp_agent2_active.yaml"

FAST_MASTER = "pcp.fetch[docker-fast]"
SLOW_MASTER = "pcp.fetch[docker-slow]"

# The name comes from the fast document, so that short-lived containers can be ignored by name. The PCP plugin leaves out a metric
# without any instance: no docker.name while the docker PMDA works means that no container is left. When the PMDA does not work, the
# marker is discarded by the next step and the known containers stay as they are.
JS_CONTAINER_DISCOVERY = """
var d = JSON.parse(value);
var m = d.metrics || {};
var st = m['pmcd.agent.status'];
var ok = st && st.docker !== undefined ? Number(st.docker) === 0 : m['docker.control.timing'] !== undefined;
if (Number(d.pmcd_ok) !== 1 || !ok) {
  return 'unknown: docker PMDA unavailable';
}
var names = m['docker.name'] || {};
return JSON.stringify(Object.keys(names).sort().filter(function (inst) {
  return /^[0-9a-f]{12,}$/.test(inst);
}).map(function (inst) {
  return {
    '{#PCP.INST}': inst,
    '{#CONTAINER.NAME}': String(names[inst]).replace(/^\\//, ''),
    '{#CONTAINER.SHORT_ID}': inst.slice(0, 12)
  };
}));
"""

JS_PMDA_PRESENT = """
var d = JSON.parse(value);
if (Number(d.pmcd_ok) !== 1) {
  throw 'pmcd unreachable';
}
var m = d.metrics || {};
var st = m['pmcd.agent.status'];
if (st && st.docker !== undefined) {
  return Number(st.docker) === 0 ? 1 : 0;
}
return m['docker.control.timing'] !== undefined ? 1 : 0;
"""

JS_PMDA_STATUS = """
var d = JSON.parse(value);
if (Number(d.pmcd_ok) !== 1) {
  throw 'pmcd unreachable';
}
var st = (d.metrics || {})['pmcd.agent.status'];
if (!st || st.docker === undefined) {
  return 255;
}
return Number(st.docker);
"""


# The PMDA gives the bit of the flag instead of 1: 2 for a paused container, 4 for a restarting one (measured with PCP 6.3.8 and 7.2.4).
JS_FLAG = "return Number(value) > 0 ? 1 : 0;"

# When Docker stops, the PMDA repeats its last values for ever, so the rates become 0. The PMDA reads the containers in turn: 0 is usual
# between two rounds. Without a running container nothing moves, and nothing can be said.
JS_COUNTERS_MOVE = """
var d = JSON.parse(value), m = d.metrics || {};
var st = m['pmcd.agent.status'];
var ok = st && st.docker !== undefined ? Number(st.docker) === 0 : m['docker.control.timing'] !== undefined;
if (Number(d.pmcd_ok) !== 1 || !ok) throw 'docker PMDA unavailable';
var sys = m['docker.cpu_stats.system_cpu_usage'] || {}, running = m['docker.running'] || {};
if (Object.keys(sys).some(function (id) { return Number(sys[id]) > 0; })) return 1;
if (!Object.keys(running).some(function (id) { return Number(running[id]) === 1; })) throw 'no running container';
return 0;
"""


def js_container_count(mode: str) -> str:
    return f"""
var d = JSON.parse(value);
if (Number(d.pmcd_ok) !== 1) {{
  throw 'pmcd unreachable';
}}
var m = d.metrics || {{}};
var st = m['pmcd.agent.status'];
var ok = st && st.docker !== undefined ? Number(st.docker) === 0 : m['docker.control.timing'] !== undefined;
if (!ok) {{
  throw 'docker PMDA unavailable';
}}
var running = m['docker.running'] || {{}};
var paused = m['docker.paused'] || {{}};
var restarting = m['docker.restarting'] || {{}};
var ids = Object.keys(running);
var mode = '{mode}';
if (mode === 'total') {{
  return ids.length;
}}
var n = 0;
ids.forEach(function (id) {{
  var r = Number(running[id]) === 1;
  var p = Number(paused[id]) > 0;
  var rs = Number(restarting[id]) > 0;
  if (mode === 'running' && r) n += 1;
  else if (mode === 'stopped' && !r) n += 1;
  else if (mode === 'paused' && p) n += 1;
  else if (mode === 'restarting' && rs) n += 1;
}});
return n;
"""


JS_MEM_PCT = """
var d = JSON.parse(value);
var m = d.metrics || {};
var running = (m['docker.running'] || {})['{#PCP.INST}'];
if (running !== undefined && Number(running) === 0) {
  return 0;
}
var usage = (m['docker.memory_stats.usage'] || {})['{#PCP.INST}'];
var limit = (m['docker.memory_stats.limit'] || {})['{#PCP.INST}'];
if (usage === undefined || usage === null || usage === '' ||
    limit === undefined || limit === null || limit === '') {
  return '';
}
usage = Number(usage);
limit = Number(limit);
if (!isFinite(usage) || !isFinite(limit) || usage < 0 || limit <= 0 || limit > 4611686018427387904) {
  return '';
}
return Math.round((usage / limit) * 10000) / 100;
"""

JS_CPU_HOST_PCT = """
var d = JSON.parse(value);
var m = d.metrics || {};
var running = (m['docker.running'] || {})['{#PCP.INST}'];
if (running !== undefined && Number(running) === 0) {
  return 0;
}
var tot = (m['docker.cpu_stats.cpu_usage.total_usage'] || {})['{#PCP.INST}'];
var sys = (m['docker.cpu_stats.system_cpu_usage'] || {})['{#PCP.INST}'];
if (tot === undefined || tot === null || tot === '' ||
    sys === undefined || sys === null || sys === '') {
  return '';
}
tot = Number(tot);
sys = Number(sys);
if (!isFinite(tot) || !isFinite(sys) || sys <= 0 || tot <= 0) {
  return 0;
}
var pct = (tot / sys) * 100;
if (pct < 0) pct = 0;
if (pct > 100) pct = 100;
return Math.round(pct * 100) / 100;
"""


def uid(seed: str, *, active: bool = False) -> str:
    actual = f"active:{seed}" if active else seed
    raw = bytearray(uuid.uuid5(NS, actual).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


def _ref_fn(key: str, template_name: str = TEMPLATE_NAME) -> str:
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


def js_or_nothing(code: str) -> list[dict]:
    """JavaScript whose errors discard the value. Zabbix has no "custom on fail" for a JavaScript step: a script that throws makes the item
    unsupported. The script therefore returns a marker, and the next step discards it."""
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [
        js(f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"),
        {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"},
    ]


def matches_regex(pattern: str, discard: bool = True) -> dict:
    s: dict = {"type": "MATCHES_REGEX", "parameters": [pattern]}
    if discard:
        s["error_handler"] = "DISCARD_VALUE"
    return s


def mult(factor: str) -> dict:
    return {"type": "MULTIPLIER", "parameters": [factor]}


def heartbeat(period: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [period]}


def dep_ref(tr: dict) -> dict:
    return {"name": tr["name"], "expression": tr["expression"]}


def _dep_item_fn(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$DOCKER.HISTORY.FAST}",
    trends: str = "{$DOCKER.TRENDS}",
    comp: str = "docker",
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


def _proto_fn(
    key: str,
    name: str,
    master_key: str,
    pre: list[dict],
    description: str,
    *,
    units: str = "",
    value_type: str = "FLOAT",
    history: str = "{$DOCKER.HISTORY.FAST}",
    comp: str = "container",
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
        "trends": "0" if value_type in ("TEXT", "CHAR") else "{$DOCKER.TRENDS}",
        "description": description,
        "master_item": {"key": master_key},
        "preprocessing": pre,
        "tags": tags(("component", comp), ("collector", "pcp"), ("container", "{#CONTAINER.SHORT_ID}")),
    }
    if units:
        p["units"] = units
    if triggers:
        p["trigger_prototypes"] = triggers
    return p


def _trig_fn(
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
    recovery: str | None = None,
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
    if recovery:
        t |= {"recovery_mode": "RECOVERY_EXPRESSION", "recovery_expression": recovery}
    if deps:
        t["dependencies"] = deps
    if manual_close:
        t["manual_close"] = "YES"
    return t


def build(*, active: bool = False) -> dict:
    thost = TEMPLATE_HOST_ACTIVE if active else TEMPLATE_NAME
    tname = TEMPLATE_NAME_ACTIVE if active else TEMPLATE_NAME
    master_type = "ZABBIX_ACTIVE" if active else "ZABBIX_PASSIVE"
    _uid = functools.partial(uid, active=active)
    ref = functools.partial(_ref_fn, template_name=thost)
    dep_item = functools.partial(_dep_item_fn, active=active)
    proto = functools.partial(_proto_fn, active=active)
    trig = functools.partial(_trig_fn, active=active)

    tr_pmcd = trig(
        "pmcd_down",
        "Docker PCP: pmcd unreachable by Agent 2 plugin",
        f"max({ref('pcp.docker.collector.pmcd.ok')},30s)=0",
        "HIGH",
        "zabbix-agent2-plugin-pcp cannot reach local pmcd.",
        opdata="pmcd_ok={ITEM.LASTVALUE1}",
    )
    tr_plugin_stalled = trig(
        "plugin_stalled",
        "Docker PCP: Collector stalled (no data from plugin)",
        f"nodata({ref('pcp.docker.collector.pmcd.ok')},{{$DOCKER.NODATA.TIME}})=1",
        "HIGH",
        "Zabbix Agent 2 PCP plugin stopped delivering docker-fast samples for {$DOCKER.NODATA.TIME}.",
        opdata="nodata({$DOCKER.NODATA.TIME})",
        deps=[dep_ref(tr_pmcd)],
    )
    tr_pmda_absent = trig(
        "pmda_absent",
        "Docker PCP: docker PMDA absent or inactive",
        f"last({ref('pcp.docker.collector.pmcd.ok')})=1 and max({ref('pcp.docker.pmda.present')},{{$DOCKER.NODATA.TIME}})=0",
        "HIGH",
        "The PCP docker PMDA is not installed in pmcd or exited (pmcd.agent.status['docker'] != 0).",
        opdata="present={ITEM.LASTVALUE2}",
        deps=[dep_ref(tr_pmcd), dep_ref(tr_plugin_stalled)],
    )
    tr_pmda_stalled = trig(
        "pmda_stalled",
        "Docker PCP: docker PMDA collector stalled or Docker daemon unreachable",
        (
            # count(#1) says the same as last(), but gives 0 on a host without any data, where last() makes the state of the alert unknown.
            f"count({ref('pcp.docker.collector.pmcd.ok')},#1,\"eq\",1)=1 and count({ref('pcp.docker.pmda.present')},#1,\"eq\",1)=1 and "
            f"(nodata({ref('docker.control.timing')},{{$DOCKER.NODATA.TIME}})=1 or "
            f"nodata({ref('docker.version')},{{$DOCKER.SLOW.NODATA.TIME}})=1)"
        ),
        "HIGH",
        "The docker PMDA stopped updating docker.control.timing or could not read Docker version from /var/run/docker.sock.",
        opdata="timing={ITEM.LASTVALUE3}s, version={ITEM.LASTVALUE4}",
        deps=[dep_ref(tr_pmcd), dep_ref(tr_plugin_stalled), dep_ref(tr_pmda_absent)],
    )

    moving = ref("pcp.docker.stats.fresh")
    tr_frozen = trig(
        "daemon_frozen",
        "Docker: The daemon no longer answers, values are frozen (for {$DOCKER.FROZEN.TIME})",
        f"max({moving},{{$DOCKER.FROZEN.TIME}})=0 and count({moving},1m:now-{{$DOCKER.FROZEN.TIME}})>0",
        "HIGH",
        "No counter of any container has moved: the PMDA repeats the last values that Docker gave, so every graph and every other alert of this template is blind. Look at 'systemctl status docker' and 'docker ps'. If Docker answers, restart the PMDA ('systemctl restart pmcd').",
        opdata="Counters moving: {ITEM.LASTVALUE1}",
        deps=[dep_ref(tr_pmcd), dep_ref(tr_plugin_stalled), dep_ref(tr_pmda_absent), dep_ref(tr_pmda_stalled)],
        recovery=f"max({moving},2m)=1",
    )

    items: list[dict] = [
        {
            "uuid": _uid(f"item:{FAST_MASTER}"),
            "name": "Docker PCP (1s): Fast metrics JSON",
            "type": master_type,
            "key": FAST_MASTER,
            "delay": "{$DOCKER.FAST.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling docker-fast PCP profile over local libpcp Unix socket (0 forks/s).",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        {
            "uuid": _uid(f"item:{SLOW_MASTER}"),
            "name": "Docker PCP (30s): Slow metrics JSON",
            "type": master_type,
            "key": SLOW_MASTER,
            "delay": "{$DOCKER.SLOW.INTERVAL}",
            "value_type": "TEXT",
            "history": "0",
            "trends": "0",
            "description": "Master item polling docker-slow PCP profile (Docker daemon metadata and detailed memory stats).",
            "tags": tags(("component", "raw"), ("collector", "pcp")),
        },
        dep_item(
            "pcp.docker.collector.pmcd.ok",
            "Docker PCP: pmcd connection OK",
            FAST_MASTER,
            [jp("$.pmcd_ok", discard=False)],
            "1 when zabbix-agent2-plugin-pcp fetches successfully from local pmcd, 0 otherwise.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_pmcd, tr_plugin_stalled],
        ),
        dep_item(
            "pcp.docker.collector.fetch_ms",
            "Docker PCP (1s): Fetch duration",
            FAST_MASTER,
            [jp("$.fetch_ms")],
            "Round-trip duration of the atomic PCP fetch call in milliseconds.",
            units="ms",
            comp="health",
        ),
        dep_item(
            "pcp.docker.pmda.present",
            "Docker PCP: docker PMDA present and active",
            FAST_MASTER,
            js_or_nothing(JS_PMDA_PRESENT),
            "1 when pmcd reports docker PMDA status 0 (or docker.control.timing is present), 0 when absent or failed.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_pmda_absent],
        ),
        dep_item(
            "pcp.docker.pmda.status",
            "Docker PCP: docker PMDA agent status code",
            FAST_MASTER,
            js_or_nothing(JS_PMDA_STATUS),
            "Raw pmcd.agent.status['docker'] code (0=active, >0=PMDA error bitmask, 255=not configured in pmcd).",
            value_type="UNSIGNED",
            comp="health",
        ),
        dep_item(
            "docker.version",
            "Docker daemon (30s): Version",
            SLOW_MASTER,
            [jp("$.metrics['docker.version']")],
            "Installed Docker engine version reported by docker PMDA.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.control.timing",
            "Docker PCP (1s): PMDA polling interval",
            FAST_MASTER,
            [jp("$.metrics['docker.control.timing']")],
            "Polling frequency (seconds) of the docker PMDA remote API timer.",
            units="s",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_pmda_stalled],
        ),
        dep_item(
            "pcp.docker.containers.total",
            "Docker (1s): Total containers",
            FAST_MASTER,
            js_or_nothing(js_container_count("total")),
            "Total number of containers known to the docker PMDA.",
            value_type="UNSIGNED",
            comp="summary",
        ),
        dep_item(
            "pcp.docker.containers.running",
            "Docker (1s): Running containers",
            FAST_MASTER,
            js_or_nothing(js_container_count("running")),
            "Number of containers currently in running state.",
            value_type="UNSIGNED",
            comp="summary",
        ),
        dep_item(
            "pcp.docker.containers.stopped",
            "Docker (1s): Stopped containers",
            FAST_MASTER,
            js_or_nothing(js_container_count("stopped")),
            "Number of containers currently stopped/exited.",
            value_type="UNSIGNED",
            comp="summary",
        ),
        dep_item(
            "pcp.docker.containers.paused",
            "Docker (1s): Paused containers",
            FAST_MASTER,
            js_or_nothing(js_container_count("paused")),
            "Number of containers currently paused.",
            value_type="UNSIGNED",
            comp="summary",
        ),
        dep_item(
            "pcp.docker.containers.restarting",
            "Docker (1s): Restarting containers",
            FAST_MASTER,
            js_or_nothing(js_container_count("restarting")),
            "Number of containers currently restarting.",
            value_type="UNSIGNED",
            comp="summary",
        ),
        dep_item(
            "pcp.docker.stats.fresh",
            "Docker PCP: Counters are moving",
            FAST_MASTER,
            js_or_nothing(JS_COUNTERS_MOVE),
            "1 when a counter moved since the previous sample, 0 when none did; no value without a running container. The PMDA reads the containers in turn, so 0 is usual between two rounds. When Docker stops, the PMDA repeats the last values for ever.",
            value_type="UNSIGNED",
            comp="health",
            triggers=[tr_frozen],
        ),
        dep_item(
            "docker.api_version",
            "Docker daemon (30s): API version",
            SLOW_MASTER,
            [jp("$.metrics['docker.api_version']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Docker Remote API version.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.os",
            "Docker daemon (30s): Operating system",
            SLOW_MASTER,
            [jp("$.metrics['docker.os']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Operating system reported by Docker daemon.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.kernel",
            "Docker daemon (30s): Kernel version",
            SLOW_MASTER,
            [jp("$.metrics['docker.kernel']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Linux kernel version reported by Docker daemon.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.go",
            "Docker daemon (30s): Go version",
            SLOW_MASTER,
            [jp("$.metrics['docker.go']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Go runtime version used to build Docker daemon.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.commit",
            "Docker daemon (30s): Git commit",
            SLOW_MASTER,
            [jp("$.metrics['docker.commit']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Git commit of the running Docker daemon.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
        dep_item(
            "docker.arch",
            "Docker daemon (30s): Architecture",
            SLOW_MASTER,
            [jp("$.metrics['docker.arch']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Host CPU architecture reported by Docker daemon.",
            value_type="CHAR",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="daemon",
        ),
    ]

    inst = "{#PCP.INST}"
    c_label = "Docker [{#CONTAINER.SHORT_ID}]"
    base_deps = [dep_ref(tr_pmcd), dep_ref(tr_plugin_stalled), dep_ref(tr_pmda_absent), dep_ref(tr_pmda_stalled)]

    tr_container_stopped = trig(
        "container_stopped",
        f"{c_label}: Container is stopped",
        f"max({ref(f'docker.running[{inst}]')},{{$DOCKER.STOPPED.TIME}})=0",
        "WARNING",
        "Container stayed in non-running state for {$DOCKER.STOPPED.TIME}.",
        opdata="running={ITEM.LASTVALUE1}",
        deps=base_deps,
    )
    tr_container_paused = trig(
        "container_paused",
        f"{c_label}: Container is paused",
        f"min({ref(f'docker.paused[{inst}]')},{{$DOCKER.STOPPED.TIME}})=1",
        "INFO",
        "Container remained paused for {$DOCKER.STOPPED.TIME}.",
        opdata="paused={ITEM.LASTVALUE1}",
        deps=base_deps,
    )
    tr_container_restarted = trig(
        "container_restarted",
        f"{c_label}: Container restarted or restarting",
        (
            f"max({ref(f'docker.restarting[{inst}]')},{{$DOCKER.RESTART.WINDOW}})=1 or "
            f"countunique({ref(f'docker.pid[{inst}]')},{{$DOCKER.RESTART.WINDOW}},\"gt\",0)>1"
        ),
        "WARNING",
        "Container entered restarting state or changed non-zero PID within {$DOCKER.RESTART.WINDOW}.",
        opdata="restarting={ITEM.LASTVALUE1}, pid={ITEM.LASTVALUE2}",
        deps=base_deps,
    )
    tr_container_missing = trig(
        "container_missing",
        f"{c_label}: Container metrics disappeared",
        f"nodata({ref(f'docker.running[{inst}]')},{{$DOCKER.NODATA.TIME}})=1",
        "INFO",
        "The container is still listed but its state no longer arrives. A removed container does not raise this alert: its items are disabled at once.",
        opdata="nodata({$DOCKER.NODATA.TIME})",
        deps=base_deps,
    )
    tr_mem_crit = trig(
        "container_mem_crit",
        f"{c_label}: Memory usage critical (>{'{$DOCKER.MEM.CRIT}'}%)",
        f"min({ref(f'docker.memory_stats.usage.pct[{inst}]')},1m)>{{$DOCKER.MEM.CRIT}}",
        "HIGH",
        "Container memory usage stayed above {$DOCKER.MEM.CRIT}% of its cgroup memory limit for 1 minute.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=base_deps,
    )
    tr_mem_warn = trig(
        "container_mem_warn",
        f"{c_label}: Memory usage high (>{'{$DOCKER.MEM.WARN}'}%)",
        f"min({ref(f'docker.memory_stats.usage.pct[{inst}]')},1m)>{{$DOCKER.MEM.WARN}}",
        "WARNING",
        "Container memory usage stayed above {$DOCKER.MEM.WARN}% of its cgroup memory limit for 1 minute.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="capacity",
        deps=[dep_ref(tr_mem_crit)] + base_deps,
    )
    tr_mem_failcnt = trig(
        "container_mem_failcnt",
        f"{c_label}: Memory allocation failures near cgroup limit",
        f"change({ref(f'docker.memory_stats.failcnt[{inst}]')})>0",
        "HIGH",
        "Container memory_stats.failcnt increased due to hitting its memory limit.",
        opdata="failcnt={ITEM.LASTVALUE1}",
        scope="capacity",
        deps=base_deps,
    )
    tr_cpu_high = trig(
        "container_cpu_high",
        f"{c_label}: Host CPU usage high (>{'{$DOCKER.CPU.WARN}'}%)",
        f"min({ref(f'docker.cpu_stats.host_pct[{inst}]')},3m)>{{$DOCKER.CPU.WARN}}",
        "WARNING",
        "Container CPU usage exceeded {$DOCKER.CPU.WARN}% of total host CPU capacity for 3 minutes.",
        opdata="{ITEM.LASTVALUE1}%",
        scope="performance",
        deps=base_deps,
    )

    container_protos: list[dict] = [
        # Fast (1s) prototypes
        proto(
            f"docker.name[{inst}]",
            f"{c_label}: Name",
            FAST_MASTER,
            [jp(f"$.metrics['docker.name']['{inst}']"), heartbeat("{$DOCKER.LLD.HEARTBEAT}")],
            "Human-readable container name (leading slash stripped by docker PMDA).",
            value_type="CHAR",
            comp="inventory",
        ),
        proto(
            f"docker.pid[{inst}]",
            f"{c_label} (1s): Initial PID",
            FAST_MASTER,
            [jp(f"$.metrics['docker.pid']['{inst}']")],
            "Host PID of the container's initial process (0 when stopped).",
            value_type="UNSIGNED",
            comp="state",
            triggers=[tr_container_restarted],
        ),
        proto(
            f"docker.running[{inst}]",
            f"{c_label} (1s): Running",
            FAST_MASTER,
            [jp(f"$.metrics['docker.running']['{inst}']")],
            "1 when the container is running, 0 otherwise.",
            value_type="UNSIGNED",
            comp="state",
            triggers=[tr_container_stopped, tr_container_missing],
        ),
        proto(
            f"docker.paused[{inst}]",
            f"{c_label} (1s): Paused",
            FAST_MASTER,
            [jp(f"$.metrics['docker.paused']['{inst}']"), js(JS_FLAG)],
            "1 when the container is paused, 0 otherwise.",
            value_type="UNSIGNED",
            comp="state",
            triggers=[tr_container_paused],
        ),
        proto(
            f"docker.restarting[{inst}]",
            f"{c_label} (1s): Restarting",
            FAST_MASTER,
            [jp(f"$.metrics['docker.restarting']['{inst}']"), js(JS_FLAG)],
            "1 when the container is currently restarting, 0 otherwise.",
            value_type="UNSIGNED",
            comp="state",
        ),
        proto(
            f"docker.cpu_stats.cpu_usage.total_pct[{inst}]",
            f"{c_label} (1s): CPU utilization (100% = 1 core)",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.cpu_usage.total_usage']['{inst}']"), mult("0.0000001")],
            "Container CPU utilization in docker stats percentage units (100% = 1 full CPU core).",
            units="%",
            comp="cpu",
        ),
        proto(
            f"docker.cpu_stats.cpu_usage.kernel_pct[{inst}]",
            f"{c_label} (1s): Kernel CPU utilization",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.cpu_usage.usage_in_kernelmode']['{inst}']"), mult("0.0000001")],
            "Container kernel-mode CPU utilization (100% = 1 full CPU core).",
            units="%",
            comp="cpu",
        ),
        proto(
            f"docker.cpu_stats.cpu_usage.user_pct[{inst}]",
            f"{c_label} (1s): User CPU utilization",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.cpu_usage.usage_in_usermode']['{inst}']"), mult("0.0000001")],
            "Container user-space CPU utilization (100% = 1 full CPU core).",
            units="%",
            comp="cpu",
        ),
        proto(
            f"docker.cpu_stats.host_pct[{inst}]",
            f"{c_label} (1s): Host CPU utilization %",
            FAST_MASTER,
            [js(JS_CPU_HOST_PCT), matches_regex(r"^[0-9]+(\.[0-9]+)?$")],
            "Percentage of total host CPU time consumed by this container (total_usage / system_cpu_usage * 100; 0 when stopped, no value when the CPU metrics are absent, as for a removed container).",
            units="%",
            comp="cpu",
            triggers=[tr_cpu_high],
        ),
        proto(
            f"docker.cpu_stats.throttling_data.periods[{inst}]",
            f"{c_label} (1s): CFS enforcement periods/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.throttling_data.periods']['{inst}']")],
            "CFS CPU quota enforcement periods per second (when exposed by PMDA).",
            units="/s",
            comp="cpu",
        ),
        proto(
            f"docker.cpu_stats.throttling_data.throttled_periods[{inst}]",
            f"{c_label} (1s): CFS throttled periods/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.throttling_data.throttled_periods']['{inst}']")],
            "Throttled CFS CPU quota periods per second (when exposed by PMDA).",
            units="/s",
            comp="cpu",
        ),
        proto(
            f"docker.cpu_stats.throttling_data.throttled_time[{inst}]",
            f"{c_label} (1s): CFS throttled time/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.cpu_stats.throttling_data.throttled_time']['{inst}']"), mult("0.000001")],
            "Container CPU throttled duration in ms/s (when exposed by PMDA).",
            units="ms/s",
            comp="cpu",
        ),
        proto(
            f"docker.memory_stats.usage[{inst}]",
            f"{c_label} (1s): Memory usage",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.usage']['{inst}']")],
            "Current cgroup memory usage in bytes (discarded when container is stopped).",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.limit[{inst}]",
            f"{c_label} (1s): Memory limit",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.limit']['{inst}']")],
            "Configured container cgroup memory limit in bytes (host physical RAM when unlimited).",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.max_usage[{inst}]",
            f"{c_label} (1s): Memory max usage",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.max_usage']['{inst}']")],
            "Peak cgroup memory usage recorded by Docker in bytes (cgroup v1).",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.usage.pct[{inst}]",
            f"{c_label} (1s): Memory usage % of limit",
            FAST_MASTER,
            [js(JS_MEM_PCT), matches_regex(r"^[0-9]+(\.[0-9]+)?$")],
            "Percentage of container cgroup memory limit currently used (0 when stopped; discarded cleanly when limit is 0, > 2^62 / unlimited, or absent).",
            units="%",
            comp="memory",
            triggers=[tr_mem_crit, tr_mem_warn],
        ),
        proto(
            f"docker.memory_stats.failcnt[{inst}]",
            f"{c_label} (1s): Memory limit fail count",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.failcnt']['{inst}']")],
            "Cumulative count of memory allocation failures at the container limit.",
            value_type="UNSIGNED",
            comp="memory",
            triggers=[tr_mem_failcnt],
        ),
        proto(
            f"docker.memory_stats.stats.rss[{inst}]",
            f"{c_label} (1s): Memory RSS (cgroup v1)",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.rss']['{inst}']")],
            "Anonymous and swap cache RSS memory in bytes (cgroup v1 only; always 0 on cgroup v2, not used for calculations or triggers).",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.cache[{inst}]",
            f"{c_label} (1s): Page cache (cgroup v1)",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.cache']['{inst}']")],
            "Page cache bytes (cgroup v1 only; always 0 on cgroup v2, not used for calculations or triggers).",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.swap[{inst}]",
            f"{c_label} (1s): Swap usage",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.swap']['{inst}']")],
            "Container swap usage in bytes when exposed.",
            units="B",
            value_type="UNSIGNED",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.pgfault[{inst}]",
            f"{c_label} (1s): Page faults/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.pgfault']['{inst}']")],
            "Container page faults per second.",
            units="/s",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.pgmajfault[{inst}]",
            f"{c_label} (1s): Major page faults/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.pgmajfault']['{inst}']")],
            "Container major page faults per second.",
            units="/s",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.pgpgin[{inst}]",
            f"{c_label} (1s): Pages paged in/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.pgpgin']['{inst}']")],
            "Memory container page-in charging events per second.",
            units="/s",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.pgpgout[{inst}]",
            f"{c_label} (1s): Pages paged out/s",
            FAST_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.pgpgout']['{inst}']")],
            "Memory container page-out uncharging events per second.",
            units="/s",
            comp="memory",
        ),

        # Slow (30s) prototypes
        proto(
            f"docker.memory_stats.stats.active_anon[{inst}]",
            f"{c_label} (30s): Active anonymous memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.active_anon']['{inst}']")],
            "Anonymous and swap cache memory on active LRU list in bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.inactive_anon[{inst}]",
            f"{c_label} (30s): Inactive anonymous memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.inactive_anon']['{inst}']")],
            "Anonymous and swap cache memory on inactive LRU list in bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.active_file[{inst}]",
            f"{c_label} (30s): Active file-backed memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.active_file']['{inst}']")],
            "File-backed memory on active LRU list in bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.inactive_file[{inst}]",
            f"{c_label} (30s): Inactive file-backed memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.inactive_file']['{inst}']")],
            "File-backed memory on inactive LRU list in bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.mapped_file[{inst}]",
            f"{c_label} (30s): Mapped file memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.mapped_file']['{inst}']")],
            "Mapped file bytes (including tmpfs/shmem).",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.unevictable[{inst}]",
            f"{c_label} (30s): Unevictable memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.unevictable']['{inst}']")],
            "Memory that cannot be reclaimed (e.g. mlocked) in bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.dirty[{inst}]",
            f"{c_label} (30s): Dirty pages",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.dirty']['{inst}']"), mult("1024")],
            "Dirty page cache converted from PMDA KiB units to bytes.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.writeback[{inst}]",
            f"{c_label} (30s): Writeback memory",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.writeback']['{inst}']")],
            "Cache bytes queued for writeback.",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
        proto(
            f"docker.memory_stats.stats.hierarchical_memory_limit[{inst}]",
            f"{c_label} (30s): Hierarchical memory limit",
            SLOW_MASTER,
            [jp(f"$.metrics['docker.memory_stats.stats.hierarchical_memory_limit']['{inst}']")],
            "Hierarchical cgroup memory limit in bytes (cgroup v1).",
            units="B",
            value_type="UNSIGNED",
            history="{$DOCKER.HISTORY.SLOW}",
            comp="memory",
        ),
    ]

    graph_protos = [
        {
            "uuid": _uid("graph:cpu"),
            "name": f"{c_label}: CPU Utilization",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": thost, "key": f"docker.cpu_stats.cpu_usage.total_pct[{inst}]"}},
                {"sortorder": "1", "color": "2774A4", "item": {"host": thost, "key": f"docker.cpu_stats.cpu_usage.user_pct[{inst}]"}},
                {"sortorder": "2", "color": "F63100", "item": {"host": thost, "key": f"docker.cpu_stats.cpu_usage.kernel_pct[{inst}]"}},
            ],
        },
        {
            "uuid": _uid("graph:memory"),
            "name": f"{c_label}: Memory Usage vs Limit",
            "graph_items": [
                {"color": "2774A4", "item": {"host": thost, "key": f"docker.memory_stats.usage[{inst}]"}},
                {"sortorder": "1", "color": "F63100", "item": {"host": thost, "key": f"docker.memory_stats.limit[{inst}]"}},
                {"sortorder": "2", "color": "FFA059", "item": {"host": thost, "key": f"docker.memory_stats.max_usage[{inst}]"}},
            ],
        },
        {
            "uuid": _uid("graph:pgfaults"),
            "name": f"{c_label}: Page Faults",
            "graph_items": [
                {"color": "1A7C11", "item": {"host": thost, "key": f"docker.memory_stats.stats.pgfault[{inst}]"}},
                {"sortorder": "1", "color": "F63100", "item": {"host": thost, "key": f"docker.memory_stats.stats.pgmajfault[{inst}]"}},
            ],
        },
    ]

    discovery_rules = [
        {
            "uuid": _uid("lld:docker_containers"),
            "name": "Docker container discovery",
            "type": "DEPENDENT",
            "key": "pcp.discovery[docker.name]",  # name of the former agent key, kept so that the rule keeps its history
            "delay": "0",
            "lifetime": "{$DOCKER.LLD.LIFETIME}",
            # A removed container never comes back: its items must not stay in the configuration cache of the server until they are deleted.
            "enabled_lifetime_type": "DISABLE_IMMEDIATELY",
            "filter": {
                "evaltype": "AND",
                "conditions": [
                    {"macro": inst, "value": "{$DOCKER.CONTAINER.FILTER.MATCHES}", "formulaid": "A"},
                    {"macro": inst, "value": "{$DOCKER.CONTAINER.FILTER.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
                    {"macro": "{#CONTAINER.NAME}", "value": "{$DOCKER.NAME.NOT_MATCHES}", "operator": "NOT_MATCHES_REGEX", "formulaid": "C"},
                ],
            },
            "description": "Discovers Docker containers from docker.name of the fast document, with {#CONTAINER.NAME} and the 12-char {#CONTAINER.SHORT_ID}. The items of a removed container are disabled at once and deleted after {$DOCKER.LLD.LIFETIME}.",
            "master_item": {"key": FAST_MASTER},
            "item_prototypes": container_protos,
            "graph_prototypes": graph_protos,
            "preprocessing": [
                js(JS_CONTAINER_DISCOVERY),
                {"type": "NOT_MATCHES_REGEX", "parameters": ["^unknown"], "error_handler": "DISCARD_VALUE"},
                heartbeat("{$DOCKER.LLD.HEARTBEAT}"),
            ],
        }
    ]

    macros = [
        {"macro": "{$DOCKER.FAST.INTERVAL}", "value": "1s", "description": "Polling interval for fast (1s) Docker metrics."},
        {"macro": "{$DOCKER.SLOW.INTERVAL}", "value": "30s", "description": "Polling interval for slow (30s) Docker daemon metadata and memory breakdown."},
        {"macro": "{$DOCKER.LLD.HEARTBEAT}", "value": "1h", "description": "Discard-unchanged heartbeat for discovery and static metadata."},
        {"macro": "{$DOCKER.LLD.LIFETIME}", "value": "1d", "description": "Time before the items of a removed container are deleted with their history. They are disabled at once, but use the configuration cache of the server until then: 38 to 50 KiB for each removed container (measured)."},
        {"macro": "{$DOCKER.HISTORY.FAST}", "value": "60d", "description": "History retention for fast (1s) metrics."},
        {"macro": "{$DOCKER.HISTORY.SLOW}", "value": "60d", "description": "History retention for slow (30s) metrics."},
        {"macro": "{$DOCKER.TRENDS}", "value": "1095d", "description": "Trends retention period (3 years)."},
        {"macro": "{$DOCKER.NODATA.TIME}", "value": "30s", "description": "Window before triggering collector stalled, PMDA absent, or container missing alerts."},
        {"macro": "{$DOCKER.SLOW.NODATA.TIME}", "value": "90s", "description": "Window before triggering Docker daemon unreachable on slow metadata."},
        {"macro": "{$DOCKER.FROZEN.TIME}", "value": "5m", "description": "Time during which no counter moves before Docker is said not to answer. The PMDA needs 1 to 2 seconds per container to read them all: raise it above 100 containers."},
        {"macro": "{$DOCKER.STOPPED.TIME}", "value": "30s", "description": "Duration before alerting that a container is stopped or paused."},
        {"macro": "{$DOCKER.RESTART.WINDOW}", "value": "5m", "description": "Window for detecting container restarts (PID changes or restarting state)."},
        {"macro": "{$DOCKER.MEM.WARN}", "value": "80", "description": "Warning threshold (%) for container memory usage relative to cgroup limit."},
        {"macro": "{$DOCKER.MEM.CRIT}", "value": "90", "description": "High threshold (%) for container memory usage relative to cgroup limit."},
        {"macro": "{$DOCKER.CPU.WARN}", "value": "90", "description": "Warning threshold (%) for container share of total host CPU over 3 minutes."},
        {"macro": "{$DOCKER.CONTAINER.FILTER.MATCHES}", "value": ".*", "description": "Regex of container instance IDs to discover."},
        {"macro": "{$DOCKER.CONTAINER.FILTER.NOT_MATCHES}", "value": "^$", "description": "Regex of container instance IDs to exclude."},
        {"macro": "{$DOCKER.NAME.NOT_MATCHES}", "value": "^$", "description": "Regex of container names to ignore, such as short-lived build containers. The default ignores nothing. Never leave it empty: an empty regex matches every name."},
    ]

    return {
        "zabbix_export": {
            "version": EXPORT_VERSION,
            "template_groups": [{"uuid": uid(f"group:{GROUP_NAME}"), "name": GROUP_NAME}],
            "templates": [
                {
                    "uuid": _uid(f"template:{TEMPLATE_NAME}"),
                    "template": thost,
                    "name": tname,
                    "description": (
                        "Monitors Docker daemon and containers via the upstream PCP docker PMDA "
                        "(/usr/lib/pcp/pmdas/docker) and zabbix-agent2-plugin-pcp (0 forks/s). "
                        "Zabbix Agent 2 never accesses /var/run/docker.sock directly."
                    ),
                    "vendor": {"name": "technomagniaque", "version": "7.0-3"},
                    "groups": [{"name": GROUP_NAME}],
                    "items": items,
                    "discovery_rules": discovery_rules,
                    "macros": macros,
                    "tags": [
                        {"tag": "class", "value": "application"},
                        {"tag": "target", "value": "docker-pcp"},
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
