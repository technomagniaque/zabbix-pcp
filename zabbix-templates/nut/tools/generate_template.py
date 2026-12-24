#!/usr/bin/env python3
"""Generate the "NUT UPS by Zabbix agent" template (export format 7.0).

The YAML export is generated, never edited by hand: every UUID is derived
deterministically from the object it identifies (UUIDv4 layout, stable across
runs), so re-running the generator produces a byte-identical file unless the
definition below changes.

Usage:
    python3 tools/generate_template.py                 # writes template_nut_ups_zabbix_agent.yaml
    python3 tools/generate_template.py --check         # exit 1 if the file is stale
    python3 tools/generate_template.py --macros-md     # print the macro table (README)
    python3 tools/generate_template.py --items-md      # print the per-device item table (README)
    python3 tools/generate_template.py --triggers-md   # print the trigger table (README)

Data path: files/zabbix-nut-exporter keeps one persistent TCP connection per NUT
server (upsd), polls LIST UPS / LIST VAR every second and writes one JSON document;
the agent reads it with the native key vfs.file.contents (no process per poll).
References: NUT network protocol (docs/net-protocol.txt), NUT variable names
(docs/nut-names.txt), ups.status flags (docs/new-drivers.txt) of the NUT project.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import argparse
import re
import sys
import uuid
from pathlib import Path

import yaml

TEMPLATE_VERSION = "7.0-2"          # <zabbix export version>-<template revision>
EXPORT_VERSION = "7.0"
TEMPLATE = "NUT UPS by Zabbix agent"
T = TEMPLATE
GROUP = "Templates/Power"
GROUP_UUID = "3dcd5bbe90534f9e8eb5c2d53756af63"   # same UUID as the official Zabbix group
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-nut-ups"
UUID_NAMESPACE = uuid.UUID("0c4d2a5e-7d1b-4b8f-9a8e-3f1b6c2d9e41")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_nut_ups_zabbix_agent.yaml"

# --------------------------------------------------------------------------
# Deterministic UUIDs
# --------------------------------------------------------------------------
_seen: set[str] = set()


def uid(name: str) -> str:
    if name in _seen:
        raise SystemExit(f"duplicate UUID seed: {name}")
    _seen.add(name)
    raw = bytearray(uuid.uuid5(UUID_NAMESPACE, "zabbix-template-nut-ups/" + name).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40
    raw[8] = (raw[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(raw)).hex


# --------------------------------------------------------------------------
# User macros
# --------------------------------------------------------------------------
MACROS: list[tuple[str, str, str]] = [
    ("{$NUT.INTERVAL.FAST}", "1s",
     "Polling interval of the exporter file (every device, variable and status). The exporter refreshes "
     "it every second over persistent connections, so 1s costs one file read per second and no process."),
    ("{$NUT.INTERVAL.SLOW}", "30s",
     "Interval of the item that sends {$NUT.SERVERS} and the credentials to the exporter (one short "
     "process per interval)."),
    ("{$NUT.EXPORTER.FILE}", "/run/zabbix-nut-exporter/nut.json",
     "JSON document written by zabbix-nut-exporter (setting 'output' of /etc/zabbix-nut-exporter.conf)."),
    ("{$NUT.SERVERS}", "127.0.0.1",
     "NUT servers (upsd) polled by the exporter: comma separated host[:port], default port 3493, IPv6 as "
     "[addr]:port. Every device of every server is discovered. Empty: use the 'servers' setting of "
     "/etc/zabbix-nut-exporter.conf."),
    ("{$NUT.USERNAME}", "",
     "Optional upsd user. Reading devices and variables needs no account in NUT: leave empty. If set, "
     "use a dedicated account (for example zbx_monitor) without 'actions' or 'instcmds' in upsd.users."),
    ("{$NUT.PASSWORD}", "",
     "Password of {$NUT.USERNAME} (secret macro). Sent in clear text over the NUT protocol: keep the "
     "server on a trusted network. No spaces, quotes or backslashes."),
    ("{$NUT.HEARTBEAT}", "1m",
     "Fast-changing values are stored only when they change, and at least once per this period. Must be "
     "shorter than {$NUT.TIME.PERIOD} and {$NUT.ONBATTERY.RECOVERY.TIME}."),
    ("{$NUT.HEARTBEAT.INVENTORY}", "1h",
     "Inventory values (model, serial, firmware, nominal values, thresholds) are stored only when they "
     "change, and at least once per this period."),
    ("{$NUT.LLD.HEARTBEAT}", "1h",
     "Discovery data is processed only when it changes, and at least once per this period."),
    ("{$NUT.LLD.FILTER.DEVICE.MATCHES}", ".*", "Discover only devices whose NUT name matches."),
    ("{$NUT.LLD.FILTER.DEVICE.NOT_MATCHES}", "CHANGE_IF_NEEDED", "Ignore devices whose NUT name matches."),
    ("{$NUT.LLD.FILTER.TYPE.MATCHES}", ".*",
     "Discover only devices whose device.type matches (ups, pdu, scd, psu, ats)."),
    ("{$NUT.LLD.FILTER.SERVER.MATCHES}", ".*", "Discover only servers (and their devices) that match."),
    ("{$NUT.LLD.FILTER.SERVER.NOT_MATCHES}", "CHANGE_IF_NEEDED", "Ignore servers (and their devices) that match."),
    ("{$NUT.NODATA.TIME}", "1m",
     "Raise 'No data from the exporter file' when nothing was read for this period. Keep it at least "
     "3 x {$NUT.INTERVAL.FAST}."),
    ("{$NUT.EXPORTER.STALE.TIME}", "30s",
     "Raise 'Exporter is not updating its data' when its sequence number did not move for this period."),
    ("{$NUT.TIME.PERIOD}", "5m",
     "Evaluation window of the threshold triggers (load, temperatures, input voltage and frequency, "
     "battery charge and runtime, server response time)."),
    ("{$NUT.ONBATTERY.RECOVERY.TIME}", "2m",
     "Hysteresis: 'Device is on battery' recovers only after the device stayed off battery for this period "
     "(no alert storm on a flickering mains)."),
    ("{$NUT.SERVER.RESPONSE.TIME.MAX.WARN}", "1",
     "Maximum time in seconds for one full poll of a server (LIST UPS + LIST VAR of every device)."),
    ("{$NUT.BATTERY.CHARGE.MIN.WARN}", "50",
     "Battery charge (%) below which a WARNING is raised. Can be used with the device as context."),
    ("{$NUT.BATTERY.CHARGE.MIN.CRIT}", "25",
     "Battery charge (%) below which a HIGH is raised. Can be used with the device as context."),
    ("{$NUT.BATTERY.CHARGE.HYSTERESIS}", "5",
     "Battery charge triggers recover only above threshold + this value (percentage points)."),
    ("{$NUT.BATTERY.RUNTIME.MIN.WARN}", "600",
     "Battery runtime (seconds) below which a WARNING is raised. Can be used with the device as context."),
    ("{$NUT.BATTERY.RUNTIME.MIN.CRIT}", "300",
     "Battery runtime (seconds) below which a HIGH is raised. Can be used with the device as context."),
    ("{$NUT.BATTERY.RUNTIME.HYSTERESIS}", "60",
     "Battery runtime triggers recover only above threshold + this value (seconds)."),
    ("{$NUT.BATTERY.TEMP.MAX.WARN}", "40", "Battery temperature (°C) for a WARNING. Device context allowed."),
    ("{$NUT.BATTERY.TEMP.MAX.CRIT}", "50", "Battery temperature (°C) for a HIGH. Device context allowed."),
    ("{$NUT.UPS.TEMP.MAX.WARN}", "45", "Device (ups.temperature) temperature (°C) for a WARNING. Device context allowed."),
    ("{$NUT.UPS.TEMP.MAX.CRIT}", "55", "Device (ups.temperature) temperature (°C) for a HIGH. Device context allowed."),
    ("{$NUT.AMBIENT.TEMP.MAX.WARN}", "35", "Ambient sensor temperature (°C) for a WARNING. Device context allowed."),
    ("{$NUT.AMBIENT.TEMP.MAX.CRIT}", "45", "Ambient sensor temperature (°C) for a HIGH. Device context allowed."),
    ("{$NUT.AMBIENT.HUMIDITY.MAX.WARN}", "80", "Ambient relative humidity (%) for a WARNING. Device context allowed."),
    ("{$NUT.TEMP.HYSTERESIS}", "3",
     "Temperature and humidity triggers recover only below threshold - this value."),
    ("{$NUT.LOAD.MAX.WARN}", "80", "Output load (%) for a WARNING. Device context allowed."),
    ("{$NUT.LOAD.MAX.CRIT}", "90", "Output load (%) for a HIGH. Device context allowed."),
    ("{$NUT.LOAD.HYSTERESIS}", "5", "Load triggers recover only below threshold - this value (percentage points)."),
    ("{$NUT.INPUT.VOLTAGE.DEVIATION.MAX.WARN}", "10",
     "Allowed deviation (%) of the input voltage from input.voltage.nominal. Device context allowed."),
    ("{$NUT.INPUT.VOLTAGE.MIN.WARN}", "90",
     "Lowest acceptable input voltage (V) for devices that do not report input.voltage.nominal (default: "
     "universal 100-240 V range). Device context allowed."),
    ("{$NUT.INPUT.VOLTAGE.MAX.WARN}", "264",
     "Highest acceptable input voltage (V) for devices that do not report input.voltage.nominal. "
     "Device context allowed."),
    ("{$NUT.INPUT.FREQUENCY.DEVIATION.MAX.WARN}", "5",
     "Allowed deviation (%) of the input frequency from input.frequency.nominal. Device context allowed."),
    ("{$NUT.INPUT.FREQUENCY.MIN.WARN}", "45",
     "Lowest acceptable input frequency (Hz) for devices that do not report input.frequency.nominal. "
     "Device context allowed."),
    ("{$NUT.INPUT.FREQUENCY.MAX.WARN}", "65",
     "Highest acceptable input frequency (Hz) for devices that do not report input.frequency.nominal. "
     "Device context allowed."),
    ("{$NUT.SELFTEST.FAIL.MATCHES}", "fail|error|warn|abort",
     "Case-insensitive regular expression: a ups.test.result that matches raises 'Last self-test failed'."),
    ("{$NUT.SEL.USAGE.MAX.WARN}", "80",
     "IPMI System Event Log (SEL) usage (%) above which a WARNING is raised (when published by the driver). "
     "Device context allowed."),
    ("{$NUT.LLD.FILTER.SENSOR.MATCHES}", ".*",
     "Discover only extended IPMI analog sensors (experimental.ipmi.sensor.*) whose key matches."),
    ("{$NUT.LLD.FILTER.SENSOR.NOT_MATCHES}", "CHANGE_IF_NEEDED",
     "Ignore extended IPMI analog sensors whose key matches."),
]
MACRO_NAMES = {m[0] for m in MACROS}
SECRET_MACROS = {"{$NUT.PASSWORD}"}


def M(name: str) -> str:
    assert name in MACRO_NAMES, name
    return name


def ctx(name: str) -> str:
    """Threshold macro with the device as context."""
    return M(name)[:-1] + ':"{#NUT.ID}"}'


# --------------------------------------------------------------------------
# JavaScript preprocessing (ES5: Zabbix runs Duktape)
# --------------------------------------------------------------------------
JS_DEVICE_DISCOVERY = r"""
// Input: exporter document. One LLD row per device; {#NUT.VARS} lists the variables the
// device publishes ('|a|b|'), used by the overrides to create only the items that exist.
var d = JSON.parse(value), devs = d.devices || {}, out = [], id, dev, vars, names, k;
for (id in devs) {
    if (!devs.hasOwnProperty(id)) continue;
    dev = devs[id];
    vars = dev.vars || {};
    names = (dev.known_vars && dev.known_vars.length) ? dev.known_vars.slice(0) : [];
    for (k in vars) {
        if (vars.hasOwnProperty(k) && names.indexOf(k) < 0) names.push(k);
    }
    // Real power is estimated from load x nominal real power when not reported.
    if (names.indexOf('ups.realpower') < 0 && names.indexOf('ups.load') >= 0
            && names.indexOf('ups.realpower.nominal') >= 0) names.push('ups.realpower');
    names.sort();
    out.push({
        '{#NUT.ID}': id,
        '{#NUT.NAME}': dev.name,
        '{#NUT.SERVER}': dev.server,
        '{#NUT.DESC}': dev.description || '',
        '{#NUT.TYPE}': dev.type || vars['device.type'] || 'ups',
        '{#NUT.VARS}': '|' + names.join('|') + '|'
    });
}
out.sort(function (a, b) { return a['{#NUT.ID}'] < b['{#NUT.ID}'] ? -1 : 1; });
return JSON.stringify(out);
""".strip()

JS_SERVER_DISCOVERY = r"""
var d = JSON.parse(value), s = d.servers || {}, out = [], id;
for (id in s) {
    if (!s.hasOwnProperty(id)) continue;
    out.push({'{#NUT.SERVER}': id, '{#NUT.SERVER.ADDRESS}': String(s[id].address),
              '{#NUT.SERVER.PORT}': String(s[id].port)});
}
out.sort(function (a, b) { return a['{#NUT.SERVER}'] < b['{#NUT.SERVER}'] ? -1 : 1; });
return JSON.stringify(out);
""".strip()

JS_COUNT = r"""
var o = JSON.parse(value)['%s'] || {}, n = 0, k;
for (k in o) { if (o.hasOwnProperty(k)) n++; }
return n;
""".strip()

JS_POWER_SOURCE = r"""
// ups.status flags -> 1 utility (OL), 2 battery (OB), 3 bypass (BYPASS), 4 output off (OFF), 0 unknown.
var v = JSON.parse(value).vars || {}, s = ' ' + (v['ups.status'] || '') + ' ';
if (v['ups.status'] === undefined) throw 'ups.status not available';
if (s.indexOf(' OFF ') >= 0) return 4;
if (s.indexOf(' BYPASS ') >= 0) return 3;
if (s.indexOf(' OB ') >= 0) return 2;
if (s.indexOf(' OL ') >= 0) return 1;
return 0;
""".strip()

JS_ALARM = r"""
var v = JSON.parse(value).vars || {};
if (JSON.parse(value).available !== 1) throw 'device not available';
return v['ups.alarm'] || '';
""".strip()

JS_REALPOWER = r"""
// ups.realpower when the device reports it, otherwise ups.load (%) x ups.realpower.nominal (W).
var v = JSON.parse(value).vars || {}, l, n;
if (v['ups.realpower'] !== undefined && v['ups.realpower'] !== '') return v['ups.realpower'];
l = parseFloat(v['ups.load']);
n = parseFloat(v['ups.realpower.nominal']);
if (isNaN(l) || isNaN(n)) throw 'real power not available';
return (l * n / 100).toFixed(1);
""".strip()

JS_RESPONSE_TIME = r"""
var t = JSON.parse(value).response_time;
if (t === null || t === undefined) throw 'server not connected';
return t;
""".strip()

JS_EXP_PSU_DISCOVERY = r"""
var d = JSON.parse(value), devs = d.devices || {}, out = [], id, vars, k, m, seen;
for (id in devs) {
    if (!devs.hasOwnProperty(id)) continue;
    vars = (devs[id] && devs[id].vars) || {};
    seen = {};
    for (k in vars) {
        if (!vars.hasOwnProperty(k)) continue;
        m = k.match(/^experimental\.psu\.([0-9]+)\.(voltage|current|power|present|status|state)$/);
        if (m && !seen[m[1]]) {
            seen[m[1]] = 1;
            out.push({'{#NUT.ID}': id, '{#NUT.PSU}': m[1]});
        }
    }
}
out.sort(function (a, b) {
    var ka = a['{#NUT.ID}'] + '/' + a['{#NUT.PSU}'], kb = b['{#NUT.ID}'] + '/' + b['{#NUT.PSU}'];
    return ka < kb ? -1 : (ka > kb ? 1 : 0);
});
return JSON.stringify(out);
""".strip()

JS_EXP_FAN_DISCOVERY = r"""
var d = JSON.parse(value), devs = d.devices || {}, out = [], id, vars, k, m, seen;
for (id in devs) {
    if (!devs.hasOwnProperty(id)) continue;
    vars = (devs[id] && devs[id].vars) || {};
    seen = {};
    for (k in vars) {
        if (!vars.hasOwnProperty(k)) continue;
        m = k.match(/^experimental\.fan\.([0-9]+)\.speed$/);
        if (m && !seen[m[1]]) {
            seen[m[1]] = 1;
            out.push({
                '{#NUT.ID}': id,
                '{#NUT.FAN}': m[1],
                '{#NUT.FAN.HAS_LC}': vars['experimental.fan.' + m[1] + '.speed.low.critical'] !== undefined ? '1' : '0'
            });
        }
    }
}
out.sort(function (a, b) {
    var ka = a['{#NUT.ID}'] + '/' + a['{#NUT.FAN}'], kb = b['{#NUT.ID}'] + '/' + b['{#NUT.FAN}'];
    return ka < kb ? -1 : (ka > kb ? 1 : 0);
});
return JSON.stringify(out);
""".strip()

JS_IPMI_SENSOR_DISCOVERY = r"""
var d = JSON.parse(value), devs = d.devices || {}, out = [], id, vars, k, m, s, unit;
for (id in devs) {
    if (!devs.hasOwnProperty(id)) continue;
    vars = (devs[id] && devs[id].vars) || {};
    for (k in vars) {
        if (!vars.hasOwnProperty(k)) continue;
        m = k.match(/^experimental\.ipmi\.sensor\.([a-z0-9_]+)\.value$/);
        if (!m) continue;
        s = m[1];
        unit = vars['experimental.ipmi.sensor.' + s + '.unit'] || '';
        if (unit === 'degrees C') unit = '°C';
        else if (unit === 'Volts') unit = 'V';
        else if (unit === 'Amps') unit = 'A';
        else if (unit === 'Watts') unit = 'W';
        out.push({
            '{#NUT.ID}': id,
            '{#NUT.SENSOR}': s,
            '{#NUT.SENSOR.UNIT}': unit,
            '{#NUT.SENSOR.ENTITY}': vars['experimental.ipmi.sensor.' + s + '.entity'] || ''
        });
    }
}
out.sort(function (a, b) {
    var ka = a['{#NUT.ID}'] + '/' + a['{#NUT.SENSOR}'], kb = b['{#NUT.ID}'] + '/' + b['{#NUT.SENSOR}'];
    return ka < kb ? -1 : (ka > kb ? 1 : 0);
});
return JSON.stringify(out);
""".strip()

JS_PERCENT_NUM = r"""
var m = String(value).match(/-?[0-9]+(?:\.[0-9]+)?/);
if (!m) throw 'not a number';
return m[0];
""".strip()


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def ref(key: str) -> str:
    return f"/{T}/{key}"


def dep(trg: dict) -> dict:
    d = {"name": trg["name"], "expression": trg["expression"]}
    if "recovery_expression" in trg:
        d["recovery_expression"] = trg["recovery_expression"]
    return d


def jsonpath(path: str, on_error: str = "DISCARD_VALUE", msg: str | None = None) -> dict:
    s = {"type": "JSONPATH", "parameters": [path]}
    if on_error == "CUSTOM_ERROR":
        s["error_handler"] = "CUSTOM_ERROR"
        s["error_handler_params"] = msg or "not found"
    elif on_error:
        s["error_handler"] = on_error
    return s


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code]}


def js_or_discard(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"}]


def heartbeat(macro: str) -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [M(macro)]}


FLAG = '"(^| )%s( |$)"'


def has_flag(key: str, flag: str) -> str:
    return f'find({ref(key)},,"regexp",{FLAG % flag})=1'


def no_flag(key: str, flag: str) -> str:
    return f'find({ref(key)},,"regexp",{FLAG % flag})=0'


# --------------------------------------------------------------------------
# Template items
# --------------------------------------------------------------------------
MASTER_KEY = 'vfs.file.contents["{$NUT.EXPORTER.FILE}"]'
SEQ_KEY = "nut.exporter.seq"
CONFIG_KEY = 'nut.exporter.config["{$NUT.SERVERS}","{$NUT.USERNAME}","{$NUT.PASSWORD}"]'

I_MASTER = {
    "uuid": uid("item/master"),
    "name": "NUT: Get exporter data",
    "type": "ZABBIX_PASSIVE",
    "key": MASTER_KEY,
    "delay": M("{$NUT.INTERVAL.FAST}"),
    "history": "0",
    "trends": "0",
    "value_type": "TEXT",
    "description": "Master item: the JSON document written every second by zabbix-nut-exporter (servers, devices "
                   "and every NUT variable). Read with the native agent key vfs.file.contents: no process is "
                   "spawned. Every other item of the template is a dependent item of this one.",
    "tags": tags(("component", "raw")),
}
I_SEQ = {
    "uuid": uid("item/seq"),
    "name": "NUT: Exporter sequence number",
    "type": "DEPENDENT",
    "key": SEQ_KEY,
    "delay": "0",
    "history": "7d",
    "trends": "0",
    "description": "Increments at each write of the exporter file. Used to detect a stopped exporter (the file "
                   "stays readable but no longer changes) and, by nodata(), an unreadable file. Not filtered by "
                   "'discard unchanged', on purpose, so that nodata() works.",
    "preprocessing": [jsonpath("$.exporter.seq", "")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "application")),
}
I_VERSION = {
    "uuid": uid("item/version"),
    "name": "NUT: Exporter version",
    "type": "DEPENDENT",
    "key": "nut.exporter.version",
    "delay": "0",
    "trends": "0",
    "value_type": "CHAR",
    "description": "Version of zabbix-nut-exporter.",
    "preprocessing": [jsonpath("$.exporter.version"), heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "application")),
}
I_SERVERS = {
    "uuid": uid("item/servers"),
    "name": "NUT: Servers polled",
    "type": "DEPENDENT",
    "key": "nut.exporter.servers",
    "delay": "0",
    "description": "Number of NUT servers the exporter is polling.",
    "preprocessing": [*js_or_discard(JS_COUNT % "servers"), heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "application")),
}
I_DEVICES = {
    "uuid": uid("item/devices"),
    "name": "NUT: Devices known",
    "type": "DEPENDENT",
    "key": "nut.exporter.devices",
    "delay": "0",
    "description": "Number of devices (UPS, PDU, power supplies...) served by all the polled NUT servers.",
    "preprocessing": [*js_or_discard(JS_COUNT % "devices"), heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "application")),
}
I_CONFIG = {
    "uuid": uid("item/config"),
    "name": "NUT: Exporter configuration",
    "type": "ZABBIX_PASSIVE",
    "key": CONFIG_KEY,
    "delay": M("{$NUT.INTERVAL.SLOW}"),
    "history": "7d",
    "trends": "0",
    "value_type": "CHAR",
    "description": "UserParameter of files/userparameter_nut_exporter.conf: hands {$NUT.SERVERS}, {$NUT.USERNAME} and "
                   "{$NUT.PASSWORD} to the exporter, which reconnects when they change. Returns 'OK: ...' or "
                   "'ERROR: ...'.",
    "preprocessing": [heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
    "tags": tags(("component", "application")),
}

TR_NODATA = {
    "uuid": uid("trigger/nodata"),
    "expression": f"nodata({ref(SEQ_KEY)},{M('{$NUT.NODATA.TIME}')})=1",
    "name": "NUT: No data from the exporter file",
    "event_name": "NUT: No data from the exporter file for {$NUT.NODATA.TIME}",
    "priority": "AVERAGE",
    "description": "The agent did not return {$NUT.EXPORTER.FILE} for {$NUT.NODATA.TIME}: agent unreachable, file "
                   "missing (exporter not installed or never started) or not readable by the agent user. UPS "
                   "alerts cannot be raised meanwhile. Check 'systemctl status zabbix-nut-exporter' and "
                   "'zabbix_get -s <host> -k vfs.file.contents[{$NUT.EXPORTER.FILE}]'.",
    "tags": tags(("scope", "availability")),
}
TR_STALE = {
    "uuid": uid("trigger/stale"),
    "expression": (f"max({ref(SEQ_KEY)},{M('{$NUT.EXPORTER.STALE.TIME}')})"
                   f"-min({ref(SEQ_KEY)},{M('{$NUT.EXPORTER.STALE.TIME}')})=0"),
    "name": "NUT: Exporter is not updating its data",
    "event_name": "NUT: Exporter is not updating its data (no new write for {$NUT.EXPORTER.STALE.TIME})",
    "opdata": "Sequence: {ITEM.LASTVALUE1}",
    "priority": "AVERAGE",
    "description": "The exporter file is readable but its sequence number has not changed for "
                   "{$NUT.EXPORTER.STALE.TIME}: the zabbix-nut-exporter service is stopped or blocked, and the "
                   "values shown are frozen. Check 'systemctl status zabbix-nut-exporter' and "
                   "'journalctl -u zabbix-nut-exporter'.",
    "dependencies": [dep(TR_NODATA)],
    "tags": tags(("scope", "availability")),
}
TR_CONFIG = {
    "uuid": uid("trigger/config"),
    "expression": f'find({ref(CONFIG_KEY)},,"regexp","^ERROR")=1',
    "name": "NUT: Exporter configuration rejected",
    "opdata": "{ITEM.LASTVALUE1}",
    "priority": "AVERAGE",
    "description": "The exporter refused {$NUT.SERVERS}, {$NUT.USERNAME} or {$NUT.PASSWORD} (syntax, characters not "
                   "allowed, state directory not writable): it keeps polling the previous servers. The operational "
                   "data shows the reason.",
    "dependencies": [dep(TR_NODATA)],
    "tags": tags(("scope", "availability")),
}
TR_NODEV = {
    "uuid": uid("trigger/nodevice"),
    "expression": f"last({ref('nut.exporter.devices')})=0",
    "name": "NUT: No device served by the NUT servers",
    "priority": "WARNING",
    "description": "The polled NUT servers answer but serve no device (empty LIST UPS): no ups.conf section, "
                   "or the wrong server in {$NUT.SERVERS}.",
    "dependencies": [dep(TR_STALE), dep(TR_NODATA)],
    "tags": tags(("scope", "availability")),
}
I_SEQ["triggers"] = [TR_NODATA, TR_STALE]
I_CONFIG["triggers"] = [TR_CONFIG]
I_DEVICES["triggers"] = [TR_NODEV]
BASE_DEPS = [TR_STALE, TR_NODATA]

# --------------------------------------------------------------------------
# Server discovery
# --------------------------------------------------------------------------
S = "{#NUT.SERVER}"
SRV_GET = f'nut.server.get["{S}"]'


def srv_item(seed: str, key: str, name: str, desc: str, pre: list, comp: str = "application", **extra) -> dict:
    it = {"uuid": uid("server/" + seed), "name": f"NUT server [{S}]: {name}", "type": "DEPENDENT",
          "key": key, "delay": "0"}
    it.update(extra)
    it["description"] = desc
    it["preprocessing"] = pre
    it["master_item"] = {"key": SRV_GET}
    it["tags"] = tags(("component", comp), ("nut-server", S))
    return it


S_GET = {
    "uuid": uid("server/get"),
    "name": f"NUT server [{S}]: Get data",
    "type": "DEPENDENT",
    "key": SRV_GET,
    "delay": "0",
    "history": "0",
    "trends": "0",
    "value_type": "TEXT",
    "description": "Intermediate master item: the part of the exporter document about this server.",
    "preprocessing": [jsonpath(f"$.servers['{S}']", "CUSTOM_ERROR", f"server {S} is not in the exporter data")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "raw"), ("nut-server", S)),
}
S_CONN = srv_item("connected", f'nut.server.connected["{S}"]', "Connection state",
                  "1 when the last poll of upsd succeeded. The exporter reports 0 only after 'retries' "
                  "consecutive failures (default 3).",
                  [jsonpath("$.connected"), heartbeat("{$NUT.HEARTBEAT}")],
                  trends="0", valuemap={"name": "NUT server connection"})
S_ERR = srv_item("error", f'nut.server.error["{S}"]', "Last error",
                 "Error of the last failed poll (connection refused, timeout, ERR ACCESS-DENIED...), empty when "
                 "connected.", [jsonpath("$.error"), heartbeat("{$NUT.HEARTBEAT}")], trends="0", value_type="CHAR")
S_RT = srv_item("response_time", f'nut.server.response_time["{S}"]', "Poll duration",
                "Duration of one full poll of the server (LIST UPS + LIST VAR of every device) over the "
                "persistent connection.", [*js_or_discard(JS_RESPONSE_TIME)], value_type="FLOAT", units="s")
S_NDEV = srv_item("devices", f'nut.server.devices["{S}"]', "Devices",
                  "Number of devices listed by LIST UPS.", [jsonpath("$.devices"), heartbeat("{$NUT.HEARTBEAT}")])
S_VER = srv_item("version", f'nut.server.version["{S}"]', "upsd version",
                 "Answer of the VER command.", [jsonpath("$.version"), heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
                 comp="inventory", trends="0", value_type="CHAR")

TS_DOWN = {
    "uuid": uid("server_trigger/down"),
    "expression": f"last({ref(S_CONN['key'])})=0",
    "name": f"NUT server [{S}]: Server is unreachable",
    "opdata": "Error: {ITEM.LASTVALUE2}",
    "priority": "HIGH",
    "description": "The exporter cannot poll upsd on this server: service stopped, firewall, LISTEN directive of "
                   "upsd.conf, wrong address in {$NUT.SERVERS}, or (ERR ACCESS-DENIED) the credentials. Device "
                   "states are unknown, so power events cannot be detected. Device triggers of this server are "
                   "replaced by this single alert.",
    "dependencies": [dep(t) for t in BASE_DEPS],
    "tags": tags(("scope", "availability")),
}
# include the error item so that {ITEM.LASTVALUE2} is the error text
TS_DOWN["expression"] += f' and length(last({ref(S_ERR["key"])}))>=0'
TS_SLOW = {
    "uuid": uid("server_trigger/slow"),
    "expression": f"min({ref(S_RT['key'])},{M('{$NUT.TIME.PERIOD}')})>{M('{$NUT.SERVER.RESPONSE.TIME.MAX.WARN}')}",
    "name": f"NUT server [{S}]: Slow response",
    "event_name": f"NUT server [{S}]: Slow response (poll over {{$NUT.SERVER.RESPONSE.TIME.MAX.WARN}}s for {{$NUT.TIME.PERIOD}})",
    "opdata": "Current: {ITEM.LASTVALUE1}",
    "priority": "WARNING",
    "description": "A full poll of the server takes more than {$NUT.SERVER.RESPONSE.TIME.MAX.WARN}s for "
                   "{$NUT.TIME.PERIOD}: overloaded host, slow network, or a driver that answers slowly.",
    "dependencies": [dep(TS_DOWN)] + [dep(t) for t in BASE_DEPS],
    "tags": tags(("scope", "performance")),
}

SERVER_RULE = {
    "uuid": uid("discovery/server"),
    "name": "NUT server discovery",
    "type": "DEPENDENT",
    "key": "nut.server.discovery",
    "delay": "0",
    "filter": {"evaltype": "AND", "conditions": [
        {"macro": S, "value": M("{$NUT.LLD.FILTER.SERVER.MATCHES}"), "formulaid": "A"},
        {"macro": S, "value": M("{$NUT.LLD.FILTER.SERVER.NOT_MATCHES}"), "operator": "NOT_MATCHES_REGEX",
         "formulaid": "B"},
    ]},
    "lifetime": "7d",
    "enabled_lifetime_type": "DISABLE_NEVER",
    "description": "Discovers the NUT servers polled by the exporter ({$NUT.SERVERS}): connection state, errors, "
                   "poll duration, upsd version.",
    "item_prototypes": [],
    "trigger_prototypes": [TS_DOWN],
    "master_item": {"key": MASTER_KEY},
    "preprocessing": [js(JS_SERVER_DISCOVERY), heartbeat("{$NUT.LLD.HEARTBEAT}")],
}
S_RT["trigger_prototypes"] = [TS_SLOW]
SERVER_RULE["item_prototypes"] = sorted([S_GET, S_CONN, S_ERR, S_RT, S_NDEV, S_VER], key=lambda x: x["key"])

# --------------------------------------------------------------------------
# Device discovery
# --------------------------------------------------------------------------
D = "{#NUT.ID}"
DEV_GET = f'nut.device.get["{D}"]'
D_PREFIX = f"NUT [{D}]: "

# NUT variables collected when the device publishes them:
# (variable, name, units, value_type, component, kind, description)
#   kind: "fast" (heartbeat {$NUT.HEARTBEAT}) or "inv" (heartbeat {$NUT.HEARTBEAT.INVENTORY})
VARIABLES: list[tuple[str, str, str, str, str, str, str]] = [
    ("device.mfr", "Manufacturer", "", "CHAR", "inventory", "inv", "Device manufacturer."),
    ("device.model", "Model", "", "CHAR", "inventory", "inv", "Device model."),
    ("device.serial", "Serial number", "", "CHAR", "inventory", "inv", "Device serial number."),
    ("device.part", "Part number", "", "CHAR", "inventory", "inv", "Device part number."),
    ("device.type", "Device type", "", "CHAR", "inventory", "inv",
     "NUT device type: ups, pdu, scd (solar controller), psu (power supply unit), ats (transfer switch)."),
    ("driver.name", "Driver name", "", "CHAR", "inventory", "inv", "NUT driver serving the device."),
    ("driver.version", "Driver version", "", "CHAR", "inventory", "inv", "Version of the NUT driver."),
    ("ups.firmware", "Firmware version", "", "CHAR", "inventory", "inv", "Device firmware version."),
    ("battery.type", "Battery chemistry", "", "CHAR", "inventory", "inv", "Battery chemistry (PbAc, Li-ion...)."),
    ("battery.mfr.date", "Battery manufacturing date", "", "CHAR", "inventory", "inv",
     "Battery manufacturing date, as reported."),
    ("battery.date", "Battery installation date", "", "CHAR", "inventory", "inv",
     "Battery installation or last replacement date, as reported."),
    ("ups.test.result", "Self-test result", "", "CHAR", "health", "fast",
     "Result of the last self-test (for example 'Done and passed', 'Done and warning', 'Aborted')."),
    ("battery.charge", "Battery charge", "%", "FLOAT", "power", "fast", "Battery charge."),
    ("battery.charge.low", "Battery charge low threshold", "%", "FLOAT", "power", "inv",
     "Charge at which the device declares 'low battery' (LB)."),
    ("battery.charge.warning", "Battery charge warning threshold", "%", "FLOAT", "power", "inv",
     "Charge at which the device warns."),
    ("battery.runtime", "Battery runtime", "s", "FLOAT", "power", "fast",
     "Estimated runtime on battery at the current load."),
    ("battery.runtime.low", "Battery runtime low threshold", "s", "FLOAT", "power", "inv",
     "Runtime at which the device declares 'low battery' (LB)."),
    ("battery.voltage", "Battery voltage", "V", "FLOAT", "power", "fast", "Battery voltage."),
    ("battery.voltage.nominal", "Battery nominal voltage", "V", "FLOAT", "power", "inv", "Nominal battery voltage."),
    ("battery.current", "Battery current", "A", "FLOAT", "power", "fast", "Battery current."),
    ("battery.temperature", "Battery temperature", "°C", "FLOAT", "temperature", "fast", "Battery temperature."),
    ("input.voltage", "Input voltage", "V", "FLOAT", "power", "fast", "Input (mains) voltage."),
    ("input.voltage.nominal", "Input nominal voltage", "V", "FLOAT", "power", "inv", "Nominal input voltage."),
    ("input.transfer.low", "Input low transfer voltage", "V", "FLOAT", "power", "inv",
     "Input voltage below which the device switches to battery (or boosts)."),
    ("input.transfer.high", "Input high transfer voltage", "V", "FLOAT", "power", "inv",
     "Input voltage above which the device switches to battery (or trims)."),
    ("input.frequency", "Input frequency", "Hz", "FLOAT", "power", "fast", "Input (mains) frequency."),
    ("input.frequency.nominal", "Input nominal frequency", "Hz", "FLOAT", "power", "inv", "Nominal input frequency."),
    ("input.current", "Input current", "A", "FLOAT", "power", "fast", "Input current."),
    ("output.voltage", "Output voltage", "V", "FLOAT", "power", "fast", "Output voltage."),
    ("output.voltage.nominal", "Output nominal voltage", "V", "FLOAT", "power", "inv", "Nominal output voltage."),
    ("output.frequency", "Output frequency", "Hz", "FLOAT", "power", "fast", "Output frequency."),
    ("output.current", "Output current", "A", "FLOAT", "power", "fast", "Output current."),
    ("ups.load", "Load", "%", "FLOAT", "power", "fast", "Output load, in % of the nominal capacity."),
    ("ups.realpower.nominal", "Nominal real power", "W", "FLOAT", "power", "inv", "Nominal real power (capacity)."),
    ("ups.power", "Apparent power", "VA", "FLOAT", "power", "fast", "Apparent output power."),
    ("ups.power.nominal", "Nominal apparent power", "VA", "FLOAT", "power", "inv", "Nominal apparent power."),
    ("ups.temperature", "Device temperature", "°C", "FLOAT", "temperature", "fast", "Internal device temperature."),
    ("ambient.temperature", "Ambient temperature", "°C", "FLOAT", "temperature", "fast",
     "Temperature of the external sensor, if any."),
    ("ambient.temperature.high.warning", "Ambient temperature high warning threshold", "°C", "FLOAT", "temperature", "inv",
     "High warning threshold published by the device or BMC for the ambient sensor."),
    ("ambient.temperature.high.critical", "Ambient temperature high critical threshold", "°C", "FLOAT", "temperature", "inv",
     "High critical threshold published by the device or BMC for the ambient sensor."),
    ("ambient.humidity", "Ambient humidity", "%", "FLOAT", "humidity", "fast",
     "Relative humidity of the external sensor, if any."),
    ("experimental.redundancy.psu", "PSU redundancy", "", "CHAR", "power", "fast",
     "Power supply redundancy state published by an IPMI/PDU NUT driver (e.g. 'Fully Redundant')."),
    ("experimental.redundancy.fan", "Fan redundancy", "", "CHAR", "health", "fast",
     "Fan redundancy state published by an IPMI/PDU NUT driver (e.g. 'Fully Redundant')."),
    ("experimental.dell.energy.cumulative", "Cumulative energy (BMC)", "kWh", "FLOAT", "power", "fast",
     "Cumulative AC energy counter maintained by the server BMC (Dell OEM powermonitor)."),
    ("experimental.dell.power.peak", "Peak power (BMC)", "W", "FLOAT", "power", "fast",
     "System peak active power recorded by the server BMC."),
    ("experimental.dell.current", "Input current fine (BMC)", "A", "FLOAT", "power", "fast",
     "Fine-resolution AC input current reported by Dell OEM powerconsumption."),
    ("experimental.dell.power.warning", "Power warning threshold (BMC)", "W", "FLOAT", "power", "inv",
     "System power warning threshold configured on the server BMC."),
    ("experimental.dell.power.failure", "Power failure threshold (BMC)", "W", "FLOAT", "power", "inv",
     "System power critical/failure threshold configured on the server BMC."),
    ("experimental.chassis.power", "Chassis power state", "", "CHAR", "power", "fast",
     "Chassis power state reported by IPMI ('on' or 'off')."),
    ("experimental.chassis.power_overload", "Chassis power overload", "", "CHAR", "health", "fast",
     "Chassis power overload flag reported by IPMI ('true' or 'false')."),
    ("experimental.chassis.main_power_fault", "Chassis main power fault", "", "CHAR", "health", "fast",
     "Chassis main power fault flag reported by IPMI ('true' or 'false')."),
    ("experimental.chassis.drive_fault", "Chassis drive fault", "", "CHAR", "health", "fast",
     "Chassis drive fault flag reported by IPMI ('true' or 'false')."),
    ("experimental.chassis.cooling_fan_fault", "Chassis cooling/fan fault", "", "CHAR", "health", "fast",
     "Chassis cooling or fan fault flag reported by IPMI ('true' or 'false')."),
    ("experimental.chassis.chassis_intrusion", "Chassis intrusion", "", "CHAR", "health", "fast",
     "Chassis intrusion sensor state reported by IPMI ('active' or 'inactive')."),
    ("experimental.sel.entries", "SEL entries", "", "UNSIGNED", "health", "fast",
     "Number of entries in the IPMI System Event Log (SEL)."),
    ("experimental.sel.percent_used", "SEL usage", "%", "FLOAT", "health", "fast",
     "Percentage of IPMI System Event Log (SEL) space used."),
    ("experimental.sel.overflow", "SEL overflow", "", "CHAR", "health", "fast",
     "IPMI System Event Log (SEL) overflow flag ('true' or 'false')."),
    ("experimental.sel.last.1", "SEL latest entry", "", "CHAR", "health", "fast",
     "Most recent event recorded in the IPMI System Event Log (SEL)."),
]

GATED: dict[str, str] = {}      # item prototype name -> NUT variable whose presence creates it


def dev_item(seed: str, key: str, name: str, desc: str, pre: list, comp: str, master: str = DEV_GET,
             **extra) -> dict:
    it = {"uuid": uid("device/" + seed), "name": D_PREFIX + name, "type": "DEPENDENT", "key": key, "delay": "0"}
    it.update(extra)
    it["description"] = desc
    it["preprocessing"] = pre
    it["master_item"] = {"key": master}
    it["tags"] = tags(("component", comp), ("nut-device", D))
    return it


D_GET = {
    "uuid": uid("device/get"),
    "name": D_PREFIX + "Get data",
    "type": "DEPENDENT",
    "key": DEV_GET,
    "delay": "0",
    "history": "0",
    "trends": "0",
    "value_type": "TEXT",
    "description": "Intermediate master item: the part of the exporter document about this device (availability "
                   "and every NUT variable).",
    "preprocessing": [jsonpath(f"$.devices['{D}']", "CUSTOM_ERROR", f"device {D} is not in the exporter data")],
    "master_item": {"key": MASTER_KEY},
    "tags": tags(("component", "raw"), ("nut-device", D)),
}
D_AVAIL = dev_item("available", f'nut.device.available["{D}"]', "Availability",
                   "1 when upsd returns the variables of the device; 0 when the driver lost the device "
                   "(upsd answers ERR DATA-STALE or ERR DRIVER-NOT-CONNECTED) or the server is unreachable.\n"
                   "0 - Not available\n1 - Available",
                   [jsonpath("$.available"), heartbeat("{$NUT.HEARTBEAT}")], "health", trends="0",
                   valuemap={"name": "NUT device availability"})
D_SRV = dev_item("server_connected", f'nut.device.server_connected["{D}"]', "Server connection",
                 "Connection state of the NUT server that serves this device (used to raise a single alert when "
                 "the whole server is unreachable).\n0 - Disconnected\n1 - Connected",
                 [jsonpath("$.server_connected"), heartbeat("{$NUT.HEARTBEAT}")], "health", trends="0",
                 valuemap={"name": "NUT server connection"})
D_ERR = dev_item("error", f'nut.device.error["{D}"]', "Last error",
                 "Error returned by upsd for this device (DATA-STALE, DRIVER-NOT-CONNECTED...), empty when available.",
                 [jsonpath("$.error"), heartbeat("{$NUT.HEARTBEAT}")], "health", trends="0", value_type="CHAR")
D_STATUS = dev_item("ups.status", f'nut.ups.status["{D}"]', "Status",
                    "ups.status: space separated flags. OL on line (mains), OB on battery, LB low battery, "
                    "HB high battery, RB replace battery, CHRG charging, DISCHRG discharging, BYPASS on bypass, "
                    "CAL calibrating, OFF output off, OVER overloaded, TRIM trimming voltage, BOOST boosting "
                    "voltage, FSD forced shutdown, ALARM alarm (see ups.alarm), TEST self-test running.",
                    [jsonpath("$.vars['ups.status']"), heartbeat("{$NUT.HEARTBEAT}")], "health", trends="0",
                    value_type="CHAR")
D_SOURCE = dev_item("power_source", f'nut.ups.power_source["{D}"]', "Power source",
                    "Power source decoded from ups.status, for graphs and dashboards.\n0 - Unknown\n"
                    "1 - Utility (OL)\n2 - Battery (OB)\n3 - Bypass (BYPASS)\n4 - Output off (OFF)",
                    [*js_or_discard(JS_POWER_SOURCE), heartbeat("{$NUT.HEARTBEAT}")], "power", trends="0",
                    valuemap={"name": "NUT power source"})
D_ALARM = dev_item("ups.alarm", f'nut.ups.alarm["{D}"]', "Alarm",
                   "ups.alarm: alarm text published by the driver (empty when there is no alarm).",
                   [*js_or_discard(JS_ALARM), heartbeat("{$NUT.HEARTBEAT}")], "health", trends="0", value_type="CHAR")

VAR_ITEMS: dict[str, dict] = {}
for var, name, units, vt, comp, kind, desc in VARIABLES:
    hb = "{$NUT.HEARTBEAT}" if kind == "fast" else "{$NUT.HEARTBEAT.INVENTORY}"
    extra = {"value_type": vt}
    if units:
        extra["units"] = units
    if vt == "CHAR":
        extra["trends"] = "0"
    pre = [jsonpath(f"$.vars['{var}']")]
    if var == "experimental.sel.percent_used":
        pre += js_or_discard(JS_PERCENT_NUM)
    pre.append(heartbeat(hb))
    it = dev_item(var, f'nut.{var}["{D}"]', name, f"NUT variable {var}. {desc}",
                  pre, comp, **extra)
    VAR_ITEMS[var] = it
    GATED[it["name"]] = var

D_REALPOWER = dev_item("ups.realpower", f'nut.ups.realpower["{D}"]', "Real power",
                       "NUT variable ups.realpower (W). When the device does not report it, it is estimated as "
                       "ups.load x ups.realpower.nominal / 100 (the item is created only if one of the two is "
                       "possible).", [*js_or_discard(JS_REALPOWER), heartbeat("{$NUT.HEARTBEAT}")], "power",
                       value_type="FLOAT", units="W")
VAR_ITEMS["ups.realpower"] = D_REALPOWER
GATED[D_REALPOWER["name"]] = "ups.realpower"

V = VAR_ITEMS
DEV_ITEMS = [D_GET, D_AVAIL, D_SRV, D_ERR, D_STATUS, D_SOURCE, D_ALARM] + list(VAR_ITEMS.values())

# --------------------------------------------------------------------------
# Device trigger prototypes
# --------------------------------------------------------------------------
TRIGGERS: list[dict] = []       # all device trigger prototypes, in order
TRG_TYPE_ONLY: dict[str, tuple[str, str]] = {}   # name -> (operator, regex on {#NUT.TYPE}) to NOT discover
TRG_UNLESS_VAR: dict[str, str] = {}              # name -> NUT variable whose presence disables the trigger


def trigger(seed: str, name: str, expression: str, priority: str, desc: str, scope: str,
            deps: list[dict] | None = None, **fields) -> dict:
    t = {"uuid": uid("device_trigger/" + seed), "expression": expression}
    rec = fields.pop("recovery_expression", None)
    if rec:
        t["recovery_mode"] = "RECOVERY_EXPRESSION"
        t["recovery_expression"] = rec
    t["name"] = D_PREFIX + name
    for k in ("event_name", "opdata"):
        if k in fields:
            t[k] = fields.pop(k)
    if fields.pop("manual_close", False):
        t["manual_close"] = "YES"
    t["priority"] = priority
    t["description"] = desc
    t["dependencies"] = [dep(d) for d in (deps or [])] + [dep(x) for x in BASE_DEPS]
    t["tags"] = tags(("scope", scope))
    assert not fields, fields
    TRIGGERS.append(t)
    return t


K = lambda it: it["key"]  # noqa: E731
P = M("{$NUT.TIME.PERIOD}")

T_COMM = trigger(
    "comm", "Communication with the device lost",
    f"last({ref(K(D_AVAIL))})=0 and last({ref(K(D_SRV))})=1 and length(last({ref(K(D_ERR))}))>=0",
    "HIGH",
    "upsd is reachable but no longer gets data from this device: the driver lost it (USB/serial cable, network "
    "card, IPMI, driver crashed). upsd answers ERR DATA-STALE (no update within MAXAGE) or ERR "
    "DRIVER-NOT-CONNECTED. Power events of this device cannot be detected and the shutdown logic of upsmon may "
    "act on stale data. Check 'upsc <device>@<server>', 'upsdrvctl status' and the driver logs. When the whole "
    "server is unreachable, only the server trigger is raised.",
    "availability", opdata="Error: {ITEM.LASTVALUE3}")
COMM = [T_COMM]
T_FSD = trigger("fsd", "Forced shutdown in progress (FSD)", has_flag(K(D_STATUS), "FSD"), "HIGH",
                "The primary upsmon set the forced shutdown flag: protected systems are shutting down now.",
                "availability", COMM, opdata="Status: {ITEM.LASTVALUE1}")
T_LB = trigger("lb", "Battery is low (LB)", has_flag(K(D_STATUS), "LB"), "HIGH",
               "The device reports a low battery: when it is also on battery, upsmon starts the shutdown of the "
               "protected systems. Restore mains power or reduce the load.",
               "availability", [T_FSD] + COMM, opdata="Status: {ITEM.LASTVALUE1}")
OB = FLAG % "OB"
T_OB = trigger(
    "ob", "Device is on battery (OB)", has_flag(K(D_STATUS), "OB"), "AVERAGE",
    "Mains power failed or is out of tolerance: the load runs on battery. Recovers once the device has been off "
    "battery for {$NUT.ONBATTERY.RECOVERY.TIME} (hysteresis against a flickering mains). See the battery "
    "charge and runtime items for the remaining autonomy.",
    "availability", [T_LB, T_FSD] + COMM,
    recovery_expression=(f'{no_flag(K(D_STATUS), "OB")} and count({ref(K(D_STATUS))},'
                         f'{M("{$NUT.ONBATTERY.RECOVERY.TIME}")},"regexp",{OB})=0'),
    opdata="Status: {ITEM.LASTVALUE1}")
T_PSU = trigger("psu", "Power supply is not delivering power",
                f'{no_flag(K(D_STATUS), "OL")} and length(last({ref(K(D_STATUS))}))>0', "HIGH",
                "This device is a power supply unit (device.type = psu, for example a server PSU read by "
                "nut-ipmipsu) and its status is no longer OL: the unit failed, lost its input or was removed. "
                "With redundant supplies the server keeps running on the other unit, without redundancy.",
                "availability", COMM, opdata="Status: {ITEM.LASTVALUE1}")
TRG_TYPE_ONLY[T_PSU["name"]] = ("NOT_MATCHES_REGEX", "^psu$")
T_OFF = trigger("off", "Output is off (OFF)", has_flag(K(D_STATUS), "OFF"), "HIGH",
                "The device does not power its outlets (switched off, shutdown after a power failure, or failed).",
                "availability", [T_FSD] + COMM, opdata="Status: {ITEM.LASTVALUE1}")
TRG_TYPE_ONLY[T_OFF["name"]] = ("MATCHES_REGEX", "^psu$")
T_OVER = trigger("over", "Device is overloaded (OVER)", has_flag(K(D_STATUS), "OVER"), "HIGH",
                 "The load exceeds the capacity of the device: it may shut down or switch to bypass. Reduce the "
                 "load.", "performance", COMM, opdata="Status: {ITEM.LASTVALUE1}")
T_BYPASS = trigger("bypass", "Output is on bypass (BYPASS)", has_flag(K(D_STATUS), "BYPASS"), "AVERAGE",
                   "The load is fed directly by the mains, without protection (manual bypass, overload or "
                   "internal fault).", "availability", [T_OVER, T_OFF] + COMM, opdata="Status: {ITEM.LASTVALUE1}")
T_RB = trigger("rb", "Battery needs replacement (RB)", has_flag(K(D_STATUS), "RB"), "AVERAGE",
               "The device reports that its battery must be replaced: the runtime during an outage may be far "
               "shorter than expected.", "availability", COMM, opdata="Status: {ITEM.LASTVALUE1}")
T_ALARM = trigger(
    "alarm", "Device alarm",
    f'{has_flag(K(D_STATUS), "ALARM")} or length(last({ref(K(D_ALARM))}))>0', "AVERAGE",
    "The device raised an alarm (ALARM flag or ups.alarm text): the operational data shows the text. Common "
    "causes: internal fault, fan failure, wiring fault, battery disconnected.",
    "availability", [T_OVER, T_RB, T_FSD] + COMM, opdata="{ITEM.LASTVALUE2}")
T_TEST = trigger(
    "selftest", "Last self-test failed",
    f'find({ref(K(V["ups.test.result"]))},,"iregexp","{M("{$NUT.SELFTEST.FAIL.MATCHES}")}")=1', "AVERAGE",
    "The result of the last battery self-test matches {$NUT.SELFTEST.FAIL.MATCHES}: the battery is likely worn "
    "out. Replace it or run a new test after a full charge.",
    "availability", [T_RB] + COMM, opdata="Result: {ITEM.LASTVALUE1}")
SERIAL = ref(K(V["device.serial"]))
T_REPLACED = trigger(
    "replaced", "Device has been replaced (new serial number received)",
    f"last({SERIAL},#1)<>last({SERIAL},#2) and length(last({SERIAL}))>0", "INFO",
    "The serial number changed: the device was replaced. Acknowledge and close manually.", "notice",
    manual_close=True, opdata="Serial: {ITEM.LASTVALUE1}")


def threshold_pair(seed: str, item: dict, what: str, macro_warn: str, macro_crit: str, hyst: str, low: bool,
                   scope: str, unit: str, desc: str, extra_deps: list[dict]) -> tuple[dict, dict]:
    """WARNING + HIGH with recovery hysteresis. low=True: alert below the threshold."""
    k = ref(K(item))
    out = []
    for sev, macro in (("HIGH", macro_crit), ("WARNING", macro_warn)):
        th = ctx(macro)
        if low:
            expr = f"max({k},{P})<{th}"
            rec = f"min({k},{P})>={th}+{M(hyst)}"
            word = "below"
        else:
            expr = f"min({k},{P})>{th}"
            rec = f"max({k},{P})<{th}-{M(hyst)}"
            word = "over"
        level = "critical" if sev == "HIGH" else "warning"
        deps = ([out[0]] if out else []) + extra_deps
        out.append(trigger(
            f"{seed}.{level}", f"{what} is {'low' if low else 'high'} ({level})", expr, sev,
            desc + f" Recovers when the value stays {'above' if low else 'below'} the threshold "
            f"{'+' if low else '-'} {M(hyst)} for {{$NUT.TIME.PERIOD}} (hysteresis).",
            scope, deps, recovery_expression=rec,
            event_name=f"{D_PREFIX}{what} is {'low' if low else 'high'} ({word} {th}{unit} for {{$NUT.TIME.PERIOD}})",
            opdata="Current: {ITEM.LASTVALUE1}"))
    return out[0], out[1]


T_CHARGE = threshold_pair("charge", V["battery.charge"], "Battery charge", "{$NUT.BATTERY.CHARGE.MIN.WARN}",
                          "{$NUT.BATTERY.CHARGE.MIN.CRIT}", "{$NUT.BATTERY.CHARGE.HYSTERESIS}", True, "capacity", "%",
                          "The battery charge is low: after an outage it is still recharging, otherwise the "
                          "battery or the charger is failing. The autonomy for the next outage is reduced.",
                          [T_LB] + COMM)
T_RUNTIME = threshold_pair("runtime", V["battery.runtime"], "Battery runtime", "{$NUT.BATTERY.RUNTIME.MIN.WARN}",
                           "{$NUT.BATTERY.RUNTIME.MIN.CRIT}", "{$NUT.BATTERY.RUNTIME.HYSTERESIS}", True, "capacity",
                           "s", "The estimated runtime on battery at the current load is short: reduce the load, "
                           "check the battery.", [T_LB] + COMM)
T_BTEMP = threshold_pair("battery.temperature", V["battery.temperature"], "Battery temperature",
                         "{$NUT.BATTERY.TEMP.MAX.WARN}", "{$NUT.BATTERY.TEMP.MAX.CRIT}", "{$NUT.TEMP.HYSTERESIS}",
                         False, "performance", "°C",
                         "Heat shortens battery life (lead-acid: about half per +10 °C above 25 °C). Check the "
                         "room cooling and the ventilation of the device.", COMM)
T_UTEMP = threshold_pair("ups.temperature", V["ups.temperature"], "Device temperature", "{$NUT.UPS.TEMP.MAX.WARN}",
                         "{$NUT.UPS.TEMP.MAX.CRIT}", "{$NUT.TEMP.HYSTERESIS}", False, "performance", "°C",
                         "The internal temperature of the device is high: check cooling, fans and load.", COMM)
T_ATEMP = threshold_pair("ambient.temperature", V["ambient.temperature"], "Ambient temperature",
                         "{$NUT.AMBIENT.TEMP.MAX.WARN}", "{$NUT.AMBIENT.TEMP.MAX.CRIT}", "{$NUT.TEMP.HYSTERESIS}",
                         False, "performance", "°C", "The ambient sensor of the device reports a high temperature.",
                         COMM)
TRG_UNLESS_VAR[T_ATEMP[0]["name"]] = "ambient.temperature.high.critical"
TRG_UNLESS_VAR[T_ATEMP[1]["name"]] = "ambient.temperature.high.warning"
_at, _at_w, _at_c = (ref(K(V["ambient.temperature"])), ref(K(V["ambient.temperature.high.warning"])),
                     ref(K(V["ambient.temperature.high.critical"])))
T_ATEMP_BMC_CRIT = trigger(
    "ambient.temperature.bmc.critical", "Ambient temperature exceeds BMC critical threshold",
    f"min({_at},{P})>last({_at_c})", "HIGH",
    "The ambient temperature exceeds the high critical threshold published by the device/BMC.",
    "performance", COMM,
    recovery_expression=f"max({_at},{P})<last({_at_c})-{M('{$NUT.TEMP.HYSTERESIS}')}",
    opdata="Current: {ITEM.LASTVALUE1}, BMC critical: {ITEM.LASTVALUE2}")
T_ATEMP_BMC_WARN = trigger(
    "ambient.temperature.bmc.warning", "Ambient temperature exceeds BMC warning threshold",
    f"min({_at},{P})>last({_at_w})", "WARNING",
    "The ambient temperature exceeds the high warning threshold published by the device/BMC.",
    "performance", [T_ATEMP_BMC_CRIT] + COMM,
    recovery_expression=f"max({_at},{P})<last({_at_w})-{M('{$NUT.TEMP.HYSTERESIS}')}",
    opdata="Current: {ITEM.LASTVALUE1}, BMC warning: {ITEM.LASTVALUE2}")
T_LOAD = threshold_pair("load", V["ups.load"], "Load", "{$NUT.LOAD.MAX.WARN}", "{$NUT.LOAD.MAX.CRIT}",
                        "{$NUT.LOAD.HYSTERESIS}", False, "capacity", "%",
                        "The load is close to the capacity of the device: the runtime on battery is short and an "
                        "inrush may overload it.", [T_OVER] + COMM)

_hum = ref(K(V["ambient.humidity"]))
T_HUM = trigger("ambient.humidity", "Ambient humidity is high", f"min({_hum},{P})>{ctx('{$NUT.AMBIENT.HUMIDITY.MAX.WARN}')}",
                "WARNING", "The ambient sensor of the device reports a high relative humidity (condensation risk).",
                "performance", COMM,
                recovery_expression=f"max({_hum},{P})<{ctx('{$NUT.AMBIENT.HUMIDITY.MAX.WARN}')}-{M('{$NUT.TEMP.HYSTERESIS}')}",
                event_name=f"{D_PREFIX}Ambient humidity is high (over {ctx('{$NUT.AMBIENT.HUMIDITY.MAX.WARN}')}% for {{$NUT.TIME.PERIOD}})",
                opdata="Current: {ITEM.LASTVALUE1}")

_iv, _ivn = ref(K(V["input.voltage"])), ref(K(V["input.voltage.nominal"]))
_dv = ctx("{$NUT.INPUT.VOLTAGE.DEVIATION.MAX.WARN}")
T_IV_NOM = trigger(
    "input.voltage.nominal", "Input voltage is out of range",
    f"min({_iv},{P})>0 and (min({_iv},{P})>last({_ivn})*(100+{_dv})/100 or max({_iv},{P})<last({_ivn})*(100-{_dv})/100)",
    "AVERAGE",
    "The input voltage deviates from input.voltage.nominal by more than {$NUT.INPUT.VOLTAGE.DEVIATION.MAX.WARN}% "
    "for {$NUT.TIME.PERIOD}: the device trims/boosts or will switch to battery. A zero voltage (outage) is left "
    "to the 'on battery' trigger.",
    "availability", [T_OB, T_PSU] + COMM,
    event_name=f"{D_PREFIX}Input voltage is out of range (more than {_dv}% from nominal for {{$NUT.TIME.PERIOD}})",
    opdata="Current: {ITEM.LASTVALUE1}, nominal: {ITEM.LASTVALUE2}")
_vmin, _vmax = ctx("{$NUT.INPUT.VOLTAGE.MIN.WARN}"), ctx("{$NUT.INPUT.VOLTAGE.MAX.WARN}")
T_IV_ABS = trigger(
    "input.voltage.absolute", "Input voltage is out of the acceptable range",
    f"min({_iv},{P})>0 and (min({_iv},{P})>{_vmax} or max({_iv},{P})<{_vmin})", "AVERAGE",
    "The input voltage is outside {$NUT.INPUT.VOLTAGE.MIN.WARN}-{$NUT.INPUT.VOLTAGE.MAX.WARN} V for "
    "{$NUT.TIME.PERIOD}. Used only for devices that do not report input.voltage.nominal; set the range per "
    "device with context macros.",
    "availability", [T_OB, T_PSU] + COMM,
    event_name=f"{D_PREFIX}Input voltage is out of range ({_vmin}-{_vmax}V for {{$NUT.TIME.PERIOD}})",
    opdata="Current: {ITEM.LASTVALUE1}")
TRG_UNLESS_VAR[T_IV_ABS["name"]] = "input.voltage.nominal"

_if, _ifn = ref(K(V["input.frequency"])), ref(K(V["input.frequency.nominal"]))
_df = ctx("{$NUT.INPUT.FREQUENCY.DEVIATION.MAX.WARN}")
T_IF_NOM = trigger(
    "input.frequency.nominal", "Input frequency is out of range",
    f"min({_if},{P})>0 and (min({_if},{P})>last({_ifn})*(100+{_df})/100 or max({_if},{P})<last({_ifn})*(100-{_df})/100)",
    "AVERAGE",
    "The input frequency deviates from input.frequency.nominal by more than "
    "{$NUT.INPUT.FREQUENCY.DEVIATION.MAX.WARN}% for {$NUT.TIME.PERIOD} (generator, unstable grid).",
    "availability", [T_OB, T_PSU] + COMM,
    event_name=f"{D_PREFIX}Input frequency is out of range (more than {_df}% from nominal for {{$NUT.TIME.PERIOD}})",
    opdata="Current: {ITEM.LASTVALUE1}, nominal: {ITEM.LASTVALUE2}")
_fmin, _fmax = ctx("{$NUT.INPUT.FREQUENCY.MIN.WARN}"), ctx("{$NUT.INPUT.FREQUENCY.MAX.WARN}")
T_IF_ABS = trigger(
    "input.frequency.absolute", "Input frequency is out of the acceptable range",
    f"min({_if},{P})>0 and (min({_if},{P})>{_fmax} or max({_if},{P})<{_fmin})", "AVERAGE",
    "The input frequency is outside {$NUT.INPUT.FREQUENCY.MIN.WARN}-{$NUT.INPUT.FREQUENCY.MAX.WARN} Hz for "
    "{$NUT.TIME.PERIOD}. Used only for devices that do not report input.frequency.nominal.",
    "availability", [T_OB, T_PSU] + COMM,
    event_name=f"{D_PREFIX}Input frequency is out of range ({_fmin}-{_fmax}Hz for {{$NUT.TIME.PERIOD}})",
    opdata="Current: {ITEM.LASTVALUE1}")
TRG_UNLESS_VAR[T_IF_ABS["name"]] = "input.frequency.nominal"

# Extended IPMI/PDU device triggers (created only when the variable exists)
_rpsu = ref(K(V["experimental.redundancy.psu"]))
T_RED_PSU = trigger(
    "redundancy.psu", "Power supply redundancy is degraded",
    f'length(last({_rpsu}))>0 and find({_rpsu},,"iregexp","Fully Redundant")=0', "HIGH",
    "The server/PDU PSU redundancy is no longer 'Fully Redundant' (a power supply failed, lost mains or was removed).",
    "availability", COMM, opdata="Redundancy: {ITEM.LASTVALUE1}")
_rfan = ref(K(V["experimental.redundancy.fan"]))
T_RED_FAN = trigger(
    "redundancy.fan", "Fan redundancy is degraded",
    f'length(last({_rfan}))>0 and find({_rfan},,"iregexp","Fully Redundant")=0', "WARNING",
    "The server/PDU fan redundancy is no longer 'Fully Redundant'. Check cooling fans.",
    "availability", COMM, opdata="Redundancy: {ITEM.LASTVALUE1}")
_rp, _pw, _pf = (ref(K(D_REALPOWER)), ref(K(V["experimental.dell.power.warning"])),
                 ref(K(V["experimental.dell.power.failure"])))
T_PWR_BMC_CRIT = trigger(
    "dell.power.failure", "Real power exceeds BMC failure threshold",
    f"last({_pf})>0 and min({_rp},{P})>=last({_pf})", "HIGH",
    "Active power exceeds the failure threshold configured on the server BMC.",
    "capacity", [T_OVER] + COMM, opdata="Power: {ITEM.LASTVALUE1}, threshold: {ITEM.LASTVALUE2}")
T_PWR_BMC_WARN = trigger(
    "dell.power.warning", "Real power exceeds BMC warning threshold",
    f"last({_pw})>0 and min({_rp},{P})>=last({_pw})", "WARNING",
    "Active power exceeds the warning threshold configured on the server BMC.",
    "capacity", [T_PWR_BMC_CRIT, T_OVER] + COMM, opdata="Power: {ITEM.LASTVALUE1}, threshold: {ITEM.LASTVALUE2}")
for _seed, _var, _title, _sev, _pat in (
    ("chassis.power_overload", "experimental.chassis.power_overload", "Chassis power overload", "HIGH", "^true$"),
    ("chassis.main_power_fault", "experimental.chassis.main_power_fault", "Chassis main power fault", "HIGH", "^true$"),
    ("chassis.drive_fault", "experimental.chassis.drive_fault", "Chassis drive fault", "AVERAGE", "^true$"),
    ("chassis.cooling_fan_fault", "experimental.chassis.cooling_fan_fault", "Chassis cooling/fan fault", "AVERAGE", "^true$"),
    ("chassis.intrusion", "experimental.chassis.chassis_intrusion", "Chassis intrusion detected", "WARNING", "^active$"),
    ("sel.overflow", "experimental.sel.overflow", "IPMI SEL overflow", "AVERAGE", "^true$"),
):
    _k = ref(K(V[_var]))
    trigger(_seed, _title, f'find({_k},,"iregexp","{_pat}")=1', _sev,
            f"IPMI flag {_var} is active on this device. Inspect the BMC and SEL.",
            "availability", COMM, opdata="State: {ITEM.LASTVALUE1}")
_selp = ref(K(V["experimental.sel.percent_used"]))
T_SEL_USE = trigger(
    "sel.usage", "IPMI SEL usage is high",
    f"last({_selp})>{ctx('{$NUT.SEL.USAGE.MAX.WARN}')}", "WARNING",
    "The IPMI System Event Log (SEL) usage exceeds {$NUT.SEL.USAGE.MAX.WARN}%.",
    "capacity", COMM,
    event_name=f"{D_PREFIX}IPMI SEL usage is high (over {ctx('{$NUT.SEL.USAGE.MAX.WARN}')}%)",
    opdata="Usage: {ITEM.LASTVALUE1}")

# --------------------------------------------------------------------------
# Graph prototypes, overrides, discovery rule
# --------------------------------------------------------------------------
COLORS = ["1A7C11", "2774A4", "F63100", "A54F10", "FC6EA3", "6C59DC"]
GRAPH_DEFS = [
    ("Battery charge", "battery.charge"),
    ("Battery runtime", "battery.runtime"),
    ("Load", "ups.load"),
    ("Real power", "ups.realpower"),
    ("Input voltage", "input.voltage"),
    ("Output voltage", "output.voltage"),
    ("Input current", "input.current"),
]
GRAPHS = []
GRAPH_GATE: dict[str, str] = {}
for gname, var in GRAPH_DEFS:
    g = {"uuid": uid("graph/" + var), "name": D_PREFIX + gname,
         "graph_items": [{"color": COLORS[0], "item": {"host": T, "key": K(V[var])}}]}
    GRAPHS.append(g)
    GRAPH_GATE[g["name"]] = var


def pcre_escape(s: str) -> str:
    return re.sub(r"([.^$*+?{}\[\]\\|()])", r"\\\1", s)


def var_re(var: str) -> str:
    return r"\|" + pcre_escape(var) + r"\|"


def _override_op(obj: str, name: str, prefix: str, prefix_re: str) -> dict:
    """Match a resolved prototype name by REGEXP (Zabbix does not expand LLD macros in override operation values)."""
    assert name.startswith(prefix), name
    return {
        "operationobject": obj,
        "operator": "REGEXP",
        "value": prefix_re + pcre_escape(name[len(prefix):]) + "$",
        "discover": "NO_DISCOVER",
    }


D_PREFIX_RE = r"^NUT \[.+\]: "


def build_overrides() -> list[dict]:
    ovs = []
    step = 0
    by_var: dict[str, list[tuple[str, str]]] = {}
    for name, var in GATED.items():
        by_var.setdefault(var, []).append(("ITEM_PROTOTYPE", name))
    for name, var in GRAPH_GATE.items():
        by_var.setdefault(var, []).append(("GRAPH_PROTOTYPE", name))
    for var in sorted(by_var):
        step += 1
        ovs.append({
            "name": f"Without {var}",
            "step": str(step),
            "filter": {"conditions": [{"macro": "{#NUT.VARS}", "value": var_re(var),
                                       "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]},
            "operations": [_override_op(obj, nm, D_PREFIX, D_PREFIX_RE)
                           for obj, nm in sorted(by_var[var])],
        })
    for name, var in sorted(TRG_UNLESS_VAR.items()):
        step += 1
        ovs.append({
            "name": f"With {var}: skip the absolute-range trigger",
            "step": str(step),
            "filter": {"conditions": [{"macro": "{#NUT.VARS}", "value": var_re(var), "formulaid": "A"}]},
            "operations": [_override_op("TRIGGER_PROTOTYPE", name, D_PREFIX, D_PREFIX_RE)],
        })
    for name, (op, rx) in sorted(TRG_TYPE_ONLY.items()):
        step += 1
        cond = {"macro": "{#NUT.TYPE}", "value": rx, "formulaid": "A"}
        if op != "MATCHES_REGEX":
            cond["operator"] = op
        ovs.append({
            "name": ("Not a power supply unit" if op == "NOT_MATCHES_REGEX" else "Power supply unit") + f": {name[len(D_PREFIX):]}",
            "step": str(step),
            "filter": {"conditions": [cond]},
            "operations": [_override_op("TRIGGER_PROTOTYPE", name, D_PREFIX, D_PREFIX_RE)],
        })
    return ovs


def build_device_rule() -> dict:
    items = []
    for it in DEV_ITEMS:
        it = dict(it)
        own = [t for t in TRIGGERS if _single_item(t) == it["key"]]
        if own:
            it["trigger_prototypes"] = own
        items.append(it)
    multi = [t for t in TRIGGERS if _single_item(t) is None]
    items.sort(key=lambda x: x["key"])
    return {
        "uuid": uid("discovery/device"),
        "name": "NUT device discovery",
        "type": "DEPENDENT",
        "key": "nut.device.discovery",
        "delay": "0",
        "filter": {"evaltype": "AND", "conditions": [
            {"macro": "{#NUT.NAME}", "value": M("{$NUT.LLD.FILTER.DEVICE.MATCHES}"), "formulaid": "A"},
            {"macro": "{#NUT.NAME}", "value": M("{$NUT.LLD.FILTER.DEVICE.NOT_MATCHES}"),
             "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
            {"macro": "{#NUT.SERVER}", "value": M("{$NUT.LLD.FILTER.SERVER.MATCHES}"), "formulaid": "C"},
            {"macro": "{#NUT.SERVER}", "value": M("{$NUT.LLD.FILTER.SERVER.NOT_MATCHES}"),
             "operator": "NOT_MATCHES_REGEX", "formulaid": "D"},
            {"macro": "{#NUT.TYPE}", "value": M("{$NUT.LLD.FILTER.TYPE.MATCHES}"), "formulaid": "E"},
        ]},
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers every device of every polled NUT server (LIST UPS): UPS, PDU, ATS and power supply "
                       "units (for example server PSUs read by nut-ipmipsu). Items are created only for the NUT "
                       "variables the device publishes (overrides on {#NUT.VARS}). Lost devices are kept enabled "
                       "for 7 days (a device whose driver is down must keep its 'communication lost' trigger).",
        "item_prototypes": items,
        "trigger_prototypes": multi,
        "graph_prototypes": GRAPHS,
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_DEVICE_DISCOVERY), heartbeat("{$NUT.LLD.HEARTBEAT}")],
        "overrides": build_overrides(),
    }


FUNC_KEY_RE = re.compile(r"\(/[^/]+/((?:[^,()\[\]]|\[[^\]]*\])+)")


def _single_item(t: dict) -> str | None:
    keys = set(FUNC_KEY_RE.findall(t["expression"]) + FUNC_KEY_RE.findall(t.get("recovery_expression", "")))
    return keys.pop() if len(keys) == 1 else None


def build_dashboard() -> dict:
    widgets = []
    names = ["Battery charge", "Load", "Real power", "Input voltage", "Battery runtime", "Input current"]
    for n_, gname in enumerate(names):
        w = {"type": "graphprototype"}
        if n_ % 2:
            w["x"] = "36"
        if n_ // 2:
            w["y"] = str(5 * (n_ // 2))
        w["width"] = "36"
        w["height"] = "5"
        w["fields"] = [
            {"type": "INTEGER", "name": "columns", "value": "1"},
            {"type": "GRAPH_PROTOTYPE", "name": "graphid.0", "value": {"host": T, "name": D_PREFIX + gname}},
            {"type": "STRING", "name": "reference", "value": "NUTA" + chr(ord("A") + n_)},
        ]
        widgets.append(w)
    return {"uuid": uid("dashboard/nut"), "name": "NUT devices", "pages": [{"name": "Overview", "widgets": widgets}]}


DESCRIPTION = f"""Monitors every device of one or more Network UPS Tools (NUT) servers: UPS, PDU, ATS and power supply units (for example redundant server PSUs read by nut-ipmipsu).
The companion service zabbix-nut-exporter (files/ in the template repository) keeps a persistent connection to each upsd, polls LIST UPS / LIST VAR every second and writes one JSON file read by the agent with vfs.file.contents: no process per poll. Works with Zabbix agent and Zabbix agent 2.
Setup: install the exporter on the host of the agent (files/install.sh), link the template, set {{$NUT.SERVERS}} (default 127.0.0.1). Credentials are optional ({{$NUT.USERNAME}}, {{$NUT.PASSWORD}}): NUT needs none for reading.

