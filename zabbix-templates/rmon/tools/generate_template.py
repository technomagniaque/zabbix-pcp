#!/usr/bin/env python3
"""Generate the "RMON by SNMP" Zabbix template (export format 7.0).

The YAML export is generated, never edited by hand: every UUID is derived
deterministically from the object it identifies (UUIDv4 layout, stable across
runs), so re-running the generator produces a byte-identical file unless the
definition below changes.

Usage:
    python3 tools/generate_template.py                 # writes template_rmon_snmp.yaml
    python3 tools/generate_template.py --check         # exit 1 if the file is stale
    python3 tools/generate_template.py --macros-md     # print the macro table (README)

References:
    RFC 2819  RMON-MIB      statistics group, etherStatsTable   1.3.6.1.2.1.16.1.1
    RFC 3273  HC-RMON-MIB   etherStatsHighCapacityTable         1.3.6.1.2.1.16.1.7
    RFC 2863  IF-MIB        ifDescr/ifSpeed/ifName/ifAlias/ifHighSpeed (names only)
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

import yaml

TEMPLATE_VERSION = "7.0-4"          # <zabbix export version>-<template revision>
EXPORT_VERSION = "7.0"
TEMPLATE = "RMON by SNMP"
T = TEMPLATE                         # short alias used in expressions
GROUP = "Templates/Network devices"
GROUP_UUID = "36bff6c29af64692839d077febfc7079"   # same UUID as the official Zabbix group
AUTHOR = "technomagniaque"
REPO_URL = "https://github.com/technomagniaque/zabbix-template-rmon"
UUID_NAMESPACE = uuid.UUID("6f1c3c3e-5b8e-4f1e-9a43-52c8d1e0a2b7")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "template_rmon_snmp.yaml"

# --------------------------------------------------------------------------
# OIDs (checked against RMON-MIB / HC-RMON-MIB / IF-MIB, see tools/check_oids.py)
# --------------------------------------------------------------------------
ETHER_STATS_ENTRY = "1.3.6.1.2.1.16.1.1.1"      # RFC 2819 etherStatsEntry
ETHER_STATS_HC_ENTRY = "1.3.6.1.2.1.16.1.7.1"   # RFC 3273 etherStatsHighCapacityEntry

OIDS = {
    # name: (oid, mib, syntax)
    "etherStatsDataSource": (ETHER_STATS_ENTRY + ".2", "RMON-MIB", "OBJECT IDENTIFIER"),
    "etherStatsDropEvents": (ETHER_STATS_ENTRY + ".3", "RMON-MIB", "Counter32"),
    "etherStatsOctets": (ETHER_STATS_ENTRY + ".4", "RMON-MIB", "Counter32"),
    "etherStatsPkts": (ETHER_STATS_ENTRY + ".5", "RMON-MIB", "Counter32"),
    "etherStatsBroadcastPkts": (ETHER_STATS_ENTRY + ".6", "RMON-MIB", "Counter32"),
    "etherStatsMulticastPkts": (ETHER_STATS_ENTRY + ".7", "RMON-MIB", "Counter32"),
    "etherStatsCRCAlignErrors": (ETHER_STATS_ENTRY + ".8", "RMON-MIB", "Counter32"),
    "etherStatsUndersizePkts": (ETHER_STATS_ENTRY + ".9", "RMON-MIB", "Counter32"),
    "etherStatsOversizePkts": (ETHER_STATS_ENTRY + ".10", "RMON-MIB", "Counter32"),
    "etherStatsFragments": (ETHER_STATS_ENTRY + ".11", "RMON-MIB", "Counter32"),
    "etherStatsJabbers": (ETHER_STATS_ENTRY + ".12", "RMON-MIB", "Counter32"),
    "etherStatsCollisions": (ETHER_STATS_ENTRY + ".13", "RMON-MIB", "Counter32"),
    "etherStatsPkts64Octets": (ETHER_STATS_ENTRY + ".14", "RMON-MIB", "Counter32"),
    "etherStatsPkts65to127Octets": (ETHER_STATS_ENTRY + ".15", "RMON-MIB", "Counter32"),
    "etherStatsPkts128to255Octets": (ETHER_STATS_ENTRY + ".16", "RMON-MIB", "Counter32"),
    "etherStatsPkts256to511Octets": (ETHER_STATS_ENTRY + ".17", "RMON-MIB", "Counter32"),
    "etherStatsPkts512to1023Octets": (ETHER_STATS_ENTRY + ".18", "RMON-MIB", "Counter32"),
    "etherStatsPkts1024to1518Octets": (ETHER_STATS_ENTRY + ".19", "RMON-MIB", "Counter32"),
    "etherStatsOwner": (ETHER_STATS_ENTRY + ".20", "RMON-MIB", "OwnerString"),
    "etherStatsStatus": (ETHER_STATS_ENTRY + ".21", "RMON-MIB", "EntryStatus"),
    "etherStatsHighCapacityPkts": (ETHER_STATS_HC_ENTRY + ".2", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityOctets": (ETHER_STATS_HC_ENTRY + ".4", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts64Octets": (ETHER_STATS_HC_ENTRY + ".6", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts65to127Octets": (ETHER_STATS_HC_ENTRY + ".8", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts128to255Octets": (ETHER_STATS_HC_ENTRY + ".10", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts256to511Octets": (ETHER_STATS_HC_ENTRY + ".12", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts512to1023Octets": (ETHER_STATS_HC_ENTRY + ".14", "HC-RMON-MIB", "Counter64"),
    "etherStatsHighCapacityPkts1024to1518Octets": (ETHER_STATS_HC_ENTRY + ".16", "HC-RMON-MIB", "Counter64"),
    "ifIndex": ("1.3.6.1.2.1.2.2.1.1", "IF-MIB", "InterfaceIndex"),
    "ifDescr": ("1.3.6.1.2.1.2.2.1.2", "IF-MIB", "DisplayString"),
    "ifSpeed": ("1.3.6.1.2.1.2.2.1.5", "IF-MIB", "Gauge32"),
    "ifName": ("1.3.6.1.2.1.31.1.1.1.1", "IF-MIB", "DisplayString"),
    "ifHighSpeed": ("1.3.6.1.2.1.31.1.1.1.15", "IF-MIB", "Gauge32"),
    "ifAlias": ("1.3.6.1.2.1.31.1.1.1.18", "IF-MIB", "DisplayString"),
}


def oid(name: str) -> str:
    return OIDS[name][0]


def col(name: str) -> str:
    """Column number of an etherStats / HC column (last arc of the column OID)."""
    return oid(name).rsplit(".", 1)[1]


# --------------------------------------------------------------------------
# Deterministic UUIDs
# --------------------------------------------------------------------------
_seen_uuid_names: set[str] = set()


def uid(name: str) -> str:
    if name in _seen_uuid_names:
        raise SystemExit(f"duplicate UUID seed: {name}")
    _seen_uuid_names.add(name)
    raw = bytearray(uuid.uuid5(UUID_NAMESPACE, "zabbix-template-rmon/" + name).bytes)
    raw[6] = (raw[6] & 0x0F) | 0x40   # version 4 layout, as required by the Zabbix API
    raw[8] = (raw[8] & 0x3F) | 0x80   # RFC 4122 variant
    return uuid.UUID(bytes=bytes(raw)).hex


# --------------------------------------------------------------------------
# User macros
# --------------------------------------------------------------------------
MACROS: list[tuple[str, str, str]] = [
    # (macro, default, description)
    ("{$RMON.INTERVAL.FAST}", "5s",
     "Polling interval of the etherStatsTable walk (all traffic, packet and error rates). "
     "5s keeps short storms visible and 32-bit counter wraps harmless up to ~6.8 Gbit/s, "
     "while leaving the management CPU of small switches usable (a 10-port Cisco SG300 needs ~2.4 s per walk). "
     "Use 1s only on devices that answer the walk in well under a second, 10s-60s on large or weak devices "
     "(see README, 'Load warning')."),
    ("{$RMON.INTERVAL.SLOW}", "30s",
     "Polling interval of the discovery walk (etherStats control columns + IF-MIB names and speeds)."),
    ("{$RMON.LLD.HEARTBEAT}", "1h",
     "The discovery data is processed only when it changes, or at least once per this period."),
    ("{$RMON.HISTORY}", "7d", "History storage period of the per-interface rate items."),
    ("{$RMON.TRENDS}", "365d",
     "Trend storage period of the per-interface rate items. Must cover at least "
     "4 weeks for the anomaly triggers."),
    ("{$RMON.NODATA.TIMEOUT}", "5m", "Raise 'no RMON data' when nothing was received for this period."),
    ("{$RMON.LLD.FILTER.IFNAME.MATCHES}", ".*", "Discover only etherStats entries whose interface name matches."),
    ("{$RMON.LLD.FILTER.IFNAME.NOT_MATCHES}", "CHANGE_IF_NEEDED",
     "Ignore etherStats entries whose interface name matches."),
    ("{$RMON.LLD.FILTER.STATUS.MATCHES}", "^1$",
     "Discover only etherStats entries with this EntryStatus (1 = valid)."),
    # error triggers
    ("{$RMON.ERRORS.WINDOW}", "5m", "Averaging window of the error-rate triggers."),
    ("{$RMON.CRC.WARN}", "0.01", "CRC/alignment errors per second (window average) for a WARNING."),
    ("{$RMON.CRC.HIGH}", "1", "CRC/alignment errors per second (window average) for a HIGH."),
    ("{$RMON.UNDERSIZE.WARN}", "0.01", "Undersize (runt) frames per second for a WARNING."),
    ("{$RMON.OVERSIZE.WARN}", "1",
     "Oversize frames per second for an INFO. Jumbo frames and some VLAN/MPLS tags are counted as "
     "oversize: raise it with a context macro on such interfaces."),
    ("{$RMON.FRAGMENTS.WARN}", "0.01", "Fragments per second for a WARNING."),
    ("{$RMON.JABBERS.WARN}", "0.01", "Jabbers per second for a WARNING."),
    ("{$RMON.COLLISIONS.WARN}", "0.1", "Collisions per second for a WARNING (duplex mismatch on full duplex links)."),
    ("{$RMON.DROPS.WARN}", "0.1", "Probe drop events per second (RMON agent out of resources) for a WARNING."),
    # storms
    ("{$RMON.STORM.WINDOW}", "1m", "Averaging window of the storm triggers."),
    ("{$RMON.STORM.RECOVERY.RATIO}", "0.8",
     "Hysteresis: a storm recovers only once the rate falls below threshold x ratio for a whole window."),
    ("{$RMON.STORM.PPS.MIN}", "100",
     "Percentage-based storm triggers are ignored below this total packet rate (avoids alerts on idle links)."),
    ("{$RMON.BCAST.PPS.WARN}", "1000", "Broadcast packets per second for a WARNING storm."),
    ("{$RMON.BCAST.PPS.HIGH}", "5000", "Broadcast packets per second for a HIGH storm."),
    ("{$RMON.BCAST.PCT.WARN}", "20", "Broadcast share of all packets (%) for a WARNING storm."),
    ("{$RMON.BCAST.PCT.HIGH}", "50", "Broadcast share of all packets (%) for a HIGH storm."),
    ("{$RMON.MCAST.PPS.WARN}", "5000", "Multicast packets per second for a WARNING storm."),
    ("{$RMON.MCAST.PPS.HIGH}", "20000", "Multicast packets per second for a HIGH storm."),
    ("{$RMON.MCAST.PCT.WARN}", "50",
     "Multicast share of all packets (%) for a WARNING storm. Raise it (context macro) on IPTV / "
     "audio-over-IP (AES67, Dante) / PTP segments where multicast is the normal traffic."),
    ("{$RMON.MCAST.PCT.HIGH}", "80", "Multicast share of all packets (%) for a HIGH storm."),
    ("{$RMON.STORM.SHARE.CRIT}", "50",
     "DISASTER storm: broadcast + multicast share of all packets (%) ..."),
    ("{$RMON.STORM.UTIL.CRIT}", "90",
     "... while the link carries at least this % of its speed (preamble and inter-frame gap included). "
     "If the device counts both directions in etherStats (common on full duplex switch ports), "
     "up to 200% is possible: adapt it."),
    # anomalies
    ("{$RMON.ANOMALY.CONTROL}", "1",
     "Set to 0, with the interface name as context, to switch off the comparisons with the previous weeks for a port."),
    ("{$RMON.ANOMALY.RATIO}", "3",
     "A rate is abnormal when it is above this number of times the highest of the same hours of the last 4 weeks."),
    ("{$RMON.ANOMALY.BITS.MIN}", "10000000",
     "Traffic anomalies are ignored below this hourly average (bits per second)."),
    ("{$RMON.ANOMALY.PKTS.MIN}", "1000", "Packet-rate anomalies are ignored below this hourly average (pps)."),
    ("{$RMON.ANOMALY.BCAST.MIN}", "50", "Broadcast anomalies are ignored below this hourly average (pps)."),
    ("{$RMON.ANOMALY.MCAST.MIN}", "100", "Multicast anomalies are ignored below this hourly average (pps)."),
    ("{$RMON.ANOMALY.ERRORS.MIN}", "0.01", "Error anomalies are ignored below this hourly average (errors/s)."),
]
MACRO_NAMES = {m[0] for m in MACROS}


def ctx(macro: str) -> str:
    """User macro with the interface name as context, e.g. {$RMON.CRC.WARN:"{#IFNAME}"}."""
    assert macro in MACRO_NAMES, macro
    return macro[:-1] + ':"{#IFNAME}"}'


# --------------------------------------------------------------------------
# JavaScript preprocessing (ES5: Zabbix runs Duktape)
# --------------------------------------------------------------------------
JS_DISCOVERY = r"""
// Input: output of "SNMP walk to JSON" over etherStats control columns, HC-RMON
// octets and IF-MIB names/speeds. Rows of different tables that share the same
// index were merged by that step, so they are separated again here.
var rows = JSON.parse(value), ifs = {}, out = [], i, r;
var IFINDEX_OID = /^\.?1\.3\.6\.1\.2\.1\.2\.2\.1\.1\.(\d+)$/;
var BASE = '1.3.6.1.2.1.16.1.1.1.', HC = '1.3.6.1.2.1.16.1.7.1.';
var COLS = { // macro suffix: [HC-RMON column, RMON column]
    'OCTETS': [4, 4], 'PKTS': [2, 5], 'P64': [6, 14], 'P65': [8, 15], 'P128': [10, 16],
    'P256': [12, 17], 'P512': [14, 18], 'P1024': [16, 19]
};
function s(v) { return (v === undefined || v === null) ? '' : String(v); }
function n(v) { var x = parseFloat(v); return isNaN(x) ? 0 : x; }
for (i = 0; i < rows.length; i++) {
    r = rows[i];
    if (r['{#IF.NAME}'] !== undefined || r['{#IF.DESCR}'] !== undefined) {
        ifs[s(r['{#SNMPINDEX}'])] = r;
    }
}
for (i = 0; i < rows.length; i++) {
    r = rows[i];
    if (r['{#RMON.DATASOURCE}'] === undefined) {
        continue;
    }
    var idx = s(r['{#SNMPINDEX}']), ds = s(r['{#RMON.DATASOURCE}']), m = IFINDEX_OID.exec(ds);
    var ifindex = m ? m[1] : '', it = (ifindex && ifs[ifindex]) ? ifs[ifindex] : {};
    var hc = r['{#RMON.HC.OCTETS}'] !== undefined;
    var name = s(it['{#IF.NAME}']) || s(it['{#IF.DESCR}']) || ('etherStats.' + idx);
    var bps = 0;
    if (n(it['{#IF.HIGHSPEED}']) > 0) {
        bps = n(it['{#IF.HIGHSPEED}']) * 1000000;
    }
    else if (n(it['{#IF.SPEED}']) > 0 && n(it['{#IF.SPEED}']) < 4294967295) {
        bps = n(it['{#IF.SPEED}']);
    }
    var row = {
        '{#SNMPINDEX}': idx,
        '{#RMON.DATASOURCE}': ds,
        '{#RMON.OWNER}': s(r['{#RMON.OWNER}']),
        '{#RMON.STATUS}': s(r['{#RMON.STATUS}']),
        '{#RMON.COUNTER.BITS}': hc ? '64' : '32',
        '{#IFINDEX}': ifindex,
        '{#IFNAME}': name,
        '{#IFDESCR}': s(it['{#IF.DESCR}']),
        '{#IFALIAS}': s(it['{#IF.ALIAS}']),
        '{#IFSPEED}': String(Math.round(bps)),
        // Saturation limit used by the DISASTER storm trigger: unknown speed => never saturated.
        '{#IFSPEED.LIMIT}': bps > 0 ? String(Math.round(bps)) : '999999999999999'
    };
    for (var k in COLS) {
        if (COLS.hasOwnProperty(k)) {
            row['{#RMON.OID.' + k + '}'] = hc ? HC + COLS[k][0] + '.' + idx : BASE + COLS[k][1] + '.' + idx;
        }
    }
    out.push(row);
}
out.sort(function (a, b) { return parseInt(a['{#SNMPINDEX}'], 10) - parseInt(b['{#SNMPINDEX}'], 10); });
return JSON.stringify(out);
""".strip()

JS_ENTRIES = r"""
// Number of etherStats entries in the walk (rows that expose etherStatsPkts).
var re = /^\.?1\.3\.6\.1\.2\.1\.16\.1\.1\.1\.5\.\d+\s*=/, lines = value.split('\n'), c = 0, i;
for (i = 0; i < lines.length; i++) {
    if (re.test(lines[i])) {
        c++;
    }
}
return c;
""".strip()

JS_ERRORS_SUM = r"""
// Sum of the frame-error counters of one etherStats entry:
// CRCAlignErrors (8) + UndersizePkts (9) + Fragments (11) + Jabbers (12).
// Oversize (10) is excluded: jumbo frames are counted there. Collisions (13) are separate.
var idx = '{#SNMPINDEX}', want = { '8': 1, '9': 1, '11': 1, '12': 1 }, sum = 0, found = 0, i, m;
var re = /^\.?1\.3\.6\.1\.2\.1\.16\.1\.1\.1\.(\d+)\.(\d+)\s*=\s*[A-Za-z0-9-]+:\s*(\d+)/, lines = value.split('\n');
for (i = 0; i < lines.length; i++) {
    m = re.exec(lines[i]);
    if (m && m[2] === idx && want[m[1]]) {
        sum += parseInt(m[3], 10);
        found++;
    }
}
if (found === 0) {
    throw 'etherStats entry ' + idx + ': no error counter in the walk';
}
return sum;
""".strip()

JS_COUNTER_BITS = "return '{#RMON.COUNTER.BITS}';"


# --------------------------------------------------------------------------
# Builders
# --------------------------------------------------------------------------
def walk_value(o: str) -> dict:
    return {"type": "SNMP_WALK_VALUE", "parameters": [o, "0"], "error_handler": "DISCARD_VALUE"}


def tags(*pairs: tuple[str, str]) -> list[dict]:
    return [{"tag": k, "value": v} for k, v in pairs]


def iface_tags(kind: str) -> list[dict]:
    """component=network (official list) + interface + rmon=<metric family>."""
    return tags(("component", "network"), ("interface", "{#IFNAME}"), ("rmon", kind))


# Keys follow the guidelines: namespace.component.metric, ".get" for master items, ".rate" for
# per-second values, MIB object name in the key parameter for SNMP items.
STATS_WALK_KEY = "rmon.ether.stats.get"
DISCO_WALK_KEY = "rmon.ether.control.get"
ENTRIES_KEY = "rmon.ether.entries"


def ref(key: str) -> str:
    return f"/{T}/{key}"


def k(metric: str, mib_object: str = "") -> str:
    """rmon.ether.<metric>[<MIB object>.{#SNMPINDEX}] (or [{#SNMPINDEX}] for computed values)."""
    param = f"{mib_object}.{{#SNMPINDEX}}" if mib_object else "{#SNMPINDEX}"
    return f"rmon.ether.{metric}[{param}]"


def js_or_discard(code: str) -> list[dict]:
    """JavaScript whose errors discard the value, as two steps.

    Zabbix has no "custom on fail" for a JavaScript step: it drops ``error_handler`` at import without a word, and a script
    that throws makes the item unsupported. The script therefore returns a marker, and the next step discards it.
    """
    body = "\n".join(f"    {line}" if line else line for line in code.strip().split("\n"))
    return [{"type": "JAVASCRIPT", "parameters": [f"try {{\n{body}\n}} catch (error) {{\n    return 'no value: ' + error;\n}}"]},
            {"type": "NOT_MATCHES_REGEX", "parameters": ["^no value: "], "error_handler": "DISCARD_VALUE"}]


# Per-interface rate items --------------------------------------------------
RATE_ITEMS: list[dict] = []


def rate_item(key: str, name: str, oid_param: str, units: str, component: str, desc: str,
              multiplier: str | None = None, js: str | None = None) -> dict:
    pre = []
    if js is not None:
        pre += js_or_discard(js)
    else:
        pre.append(walk_value(oid_param))
    pre.append({"type": "CHANGE_PER_SECOND"})
    if multiplier:
        pre.append({"type": "MULTIPLIER", "parameters": [multiplier]})
    item = {
        "uuid": uid("item_prototype/" + key),
        "name": name,
        "type": "DEPENDENT",
        "key": key,
        "delay": "0",
        "history": "{$RMON.HISTORY}",
        "trends": "{$RMON.TRENDS}",
        "value_type": "FLOAT",
        "units": units,
        "description": desc,
        "preprocessing": pre,
        "master_item": {"key": STATS_WALK_KEY},
        "tags": iface_tags(component),
    }
    RATE_ITEMS.append(item)
    return item


COUNTER_NOTE = ("Counter width for this entry: {#RMON.COUNTER.BITS}-bit "
                "(64 = HC-RMON-MIB etherStatsHighCapacityTable, 32 = RMON-MIB etherStatsTable).")
DS_NOTE = "etherStats entry {#SNMPINDEX}, data source {#RMON.DATASOURCE}, owner '{#RMON.OWNER}'."

ITEM_BITS = rate_item(
    k("bits.rate", "etherStatsOctets"), "RMON [{#IFNAME}]: Traffic", "{#RMON.OID.OCTETS}", "bps", "traffic",
    "MIB: RMON-MIB etherStatsOctets / HC-RMON-MIB etherStatsHighCapacityOctets\n"
    "Bits per second seen by the RMON probe on this segment (frame bits, FCS included, "
    "preamble excluded). Counter wraps are discarded by 'Change per second'.\n"
    + COUNTER_NOTE + "\n" + DS_NOTE, multiplier="8")
ITEM_PKTS = rate_item(
    k("pkts.rate", "etherStatsPkts"), "RMON [{#IFNAME}]: Packets", "{#RMON.OID.PKTS}", "pps", "traffic",
    "MIB: RMON-MIB etherStatsPkts / HC-RMON-MIB etherStatsHighCapacityPkts\n"
    "Packets per second, bad packets, broadcast and multicast included.\n" + COUNTER_NOTE)
ITEM_BCAST = rate_item(
    k("bcast.rate", "etherStatsBroadcastPkts"), "RMON [{#IFNAME}]: Broadcast packets", oid("etherStatsBroadcastPkts") + ".{#SNMPINDEX}",
    "pps", "storm", "MIB: RMON-MIB etherStatsBroadcastPkts (Counter32)\nGood packets per second directed "
    "to the broadcast address.")
ITEM_MCAST = rate_item(
    k("mcast.rate", "etherStatsMulticastPkts"), "RMON [{#IFNAME}]: Multicast packets", oid("etherStatsMulticastPkts") + ".{#SNMPINDEX}",
    "pps", "storm", "MIB: RMON-MIB etherStatsMulticastPkts (Counter32)\nGood packets per second directed "
    "to a multicast address (broadcast excluded).")
ITEM_CRC = rate_item(
    k("crc.rate", "etherStatsCRCAlignErrors"), "RMON [{#IFNAME}]: CRC/alignment errors", oid("etherStatsCRCAlignErrors") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsCRCAlignErrors (Counter32)\nFrames of legal length (64-1518 "
    "octets) with a bad FCS or an alignment error, per second. Usual causes: cabling, connector, "
    "transceiver, electrical noise, duplex mismatch.")
ITEM_UNDER = rate_item(
    k("undersize.rate", "etherStatsUndersizePkts"), "RMON [{#IFNAME}]: Undersize frames", oid("etherStatsUndersizePkts") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsUndersizePkts (Counter32)\nWell-formed frames shorter than "
    "64 octets (runts), per second: faulty NIC or driver.")
ITEM_OVER = rate_item(
    k("oversize.rate", "etherStatsOversizePkts"), "RMON [{#IFNAME}]: Oversize frames", oid("etherStatsOversizePkts") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsOversizePkts (Counter32)\nWell-formed frames longer than "
    "1518 octets, per second. Normal with jumbo frames (and on some devices with VLAN/MPLS tags).")
ITEM_FRAG = rate_item(
    k("fragments.rate", "etherStatsFragments"), "RMON [{#IFNAME}]: Fragments", oid("etherStatsFragments") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsFragments (Counter32)\nFrames shorter than 64 octets with a "
    "bad FCS, per second: usually the debris of collisions (half duplex or duplex mismatch).")
ITEM_JAB = rate_item(
    k("jabbers.rate", "etherStatsJabbers"), "RMON [{#IFNAME}]: Jabbers", oid("etherStatsJabbers") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsJabbers (Counter32)\nFrames longer than 1518 octets with a "
    "bad FCS, per second: a transmitter that does not stop (faulty NIC or transceiver).")
ITEM_COLL = rate_item(
    k("collisions.rate", "etherStatsCollisions"), "RMON [{#IFNAME}]: Collisions", oid("etherStatsCollisions") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsCollisions (Counter32)\nBest estimate of collisions per "
    "second. Should be 0 on full duplex links: any value points to a duplex mismatch.")
ITEM_DROPS = rate_item(
    k("drops.rate", "etherStatsDropEvents"), "RMON [{#IFNAME}]: Probe drop events", oid("etherStatsDropEvents") + ".{#SNMPINDEX}",
    "pps", "errors", "MIB: RMON-MIB etherStatsDropEvents (Counter32)\nEvents per second in which the RMON "
    "probe itself dropped packets for lack of resources: the statistics are then underestimated.")
ITEM_ERRORS = rate_item(
    k("errors.rate"), "RMON [{#IFNAME}]: Frame errors (total)", "", "pps", "errors",
    "Sum of CRC/alignment errors, undersize frames, fragments and jabbers per second (oversize and "
    "collisions excluded). Used by the error anomaly trigger.", js=JS_ERRORS_SUM)

SIZE_BUCKETS = [("64", "P64", "64 octets"), ("65-127", "P65", "65-127 octets"),
                ("128-255", "P128", "128-255 octets"), ("256-511", "P256", "256-511 octets"),
                ("512-1023", "P512", "512-1023 octets"), ("1024-1518", "P1024", "1024-1518 octets")]
ITEM_SIZES = [
    rate_item(k("frames.rate", f"etherStatsPkts{b.replace('-', 'to')}Octets"), f"RMON [{{#IFNAME}}]: Frames {label}", "{#RMON.OID." + m + "}", "pps",
              "frame-size",
              f"MIB: RMON-MIB etherStatsPkts{b.replace('-', 'to')}Octets / HC-RMON-MIB "
              f"etherStatsHighCapacityPkts{b.replace('-', 'to')}Octets\nPackets per second of {label} "
              "(FCS included, framing bits excluded), bad packets included.\n" + COUNTER_NOTE)
    for b, m, label in SIZE_BUCKETS
]

ITEM_STATUS = {
    "uuid": uid("item_prototype/rmon.entry.status"),
    "name": "RMON [{#IFNAME}]: Entry status",
    "type": "DEPENDENT",
    "key": k("status", "etherStatsStatus"),
    "delay": "0",
    "history": "7d",
    "trends": "0",
    "description": "MIB: RMON-MIB etherStatsStatus\nStatus of the etherStats control entry.\n" + DS_NOTE,
    "valuemap": {"name": "RMON-MIB::EntryStatus"},
    "preprocessing": [walk_value(oid("etherStatsStatus") + ".{#SNMPINDEX}"),
                      {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$RMON.LLD.HEARTBEAT}"]}],
    "master_item": {"key": DISCO_WALK_KEY},
    "tags": iface_tags("status"),
}
ITEM_COUNTER = {
    "uuid": uid("item_prototype/rmon.counter.bits"),
    "name": "RMON [{#IFNAME}]: Counter width",
    "type": "DEPENDENT",
    "key": k("counter.bits"),
    "delay": "0",
    "history": "7d",
    "trends": "0",
    "units": "bit",
    "description": "64 when the device implements HC-RMON-MIB (RFC 3273) for this entry, 32 otherwise. "
                   "With 32-bit octet counters the polling interval must stay below the wrap time: "
                   "2^32 x 8 / link speed (34 s at 1 Gbit/s, 3.4 s at 10 Gbit/s).",
    "valuemap": {"name": "RMON counter width"},
    "preprocessing": [{"type": "JAVASCRIPT", "parameters": [JS_COUNTER_BITS]},
                      {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$RMON.LLD.HEARTBEAT}"]}],
    "master_item": {"key": DISCO_WALK_KEY},
    "tags": iface_tags("status"),
}

# Template triggers ---------------------------------------------------------
TRG_NODATA = {
    "uuid": uid("trigger/nodata"),
    "expression": f"nodata({ref(ENTRIES_KEY)},{{$RMON.NODATA.TIMEOUT}})=1",
    "name": "RMON: No statistics data",
    "event_name": "RMON: No statistics data for {$RMON.NODATA.TIMEOUT}",
    "priority": "WARNING",
    "description": "The etherStatsTable walk returned nothing for {$RMON.NODATA.TIMEOUT}: SNMP unreachable, "
                   "wrong community/credentials, ACL, or RMON disabled. All per-interface RMON triggers "
                   "depend on this one.",
    "tags": tags(("scope", "availability")),
}
TRG_EMPTY = {
    "uuid": uid("trigger/empty"),
    "expression": f"last({ref(ENTRIES_KEY)})=0",
    "name": "RMON: etherStatsTable is empty",
    "opdata": "Entries: {ITEM.LASTVALUE1}",
    "priority": "INFO",
    "description": "The device answers SNMP but has no etherStats entry. Many switches need RMON statistics "
                   "to be enabled per port (e.g. 'rmon collection stats <n>').",
    "dependencies": [{"name": TRG_NODATA["name"], "expression": TRG_NODATA["expression"]}],
    "tags": tags(("scope", "notice")),
}
NODATA_DEP = {"name": TRG_NODATA["name"], "expression": TRG_NODATA["expression"]}


def dep(trg: dict) -> dict:
    d = {"name": trg["name"], "expression": trg["expression"]}
    if "recovery_expression" in trg:
        d["recovery_expression"] = trg["recovery_expression"]
    return d


# Trigger prototypes --------------------------------------------------------
ITEM_TRIGGERS: dict[str, list[dict]] = {}   # single-item trigger prototypes, keyed by item key
RULE_TRIGGERS: list[dict] = []              # multi-item trigger prototypes


def trigger(seed: str, items: list[dict], **fields) -> dict:
    t = {"uuid": uid("trigger_prototype/" + seed)}
    t.update(fields)
    deps = t.pop("deps", [])
    t["dependencies"] = [dep(d) for d in deps] + [NODATA_DEP]
    if len({i["key"] for i in items}) == 1:
        ITEM_TRIGGERS.setdefault(items[0]["key"], []).append(t)
    else:
        RULE_TRIGGERS.append(t)
    return t


def avg(item: dict, window: str) -> str:
    return f"avg({ref(item['key'])},{window})"


def mx(item: dict, window: str) -> str:
    return f"max({ref(item['key'])},{window})"


EW = "{$RMON.ERRORS.WINDOW}"
SW = "{$RMON.STORM.WINDOW}"
RR = "{$RMON.STORM.RECOVERY.RATIO}"


def error_trigger(seed: str, item: dict, macro: str, priority: str, title: str, desc: str,
                  deps: list[dict] | None = None) -> dict:
    th = ctx(macro)
    return trigger(
        seed, [item],
        expression=f"{avg(item, EW)}>{th}",
        recovery_mode="RECOVERY_EXPRESSION",
        recovery_expression=f"{mx(item, EW)}<={th}",
        name=f"RMON [{{#IFNAME}}]: {title}",
        event_name=f"RMON [{{#IFNAME}}]: {title} (>{th}/s over {EW})",
        opdata="Current: {ITEM.LASTVALUE1}",
        priority=priority,
        description=desc + " Recovers when no second of the window exceeds the threshold (hysteresis).",
        deps=deps or [],
        tags=tags(("scope", "performance")),
    )


T_CRC_HIGH = error_trigger("crc.high", ITEM_CRC, "{$RMON.CRC.HIGH}", "HIGH", "High CRC/alignment error rate",
                           "Sustained CRC/alignment errors: replace or reseat cable, connector or transceiver; "
                           "check duplex.")
T_CRC_WARN = error_trigger("crc.warn", ITEM_CRC, "{$RMON.CRC.WARN}", "WARNING", "CRC/alignment errors",
                           "CRC/alignment errors on the segment.", deps=[T_CRC_HIGH])
T_COLL = error_trigger("collisions", ITEM_COLL, "{$RMON.COLLISIONS.WARN}", "WARNING", "Collisions",
                       "Collisions on the segment: on a full duplex link this is a duplex mismatch "
                       "(one side auto-negotiates, the other is forced).")
T_FRAG = error_trigger("fragments", ITEM_FRAG, "{$RMON.FRAGMENTS.WARN}", "WARNING", "Fragments",
                       "Short frames with a bad FCS, usually caused by collisions.", deps=[T_COLL])
T_UNDER = error_trigger("undersize", ITEM_UNDER, "{$RMON.UNDERSIZE.WARN}", "WARNING", "Undersize frames (runts)",
                        "Well-formed frames below 64 octets: faulty NIC or driver on the segment.")
T_JAB = error_trigger("jabbers", ITEM_JAB, "{$RMON.JABBERS.WARN}", "WARNING", "Jabbers",
                      "Over-long frames with a bad FCS: a transmitter on the segment is faulty.")
T_OVER = error_trigger("oversize", ITEM_OVER, "{$RMON.OVERSIZE.WARN}", "INFO", "Oversize frames",
                       "Frames above 1518 octets. Expected with jumbo frames: raise the threshold with a "
                       "context macro on such interfaces.")
T_DROPS = error_trigger("drops", ITEM_DROPS, "{$RMON.DROPS.WARN}", "WARNING", "RMON probe is dropping packets",
                        "The RMON agent lacks resources: its statistics are underestimated.")


def storm_expr(cast: dict, pps_macro: str, pct_macro: str) -> tuple[str, str]:
    b, p = avg(cast, SW), avg(ITEM_PKTS, SW)
    pps, pct, pmin = ctx(pps_macro), ctx(pct_macro), ctx("{$RMON.STORM.PPS.MIN}")
    problem = f"{b}>{pps} or (100*{b}>{pct}*{p} and {p}>{pmin})"
    recovery = (f"{mx(cast, SW)}<={pps}*{RR} and "
                f"(100*{b}<={pct}*{RR}*{p} or {p}<={pmin})")
    return problem, recovery


# DISASTER: broadcast+multicast storm that saturates the link.
_b, _m, _p, _bits = avg(ITEM_BCAST, SW), avg(ITEM_MCAST, SW), avg(ITEM_PKTS, SW), avg(ITEM_BITS, SW)
_util = f"({_bits}+160*{_p})"   # wire bits: + preamble/SFD (8 B) + inter-frame gap (12 B) per frame
_share, _usat = ctx("{$RMON.STORM.SHARE.CRIT}"), ctx("{$RMON.STORM.UTIL.CRIT}")
T_SAT = trigger(
    "storm.saturation", [ITEM_BCAST, ITEM_MCAST, ITEM_PKTS, ITEM_BITS],
    expression=(f"100*({_b}+{_m})>{_share}*{_p} and {_p}>{ctx('{$RMON.STORM.PPS.MIN}')} and "
                f"100*{_util}>={_usat}*{{#IFSPEED.LIMIT}}"),
    recovery_mode="RECOVERY_EXPRESSION",
    recovery_expression=(f"100*({_b}+{_m})<={_share}*{RR}*{_p} or "
                         f"100*{_util}<{_usat}*{RR}*{{#IFSPEED.LIMIT}}"),
    name="RMON [{#IFNAME}]: Broadcast/multicast storm is saturating the link",
    event_name="RMON [{#IFNAME}]: Storm saturating the link (>" + _share + "% bcast+mcast, >" + _usat + "% of speed)",
    opdata="Traffic: {ITEM.LASTVALUE4}, packets: {ITEM.LASTVALUE3}",
    priority="DISASTER",
    description="Broadcast + multicast make up more than {$RMON.STORM.SHARE.CRIT}% of the packets while the "
                "link runs above {$RMON.STORM.UTIL.CRIT}% of its speed ({#IFSPEED} bit/s, preamble and gap "
                "included): typical of a switching loop. Never fires when the interface speed is unknown. "
                "The broadcast and multicast storm triggers depend on this one.",
    tags=tags(("scope", "availability"), ("scope", "performance")),
)

_bw = storm_expr(ITEM_BCAST, "{$RMON.BCAST.PPS.HIGH}", "{$RMON.BCAST.PCT.HIGH}")
T_BCAST_HIGH = trigger(
    "storm.bcast.high", [ITEM_BCAST, ITEM_PKTS],
    expression=_bw[0], recovery_mode="RECOVERY_EXPRESSION", recovery_expression=_bw[1],
    name="RMON [{#IFNAME}]: Broadcast storm",
    event_name="RMON [{#IFNAME}]: Broadcast storm (>" + ctx("{$RMON.BCAST.PPS.HIGH}") + " pps or >"
               + ctx("{$RMON.BCAST.PCT.HIGH}") + "% of packets)",
    opdata="Broadcast: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE2}",
    priority="HIGH",
    description="Broadcast rate or share of packets above the HIGH thresholds over {$RMON.STORM.WINDOW}. "
                "Usual causes: switching loop, ARP flood, misbehaving host.",
    deps=[T_SAT], tags=tags(("scope", "performance")),
)
_bw = storm_expr(ITEM_BCAST, "{$RMON.BCAST.PPS.WARN}", "{$RMON.BCAST.PCT.WARN}")
T_BCAST_WARN = trigger(
    "storm.bcast.warn", [ITEM_BCAST, ITEM_PKTS],
    expression=_bw[0], recovery_mode="RECOVERY_EXPRESSION", recovery_expression=_bw[1],
    name="RMON [{#IFNAME}]: High broadcast rate",
    event_name="RMON [{#IFNAME}]: High broadcast rate (>" + ctx("{$RMON.BCAST.PPS.WARN}") + " pps or >"
               + ctx("{$RMON.BCAST.PCT.WARN}") + "% of packets)",
    opdata="Broadcast: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE2}",
    priority="WARNING",
    description="Broadcast rate or share of packets above the WARNING thresholds over {$RMON.STORM.WINDOW}.",
    deps=[T_BCAST_HIGH], tags=tags(("scope", "performance")),
)
_mw = storm_expr(ITEM_MCAST, "{$RMON.MCAST.PPS.HIGH}", "{$RMON.MCAST.PCT.HIGH}")
T_MCAST_HIGH = trigger(
    "storm.mcast.high", [ITEM_MCAST, ITEM_PKTS],
    expression=_mw[0], recovery_mode="RECOVERY_EXPRESSION", recovery_expression=_mw[1],
    name="RMON [{#IFNAME}]: Multicast storm",
    event_name="RMON [{#IFNAME}]: Multicast storm (>" + ctx("{$RMON.MCAST.PPS.HIGH}") + " pps or >"
               + ctx("{$RMON.MCAST.PCT.HIGH}") + "% of packets)",
    opdata="Multicast: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE2}",
    priority="HIGH",
    description="Multicast rate or share of packets above the HIGH thresholds over {$RMON.STORM.WINDOW}. "
                "Usual causes: loop, IGMP snooping off or without querier, runaway stream.",
    deps=[T_SAT], tags=tags(("scope", "performance")),
)
_mw = storm_expr(ITEM_MCAST, "{$RMON.MCAST.PPS.WARN}", "{$RMON.MCAST.PCT.WARN}")
T_MCAST_WARN = trigger(
    "storm.mcast.warn", [ITEM_MCAST, ITEM_PKTS],
    expression=_mw[0], recovery_mode="RECOVERY_EXPRESSION", recovery_expression=_mw[1],
    name="RMON [{#IFNAME}]: High multicast rate",
    event_name="RMON [{#IFNAME}]: High multicast rate (>" + ctx("{$RMON.MCAST.PPS.WARN}") + " pps or >"
               + ctx("{$RMON.MCAST.PCT.WARN}") + "% of packets)",
    opdata="Multicast: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE2}",
    priority="WARNING",
    description="Multicast rate or share of packets above the WARNING thresholds over {$RMON.STORM.WINDOW}.",
    deps=[T_MCAST_HIGH], tags=tags(("scope", "performance")),
)

T_STATUS = trigger(
    "entry.status", [ITEM_STATUS],
    expression=f"last({ref(ITEM_STATUS['key'])})<>1",
    name="RMON [{#IFNAME}]: etherStats entry is not valid",
    opdata="Status: {ITEM.LASTVALUE1}",
    priority="INFO",
    description="The etherStats control entry left the valid(1) state: its counters are not maintained.",
    tags=tags(("scope", "notice")),
)


def anomaly(seed: str, item: dict, min_macro: str, what: str, priority: str, deps: list[dict]) -> dict:
    """Last hour and last 15 minutes against the highest of the same hours of the last 4 weeks.

    Not baselinedev(): it counts the abnormal hour in its own standard deviation, so with n weeks it never exceeds sqrt(n)
    (2 with 4 weeks), and it is unknown as long as the previous week is missing.
    """
    r, hour = ref(item["key"]), "1h:now/h"
    on, floor, ratio = ctx("{$RMON.ANOMALY.CONTROL}"), ctx(min_macro), ctx("{$RMON.ANOMALY.RATIO}")
    weeks = [f"{hour}-{n_}w" for n_ in range(1, 5)]
    top = "max(" + ",".join(f"trendavg({r},{w})" for w in weeks) + ")"
    expr = (f"{on}=1 and trendcount({r},{hour})>0 and " + " and ".join(f"trendcount({r},{w})>0" for w in weeks)
            + f" and count({r},15m)>0 and trendavg({r},{hour})>{floor} and trendavg({r},{hour})>{ratio}*{top}"
              f" and avg({r},15m)>{floor} and avg({r},15m)>{ratio}*{top}")
    # Zabbix evaluates the recovery expression while the trigger is closed too: it must not depend on a missing value
    recovery = (f"{on}<>1 or count({r},15m)=0 or " + " or ".join(f"trendcount({r},{w})=0" for w in weeks)
                + f" or avg({r},15m)<0.8*{floor} or avg({r},15m)<0.8*{ratio}*{top}")
    return trigger(
        "anomaly." + seed, [item],
        expression=expr,
        recovery_mode="RECOVERY_EXPRESSION",
        recovery_expression=recovery,
        name=f"RMON [{{#IFNAME}}]: Abnormal {what} compared to previous weeks",
        event_name=f"RMON [{{#IFNAME}}]: Abnormal {what} (last hour >{ratio} times the highest of the same hours of the last 4 weeks)",
        priority=priority,
        description=f"The average {what} of the last full hour and of the last 15 minutes is far above each of the same hours of the last "
                    "4 weeks. It is not always a failure: a large copy, a first backup or a new device does it too. Find what started at "
                    "that time on this port. Needs 4 weeks of history. Closes when the rate is back, by hand if it is explained, and "
                    "{$RMON.ANOMALY.CONTROL} set to 0 for this port switches it off.",
        opdata="Current: {ITEM.LASTVALUE1}",
        manual_close="YES",
        deps=deps,
        tags=tags(("scope", "performance"), ("type", "anomaly")),
    )


T_AN_BITS = anomaly("bits", ITEM_BITS, "{$RMON.ANOMALY.BITS.MIN}", "traffic", "INFO", [T_SAT])
T_AN_PKTS = anomaly("pkts", ITEM_PKTS, "{$RMON.ANOMALY.PKTS.MIN}", "packet rate", "INFO", [T_SAT])
T_AN_BCAST = anomaly("bcast", ITEM_BCAST, "{$RMON.ANOMALY.BCAST.MIN}", "broadcast rate", "WARNING",
                     [T_BCAST_WARN])
T_AN_MCAST = anomaly("mcast", ITEM_MCAST, "{$RMON.ANOMALY.MCAST.MIN}", "multicast rate", "WARNING",
                     [T_MCAST_WARN])
T_AN_ERR = anomaly("errors", ITEM_ERRORS, "{$RMON.ANOMALY.ERRORS.MIN}", "frame error rate", "WARNING",
                   [T_CRC_WARN, T_FRAG, T_UNDER, T_JAB])

# Graph prototypes -----------------------------------------------------------
COLORS = ["199C0D", "F63100", "2774A4", "F7941D", "FC6EA3", "6C59DC", "C7A72D", "BA2A5D", "00BFFF"]


def graph(name: str, items: list[dict], **extra) -> dict:
    g = {"uuid": uid("graph_prototype/" + name), "name": name}
    g.update(extra)
    g["graph_items"] = []
    for n_, it in enumerate(items):
        gi = {}
        if n_:
            gi["sortorder"] = str(n_)
        gi["color"] = COLORS[n_ % len(COLORS)]
        gi["item"] = {"host": T, "key": it["key"]}
        g["graph_items"].append(gi)
    return g


GRAPHS = [
    graph("RMON [{#IFNAME}]: Traffic", [ITEM_BITS]),
    graph("RMON [{#IFNAME}]: Packets", [ITEM_PKTS, ITEM_BCAST, ITEM_MCAST]),
    graph("RMON [{#IFNAME}]: Errors", [ITEM_CRC, ITEM_UNDER, ITEM_OVER, ITEM_FRAG, ITEM_JAB, ITEM_COLL, ITEM_DROPS]),
    graph("RMON [{#IFNAME}]: Frame size distribution", ITEM_SIZES, type="STACKED"),
]


# Discovery rule -------------------------------------------------------------
def build_discovery() -> dict:
    protos = [ITEM_STATUS, ITEM_COUNTER] + RATE_ITEMS
    for p in protos:
        trg = ITEM_TRIGGERS.pop(p["key"], None)
        if trg:
            p["trigger_prototypes"] = trg
    if ITEM_TRIGGERS:
        raise SystemExit(f"orphan trigger prototypes: {list(ITEM_TRIGGERS)}")
    protos.sort(key=lambda x: x["key"])
    return {
        "uuid": uid("discovery/rmon.ether.discovery"),
        "name": "RMON etherStats discovery",
        "type": "DEPENDENT",
        "key": "rmon.ether.discovery",
        "delay": "0",
        "filter": {
            "evaltype": "AND",
            "conditions": [
                {"macro": "{#IFNAME}", "value": "{$RMON.LLD.FILTER.IFNAME.MATCHES}", "formulaid": "A"},
                {"macro": "{#IFNAME}", "value": "{$RMON.LLD.FILTER.IFNAME.NOT_MATCHES}",
                 "operator": "NOT_MATCHES_REGEX", "formulaid": "B"},
                {"macro": "{#RMON.STATUS}", "value": "{$RMON.LLD.FILTER.STATUS.MATCHES}", "formulaid": "C"},
            ],
        },
        "description": "Discovers the rows of etherStatsTable (RFC 2819) and maps etherStatsDataSource "
                       "(ifIndex.N) to the IF-MIB interface name, alias and speed. Uses HC-RMON-MIB "
                       "(RFC 3273) 64-bit counters for octets, packets and frame-size buckets when the "
                       "device implements them, 32-bit RMON-MIB counters otherwise.",
        "item_prototypes": protos,
        "trigger_prototypes": RULE_TRIGGERS,
        "graph_prototypes": GRAPHS,
        "master_item": {"key": DISCO_WALK_KEY},
        "preprocessing": [
            {"type": "SNMP_WALK_TO_JSON", "parameters": [
                "{#RMON.DATASOURCE}", oid("etherStatsDataSource"), "0",
                "{#RMON.OWNER}", oid("etherStatsOwner"), "0",
                "{#RMON.STATUS}", oid("etherStatsStatus"), "0",
                "{#RMON.HC.OCTETS}", oid("etherStatsHighCapacityOctets"), "0",
                "{#IF.NAME}", oid("ifName"), "0",
                "{#IF.DESCR}", oid("ifDescr"), "0",
                "{#IF.ALIAS}", oid("ifAlias"), "0",
                "{#IF.HIGHSPEED}", oid("ifHighSpeed"), "0",
                "{#IF.SPEED}", oid("ifSpeed"), "0",
            ], "error_handler": "DISCARD_VALUE"},
            {"type": "JAVASCRIPT", "parameters": [JS_DISCOVERY]},
            {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$RMON.LLD.HEARTBEAT}"]},
        ],
    }


def build_template() -> dict:
    discovery = build_discovery()
    disco_oids = [oid(n_) for n_ in ("etherStatsDataSource", "etherStatsOwner", "etherStatsStatus",
                                     "etherStatsHighCapacityOctets", "ifName", "ifDescr", "ifAlias",
                                     "ifHighSpeed", "ifSpeed")]
    items = [
        {
            "uuid": uid("item/" + DISCO_WALK_KEY),
            "name": "RMON: Get etherStats control data",
            "type": "SNMP_AGENT",
            "snmp_oid": "walk[" + ",".join(disco_oids) + "]",
            "key": DISCO_WALK_KEY,
            "delay": "{$RMON.INTERVAL.SLOW}",
            "history": "0",
            "value_type": "TEXT",
            "description": "Master item: etherStats control columns (data source, owner, status), presence of "
                           "HC-RMON 64-bit counters, IF-MIB names and speeds. Feeds the discovery rule.",
            "tags": tags(("component", "raw")),
        },
        {
            "uuid": uid("item/" + ENTRIES_KEY),
            "name": "RMON: etherStats entries",
            "type": "DEPENDENT",
            "key": ENTRIES_KEY,
            "delay": "0",
            "history": "7d",
            "description": "Number of etherStats entries returned by the statistics walk. Kept at least once "
                           "a minute so that 'nodata' works.",
            "preprocessing": [{"type": "JAVASCRIPT", "parameters": [JS_ENTRIES]},
                              {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["1m"]}],
            "master_item": {"key": STATS_WALK_KEY},
            "tags": tags(("component", "network"), ("rmon", "status")),
            "triggers": [TRG_EMPTY, TRG_NODATA],
        },
        {
            "uuid": uid("item/" + STATS_WALK_KEY),
            "name": "RMON: Get etherStats data",
            "type": "SNMP_AGENT",
            "snmp_oid": f"walk[{ETHER_STATS_ENTRY},{ETHER_STATS_HC_ENTRY}]",
            "key": STATS_WALK_KEY,
            "delay": "{$RMON.INTERVAL.FAST}",
            "history": "0",
            "value_type": "TEXT",
            "description": "Master item: one SNMP bulk walk of etherStatsTable (RFC 2819) and "
                           "etherStatsHighCapacityTable (RFC 3273; ignored when absent). Every rate item is a "
                           "dependent item of this walk: one SNMP exchange per interval for the whole device.",
            "tags": tags(("component", "raw")),
        },
    ]
    items.sort(key=lambda x: x["key"])
    description = (
        "Generic RMON template (RFC 2819 RMON-MIB statistics group, RFC 3273 HC-RMON-MIB 64-bit counters).\n"
        "Discovers etherStatsTable entries and maps them to interface names; collects traffic, packets, "
        "broadcast/multicast, frame errors and frame-size distribution from a single SNMP walk; alerts on "
        "frame errors, broadcast/multicast storms (fixed thresholds with hysteresis) and on anomalies "
        "versus the same hour of the previous weeks (trends).\n"
        "Works with any SNMP device implementing RMON-MIB etherStatsTable. Vendor independent.\n"
        "Set {$RMON.INTERVAL.FAST} according to the device size (default 5s, see README).\n\n"
        f"Author: {AUTHOR}\nSource: {REPO_URL}\nLicense: MIT\n"
        f"Template version: {TEMPLATE_VERSION}"
    )
    tpl = {
        "uuid": uid("template/" + TEMPLATE),
        "template": TEMPLATE,
        "name": TEMPLATE,
        "description": description,
        "vendor": {"name": AUTHOR, "version": TEMPLATE_VERSION},
        "groups": [{"name": GROUP}],
        "items": items,
        "discovery_rules": [discovery],
        "tags": tags(("class", "network"), ("target", "rmon")),
        "macros": [{"macro": m, "value": v, "description": d} for m, v, d in MACROS],
        "dashboards": [build_dashboard()],
        "valuemaps": [
            {"uuid": uid("valuemap/RMON counter width"), "name": "RMON counter width", "mappings": [
                {"value": "32", "newvalue": "32-bit (RMON-MIB, RFC 2819)"},
                {"value": "64", "newvalue": "64-bit (HC-RMON-MIB, RFC 3273)"},
            ]},
            {"uuid": uid("valuemap/RMON-MIB::EntryStatus"), "name": "RMON-MIB::EntryStatus", "mappings": [
                {"value": "1", "newvalue": "valid"},
                {"value": "2", "newvalue": "createRequest"},
                {"value": "3", "newvalue": "underCreation"},
                {"value": "4", "newvalue": "invalid"},
            ]},
        ],
    }
    return {"zabbix_export": {
        "version": EXPORT_VERSION,
        "template_groups": [{"uuid": GROUP_UUID, "name": GROUP}],
        "templates": [tpl],
    }}


def build_dashboard() -> dict:
    """Full HD dashboard: traffic honeycomb + problems on top, the four graph prototypes below."""
    widgets = [
        {"type": "honeycomb", "name": "Traffic by interface", "width": "36", "height": "5", "fields": [
            {"type": "STRING", "name": "bg_color", "value": "97AAB3"},
            {"type": "STRING", "name": "items.0", "value": "*: Traffic"},
            {"type": "STRING", "name": "primary_label", "value": '{{ITEM.NAME}.regsub("\\[(.*)\\]", "\\1")}'},
            {"type": "INTEGER", "name": "primary_label_size_type", "value": "1"},
            {"type": "STRING", "name": "reference", "value": "RMAAA"},
        ]},
        {"type": "problems", "name": "RMON problems", "x": "36", "width": "36", "height": "5", "fields": [
            {"type": "INTEGER", "name": "show", "value": "3"},
            {"type": "INTEGER", "name": "show_opdata", "value": "2"},
            {"type": "INTEGER", "name": "show_tags", "value": "1"},
            {"type": "STRING", "name": "tag_priority", "value": "scope"},
            {"type": "STRING", "name": "reference", "value": "RMAAB"},
        ]},
    ]
    refs = ["RMAAC", "RMAAD", "RMAAE", "RMAAF"]
    for n_, g in enumerate(GRAPHS):
        w = {"type": "graphprototype"}
        if n_ % 2:
            w["x"] = "36"
        w["y"] = str(5 + 10 * (n_ // 2))
        w["width"] = "36"
        w["height"] = "10"
        w["fields"] = [
            {"type": "INTEGER", "name": "columns", "value": "1"},
            {"type": "GRAPH_PROTOTYPE", "name": "graphid.0", "value": {"host": T, "name": g["name"]}},
            {"type": "STRING", "name": "reference", "value": refs[n_]},
        ]
        widgets.append(w)
    return {"uuid": uid("dashboard/RMON"), "name": "RMON", "pages": [{"name": "Interfaces", "widgets": widgets}]}


# --------------------------------------------------------------------------
# YAML output
# --------------------------------------------------------------------------
class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str)


def render() -> str:
    _seen_uuid_names.discard("")  # no-op, keeps the API explicit
    data = TEMPLATE_DATA
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=4096,
                     default_flow_style=False)


TEMPLATE_DATA = build_template()


def macros_md() -> str:
    lines = ["| Macro | Default | Description |", "| --- | --- | --- |"]
    for m, v, d in MACROS:
        lines.append(f"| `{m}` | `{v}` | {d} |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the YAML file is not up to date")
    ap.add_argument("--macros-md", action="store_true", help="print the macro table in Markdown")
    ap.add_argument("--output", type=Path, default=OUTPUT)
    a = ap.parse_args()
    if a.macros_md:
        print(macros_md())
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