Author: {AUTHOR}
Source: {REPO_URL}
License: MIT
Template version: {TEMPLATE_VERSION}"""


def build_exp_psu_rule() -> dict:
    p_id = "{#NUT.PSU}"
    prefix = f"NUT [{D}] PSU {p_id}: "
    base_tags = lambda comp: tags(("component", comp), ("nut-device", D), ("nut-psu", p_id))  # noqa: E731

    def pitem(seed: str, metric: str, name: str, desc: str, comp: str, vt: str = "FLOAT", units: str = "") -> dict:
        it = {
            "uuid": uid(f"exp_psu/{seed}"),
            "name": prefix + name,
            "type": "DEPENDENT",
            "key": f'nut.exp.psu.{metric}["{D}","{p_id}"]',
            "delay": "0",
            "value_type": vt,
            "description": desc,
            "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.psu.{p_id}.{metric}']"),
                              heartbeat("{$NUT.HEARTBEAT}")],
            "master_item": {"key": MASTER_KEY},
            "tags": base_tags(comp),
        }
        if units:
            it["units"] = units
        if vt == "CHAR":
            it["trends"] = "0"
        return it

    i_v = pitem("voltage", "voltage", "Input voltage", "PSU input voltage from IPMI/NUT experimental.psu.n.voltage.", "power", "FLOAT", "V")
    i_a = pitem("current", "current", "Input current", "PSU input current from IPMI/NUT experimental.psu.n.current.", "power", "FLOAT", "A")
    i_p = pitem("power", "power", "Apparent power", "PSU apparent power from IPMI/NUT experimental.psu.n.power.", "power", "FLOAT", "VA")
    i_pres = pitem("present", "present", "Presence", "PSU presence state ('yes' or 'no').", "health", "CHAR")
    i_stat = pitem("status", "status", "Status", "PSU status text reported by IPMI.", "health", "CHAR")
    i_st = pitem("state", "state", "IPMI state", "PSU IPMI state ('ok', 'nc', 'cr', 'nr', 'ns').", "health", "CHAR")

    t_pres = {
        "uuid": uid("exp_psu_trigger/absent"),
        "expression": f'find({ref(i_pres["key"])},,"iregexp","^no$")=1',
        "name": prefix + "Power supply is absent",
        "opdata": "Presence: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The server/PDU reports this power supply unit as absent.",
        "dependencies": [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "availability")),
    }
    t_crit = {
        "uuid": uid("exp_psu_trigger/crit"),
        "expression": f'find({ref(i_st["key"])},,"iregexp","^(cr|nr)$")=1',
        "name": prefix + "Power supply is in critical state",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The IPMI state of this power supply is critical (cr) or non-recoverable (nr).",
        "dependencies": [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "availability")),
    }
    t_warn = {
        "uuid": uid("exp_psu_trigger/warn"),
        "expression": f'find({ref(i_st["key"])},,"iregexp","^nc$")=1',
        "name": prefix + "Power supply is in warning state",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "The IPMI state of this power supply is non-critical (nc).",
        "dependencies": [dep(t_crit)] + [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "availability")),
    }
    i_pres["trigger_prototypes"] = [t_pres]
    i_st["trigger_prototypes"] = [t_crit, t_warn]
    g_psu = {
        "uuid": uid("exp_psu_graph/power"),
        "name": prefix + "Power and current",
        "graph_items": [
            {"color": COLORS[0], "item": {"host": T, "key": i_p["key"]}},
            {"color": COLORS[1], "item": {"host": T, "key": i_a["key"]}},
        ],
    }
    return {
        "uuid": uid("discovery/exp_psu"),
        "name": "NUT device PSU discovery",
        "type": "DEPENDENT",
        "key": "nut.exp.psu.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers individual power supply units (experimental.psu.n.*) published by IPMI/PDU NUT drivers. "
                       "Produces nothing on standard UPS devices.",
        "item_prototypes": sorted([i_v, i_a, i_p, i_pres, i_stat, i_st], key=lambda x: x["key"]),
        "graph_prototypes": [g_psu],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_EXP_PSU_DISCOVERY), heartbeat("{$NUT.LLD.HEARTBEAT}")],
    }


def build_exp_fan_rule() -> dict:
    f_id = "{#NUT.FAN}"
    prefix = f"NUT [{D}] Fan {f_id}: "
    base_tags = lambda comp: tags(("component", comp), ("nut-device", D), ("nut-fan", f_id))  # noqa: E731

    i_spd = {
        "uuid": uid("exp_fan/speed"),
        "name": prefix + "Speed",
        "type": "DEPENDENT",
        "key": f'nut.exp.fan.speed["{D}","{f_id}"]',
        "delay": "0",
        "value_type": "FLOAT",
        "units": "RPM",
        "description": "Fan speed (RPM) from NUT variable experimental.fan.n.speed.",
        "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.fan.{f_id}.speed']"),
                          heartbeat("{$NUT.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": base_tags("sensor"),
    }
    i_lc = {
        "uuid": uid("exp_fan/lc"),
        "name": prefix + "Low critical threshold",
        "type": "DEPENDENT",
        "key": f'nut.exp.fan.low_critical["{D}","{f_id}"]',
        "delay": "0",
        "value_type": "FLOAT",
        "units": "RPM",
        "description": "Low critical speed threshold (RPM) published by the BMC (experimental.fan.n.speed.low.critical).",
        "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.fan.{f_id}.speed.low.critical']"),
                          heartbeat("{$NUT.HEARTBEAT.INVENTORY}")],
        "master_item": {"key": MASTER_KEY},
        "tags": base_tags("sensor"),
    }
    i_st = {
        "uuid": uid("exp_fan/state"),
        "name": prefix + "IPMI state",
        "type": "DEPENDENT",
        "key": f'nut.exp.fan.state["{D}","{f_id}"]',
        "delay": "0",
        "value_type": "CHAR",
        "trends": "0",
        "description": "Fan IPMI state ('ok', 'nc', 'cr', 'nr', 'ns').",
        "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.fan.{f_id}.state']"),
                          heartbeat("{$NUT.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": base_tags("health"),
    }
    t_crit = {
        "uuid": uid("exp_fan_trigger/crit"),
        "expression": f'find({ref(i_st["key"])},,"iregexp","^(cr|nr)$")=1',
        "name": prefix + "Fan is in critical state",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The IPMI state of this fan is critical (cr) or non-recoverable (nr).",
        "dependencies": [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "availability")),
    }
    t_low = {
        "uuid": uid("exp_fan_trigger/low_speed"),
        "expression": f"max({ref(i_spd['key'])},{P})<last({ref(i_lc['key'])})",
        "name": prefix + "Fan speed below BMC critical threshold",
        "opdata": "Speed: {ITEM.LASTVALUE1}, threshold: {ITEM.LASTVALUE2}",
        "priority": "HIGH",
        "description": "Fan speed fell below the low critical RPM threshold published by the BMC.",
        "dependencies": [dep(t_crit)] + [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "performance")),
    }
    i_st["trigger_prototypes"] = [t_crit]
    g_fan = {
        "uuid": uid("exp_fan_graph/speed"),
        "name": prefix + "Speed",
        "graph_items": [{"color": COLORS[1], "item": {"host": T, "key": i_spd["key"]}}],
    }
    return {
        "uuid": uid("discovery/exp_fan"),
        "name": "NUT device fan discovery",
        "type": "DEPENDENT",
        "key": "nut.exp.fan.discovery",
        "delay": "0",
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers chassis fans (experimental.fan.n.*) published by IPMI/PDU NUT drivers. "
                       "Produces nothing on standard UPS devices.",
        "item_prototypes": sorted([i_spd, i_lc, i_st], key=lambda x: x["key"]),
        "trigger_prototypes": [t_low],
        "graph_prototypes": [g_fan],
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_EXP_FAN_DISCOVERY), heartbeat("{$NUT.LLD.HEARTBEAT}")],
        "overrides": [{
            "name": "Without BMC low critical threshold",
            "step": "1",
            "filter": {"conditions": [{"macro": "{#NUT.FAN.HAS_LC}", "value": "^0$", "formulaid": "A"}]},
            "operations": [_override_op("ITEM_PROTOTYPE", i_lc["name"], prefix, r"^NUT \[.+\] Fan .+: ")],
        }],
    }


def build_ipmi_sensor_rule() -> dict:
    sn = "{#NUT.SENSOR}"
    prefix = f"NUT [{D}] Sensor {sn}: "
    base_tags = lambda comp: tags(("component", comp), ("nut-device", D), ("nut-sensor", sn))  # noqa: E731

    i_val = {
        "uuid": uid("ipmi_sensor/value"),
        "name": prefix + "Value",
        "type": "DEPENDENT",
        "key": f'nut.ipmi.sensor.value["{D}","{sn}"]',
        "delay": "0",
        "value_type": "FLOAT",
        "units": "{#NUT.SENSOR.UNIT}",
        "description": "Analog IPMI SDR sensor value (entity {#NUT.SENSOR.ENTITY}) published by an IPMI NUT driver.",
        "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.ipmi.sensor.{sn}.value']"),
                          heartbeat("{$NUT.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": base_tags("sensor"),
    }
    i_st = {
        "uuid": uid("ipmi_sensor/state"),
        "name": prefix + "IPMI state",
        "type": "DEPENDENT",
        "key": f'nut.ipmi.sensor.state["{D}","{sn}"]',
        "delay": "0",
        "value_type": "CHAR",
        "trends": "0",
        "description": "IPMI SDR sensor state ('ok', 'nc', 'cr', 'nr', 'ns') evaluated against BMC thresholds.",
        "preprocessing": [jsonpath(f"$.devices['{D}'].vars['experimental.ipmi.sensor.{sn}.state']"),
                          heartbeat("{$NUT.HEARTBEAT}")],
        "master_item": {"key": MASTER_KEY},
        "tags": base_tags("health"),
    }
    t_crit = {
        "uuid": uid("ipmi_sensor_trigger/crit"),
        "expression": f'find({ref(i_st["key"])},,"iregexp","^(cr|nr)$")=1',
        "name": prefix + "Sensor is in critical state",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "HIGH",
        "description": "The BMC reports a critical (cr) or non-recoverable (nr) state for this IPMI sensor.",
        "dependencies": [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "availability")),
    }
    t_warn = {
        "uuid": uid("ipmi_sensor_trigger/warn"),
        "expression": f'find({ref(i_st["key"])},,"iregexp","^nc$")=1',
        "name": prefix + "Sensor is in warning state",
        "opdata": "State: {ITEM.LASTVALUE1}",
        "priority": "WARNING",
        "description": "The BMC reports a non-critical (nc) state for this IPMI sensor.",
        "dependencies": [dep(t_crit)] + [dep(x) for x in BASE_DEPS],
        "tags": tags(("scope", "performance")),
    }
    i_st["trigger_prototypes"] = [t_crit, t_warn]
    return {
        "uuid": uid("discovery/ipmi_sensor"),
        "name": "NUT device IPMI sensor discovery",
        "type": "DEPENDENT",
        "key": "nut.ipmi.sensor.discovery",
        "delay": "0",
        "filter": {"evaltype": "AND", "conditions": [
            {"macro": "{#NUT.SENSOR}", "value": M("{$NUT.LLD.FILTER.SENSOR.MATCHES}"), "formulaid": "A"},
            {"macro": "{#NUT.SENSOR}", "value": M("{$NUT.LLD.FILTER.SENSOR.NOT_MATCHES}"),
             "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
        ]},
        "lifetime": "7d",
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers analog IPMI SDR sensors (experimental.ipmi.sensor.*.value) published by extended "
                       "IPMI/PDU NUT drivers. Produces nothing on standard UPS devices.",
        "item_prototypes": sorted([i_val, i_st], key=lambda x: x["key"]),
        "master_item": {"key": MASTER_KEY},
        "preprocessing": [js(JS_IPMI_SENSOR_DISCOVERY), heartbeat("{$NUT.LLD.HEARTBEAT}")],
    }


def build_template() -> dict:
    tpl = {
        "uuid": uid("template"),
        "template": T,
        "name": T,
        "description": DESCRIPTION,
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": sorted([I_MASTER, I_SEQ, I_VERSION, I_SERVERS, I_DEVICES, I_CONFIG], key=lambda x: x["key"]),
        "discovery_rules": [
            build_device_rule(),
            SERVER_RULE,
            build_exp_psu_rule(),
            build_exp_fan_rule(),
            build_ipmi_sensor_rule(),
        ],
        "tags": tags(("class", "power"), ("target", "nut"), ("target", "ups")),
        "macros": [],
        "dashboards": [build_dashboard()],
        "valuemaps": [
            {"uuid": uid("valuemap/availability"), "name": "NUT device availability", "mappings": [
                {"value": "0", "newvalue": "Not available"}, {"value": "1", "newvalue": "Available"}]},
            {"uuid": uid("valuemap/power source"), "name": "NUT power source", "mappings": [
                {"value": "0", "newvalue": "Unknown"}, {"value": "1", "newvalue": "Utility (OL)"},
                {"value": "2", "newvalue": "Battery (OB)"}, {"value": "3", "newvalue": "Bypass"},
                {"value": "4", "newvalue": "Output off"}]},
            {"uuid": uid("valuemap/server connection"), "name": "NUT server connection", "mappings": [
                {"value": "0", "newvalue": "Disconnected"}, {"value": "1", "newvalue": "Connected"}]},
        ],
    }
    for m, v, d in MACROS:
        e = {"macro": m}
        if v:
            e["value"] = v
        if m in SECRET_MACROS:
            e["type"] = "SECRET_TEXT"
        e["description"] = d
        tpl["macros"].append(e)
    return {"zabbix_export": {"version": EXPORT_VERSION, "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
                              "templates": [tpl]}}


# --------------------------------------------------------------------------
# YAML output and Markdown tables
# --------------------------------------------------------------------------
class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str)
TEMPLATE_DATA = build_template()


def render() -> str:
    return yaml.dump(TEMPLATE_DATA, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096,
                     default_flow_style=False)


def macros_md() -> str:
    lines = ["| Macro | Default | Description |", "| --- | --- | --- |"]
    for m, v, d in MACROS:
        lines.append(f"| `{m}` | `{v}` | {d} |" if v else f"| `{m}` | *(empty)* | {d} |")
    return "\n".join(lines)


def items_md() -> str:
    lines = ["| NUT variable | Item | Key | Units |", "| --- | --- | --- | --- |"]
    for it in DEV_ITEMS:
        var = GATED.get(it["name"], "always")
        lines.append(f"| {var} | {it['name'][len(D_PREFIX):]} | `{it['key']}` | {it.get('units', '')} |")
    return "\n".join(lines)


def triggers_md() -> str:
    lines = ["| Trigger | Severity | Scope |", "| --- | --- | --- |"]
    for t in [TR_NODATA, TR_STALE, TR_CONFIG, TR_NODEV, TS_DOWN, TS_SLOW] + TRIGGERS:
        lines.append(f"| {t['name']} | {t['priority']} | {t['tags'][0]['value']} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the YAML file is not up to date")
    ap.add_argument("--macros-md", action="store_true")
    ap.add_argument("--items-md", action="store_true")
    ap.add_argument("--triggers-md", action="store_true")
    ap.add_argument("--output", type=Path, default=OUTPUT)
    a = ap.parse_args()
    if a.macros_md:
        print(macros_md())
        return 0
    if a.items_md:
        print(items_md())
        return 0
    if a.triggers_md:
        print(triggers_md())
        return 0
    text = render()
    if a.check:
        current = a.output.read_text(encoding="utf-8") if a.output.exists() else ""
        if current != text:
            print(f"{a.output} is stale: run tools/generate_template.py", file=sys.stderr)
            return 1
        print(f"{a.output} is up to date")
        return 0
    a.output.write_text(text, encoding="utf-8")
    print(f"written {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
