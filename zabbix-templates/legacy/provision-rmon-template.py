#!/usr/bin/env python3
"""OBSOLÈTE (2026-11-18) : remplacé par zabbix-templates/rmon/ et zabbix-setup/rmon/importer-template-rmon.py.
Ne plus lancer : recréerait l'ancien template « RMON-MIB by SNMP ». Conservé pour l'historique (legacy/README.md).

Provisionne le template generique 'RMON-MIB by SNMP' (RFC 2819) dans Zabbix 8.0
et le lie optionnellement aux hotes cibles (ex: ONT-s508cl-8s).

Couvre les 9 groupes RMON-MIB (1.3.6.1.2.1.16) via SNMP bulk walk + Dependent LLD :
  1. statistics (etherStatsTable)           - 1s
  2. history (historyControl + etherHistory) - 30s
  3. alarm (alarmTable)                      - 30s
  4. hosts (hostControl + hostTable)         - 30s
  5. hostTopN (hostTopNControl + Table)      - 30s
  6. matrix (matrixControlTable)             - 30s
  7. filter (channelTable)                   - 30s
  8. capture (bufferControlTable)            - 30s
  9. event (eventTable + logTable)           - 30s
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from typing import Any

API_URL = os.environ.get("ZABBIX_API_URL", "http://192.168.0.16/api_jsonrpc.php")
GPG_TOKEN_FILE = os.path.expanduser(os.environ.get("ZABBIX_GPG_TOKEN", "~/Documents/GitHub/pve/cles/zabbix-mcp-token.gpg"))
TEMPLATE_HOST = "RMON-MIB by SNMP"
TEMPLATE_GROUP_ID = "9"  # Templates/Network devices


def get_token() -> str:
    env_tok = os.environ.get("ZABBIX_TOKEN", "").strip()
    if env_tok:
        return env_tok
    raw = subprocess.check_output(["gpg", "-dq", GPG_TOKEN_FILE], text=True)
    return json.loads(raw)["token"]


def zbx(token: str, method: str, params: Any) -> Any:
    payload = json.dumps({
        "jsonrpc": "2.0",
        "method": method,
        "params": params,
        "id": 1,
    }).encode()
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json-rpc",
            "Authorization": f"Bearer {token}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode())
    if "error" in data:
        raise RuntimeError(f"Zabbix API {method} error: {data['error']}")
    return data["result"]


def pp_walk_val(oid_with_macro: str, discard_on_error: bool = True) -> list[dict[str, Any]]:
    return [{
        "type": "28",  # SNMP walk value
        "params": f"{oid_with_macro}\n0",
        "error_handler": "1" if discard_on_error else "0",
        "error_handler_params": "",
    }]


def pp_walk_json(mappings: list[tuple[str, str]], discard_on_error: bool = True) -> list[dict[str, Any]]:
    lines: list[str] = []
    for macro, oid in mappings:
        lines.extend([macro, oid, "0"])
    return [{
        "type": "29",  # SNMP walk to JSON
        "params": "\n".join(lines),
        "error_handler": "1" if discard_on_error else "0",
        "error_handler_params": "",
    }]


def pp_rate_bps(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "10", "params": "", "error_handler": "0", "error_handler_params": ""},
        {"type": "1", "params": "8", "error_handler": "0", "error_handler_params": ""},
    ]


def pp_rate_pps(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "10", "params": "", "error_handler": "0", "error_handler_params": ""},
    ]


def pp_rate_mbps_from_octets(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "10", "params": "", "error_handler": "0", "error_handler_params": ""},
        {"type": "1", "params": "0.000001", "error_handler": "0", "error_handler_params": ""},
    ]


def pp_total_mb_from_octets(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "1", "params": "0.000001", "error_handler": "0", "error_handler_params": ""},
    ]


def js_payload_total_mb(idx_macro: str = "{#SNMPINDEX}") -> str:
    # ATTENTION : etherStatsOctets / etherStatsPkts sont des Counter32 (RFC 2819). Ils
    # reviennent à 0 tous les 2^32 octets (~4,29 Go, soit ~34 s à 1 Gbit/s) : la valeur
    # n'est PAS un total depuis le démarrage. Pour un vrai cumul, utiliser IF-MIB
    # ifHCInOctets/ifHCOutOctets (Counter64) ou etherStatsHighCapacityTable (RFC 3273).
    return (
        "var lines = value.split(/\\r?\\n/);\n"
        "var octets = null, pkts = null;\n"
        f"var reOct = /^\\.1\\.3\\.6\\.1\\.2\\.1\\.16\\.1\\.1\\.1\\.4\\.{idx_macro}\\s*=\\s*(?:[A-Za-z0-9]+:\\s*)?(\\d+)/;\n"
        f"var rePkt = /^\\.1\\.3\\.6\\.1\\.2\\.1\\.16\\.1\\.1\\.1\\.5\\.{idx_macro}\\s*=\\s*(?:[A-Za-z0-9]+:\\s*)?(\\d+)/;\n"
        "for (var i = 0; i < lines.length; i++) {\n"
        "  var m1 = lines[i].match(reOct);\n"
        "  if (m1) octets = parseFloat(m1[1]);\n"
        "  var m2 = lines[i].match(rePkt);\n"
        "  if (m2) pkts = parseFloat(m2[1]);\n"
        "}\n"
        "if (octets === null || pkts === null) throw 'Missing stats';\n"
        "return Math.max(0, octets - 18 * pkts) / 1000000;"
    )


def pp_static_text(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "20", "params": "1h", "error_handler": "0", "error_handler_params": ""},
    ]


def pp_static_uint(oid_with_macro: str) -> list[dict[str, Any]]:
    return pp_walk_val(oid_with_macro) + [
        {"type": "20", "params": "10m", "error_handler": "0", "error_handler_params": ""},
    ]


def ensure_template(token: str) -> str:
    existing = zbx(token, "template.get", {"filter": {"host": [TEMPLATE_HOST]}})
    if existing:
        tid = existing[0]["templateid"]
        print(f"Template '{TEMPLATE_HOST}' deja present (templateid={tid}).")
        return tid

    res = zbx(token, "template.create", {
        "host": TEMPLATE_HOST,
        "name": TEMPLATE_HOST,
        "groups": [{"groupid": TEMPLATE_GROUP_ID}],
        "description": (
            "Template generique RMON-MIB (RFC 2819, .1.3.6.1.2.1.16) avec autodiscovery LLD "
            "pour les 9 groupes RMON : statistics, history, alarm, hosts, hostTopN, matrix, filter, capture, event. "
            "Compatible multi-constructeurs (ONT-s508cl-8s, Arista EOS, Cisco, etc.)."
        ),
    })
    tid = res["templateids"][0]
    print(f"Template '{TEMPLATE_HOST}' cree (templateid={tid}).")
    return tid


def ensure_valuemaps(token: str, tid: str) -> dict[str, str]:
    specs = {
        "RMON EntryStatus": [
            {"value": "1", "newvalue": "valid"},
            {"value": "2", "newvalue": "createRequest"},
            {"value": "3", "newvalue": "underCreation"},
            {"value": "4", "newvalue": "invalid"},
        ],
        "RMON AlarmSampleType": [
            {"value": "1", "newvalue": "absoluteValue"},
            {"value": "2", "newvalue": "deltaValue"},
        ],
        "RMON EventType": [
            {"value": "1", "newvalue": "none"},
            {"value": "2", "newvalue": "log"},
            {"value": "3", "newvalue": "snmp-trap"},
            {"value": "4", "newvalue": "log-and-trap"},
        ],
        "RMON ChannelAcceptType": [
            {"value": "1", "newvalue": "acceptMatched"},
            {"value": "2", "newvalue": "acceptFailed"},
        ],
        "RMON ChannelDataControl": [
            {"value": "1", "newvalue": "on"},
            {"value": "2", "newvalue": "off"},
        ],
        "RMON BufferFullStatus": [
            {"value": "1", "newvalue": "spaceAvailable"},
            {"value": "2", "newvalue": "full"},
        ],
        "RMON BufferFullAction": [
            {"value": "1", "newvalue": "lockWhenFull"},
            {"value": "2", "newvalue": "wrapWhenFull"},
        ],
    }
    existing = {
        vm["name"]: vm["valuemapid"]
        for vm in zbx(token, "valuemap.get", {"hostids": [tid]})
    }
    out: dict[str, str] = {}
    for name, mappings in specs.items():
        if name in existing:
            out[name] = existing[name]
        else:
            res = zbx(token, "valuemap.create", {
                "hostid": tid,
                "name": name,
                "mappings": mappings,
            })
            out[name] = res["valuemapids"][0]
    return out


def ensure_master_items(token: str, tid: str) -> dict[str, str]:
    existing = {
        it["key_"]: it["itemid"]
        for it in zbx(token, "item.get", {"hostids": [tid], "output": ["itemid", "key_"]})
    }

    walks = [
        ("rmon.stats.walk", "RMON Statistics walk (etherStatsTable)", "walk[1.3.6.1.2.1.16.1.1]", "1s"),
        ("rmon.history.walk", "RMON History walk (historyControl + etherHistory)", "walk[1.3.6.1.2.1.16.2.1,1.3.6.1.2.1.16.2.2]", "30s"),
        ("rmon.alarm.walk", "RMON Alarm walk (alarmTable)", "walk[1.3.6.1.2.1.16.3.1]", "30s"),
        ("rmon.hosts.walk", "RMON Hosts walk (hostControl + hostTable)", "walk[1.3.6.1.2.1.16.4.1,1.3.6.1.2.1.16.4.2]", "30s"),
        ("rmon.hosttopn.walk", "RMON HostTopN walk (hostTopNControl + Table)", "walk[1.3.6.1.2.1.16.5.1,1.3.6.1.2.1.16.5.2]", "30s"),
        ("rmon.matrix.walk", "RMON Matrix walk (matrixControlTable)", "walk[1.3.6.1.2.1.16.6.1]", "30s"),
        ("rmon.filter.walk", "RMON Filter walk (channelTable)", "walk[1.3.6.1.2.1.16.7.2]", "30s"),
        ("rmon.capture.walk", "RMON Capture walk (bufferControlTable)", "walk[1.3.6.1.2.1.16.8.1]", "30s"),
        ("rmon.event.walk", "RMON Event walk (eventTable + logTable)", "walk[1.3.6.1.2.1.16.9.1,1.3.6.1.2.1.16.9.2]", "30s"),
    ]

    ids: dict[str, str] = {}
    for key_, name, snmp_oid, delay in walks:
        if key_ in existing:
            ids[key_] = existing[key_]
            continue
        res = zbx(token, "item.create", {
            "hostid": tid,
            "name": name,
            "key_": key_,
            "type": 20,  # SNMP agent
            "snmp_oid": snmp_oid,
            "value_type": 4,  # Text
            "delay": delay,
            "history": "0",
            "trends": "0",
            "tags": [{"tag": "component", "value": "rmon-raw"}],
        })
        ids[key_] = res["itemids"][0]

    # Global dependent item: latest RMON event log entries
    log_key = "rmon.event.log.latest"
    if log_key not in existing:
        js = (
            "if (!value || !value.trim()) return 'No RMON event logs';\n"
            "var lines = value.split(/\\r?\\n/), out = [];\n"
            "for (var i = 0; i < lines.length; i++) {\n"
            "  var m = lines[i].match(/^\\.1\\.3\\.6\\.1\\.2\\.1\\.16\\.9\\.2\\.1\\.4\\.(\\d+\\.\\d+)\\s*=\\s*(?:STRING:\\s*)?\"?(.*?)\"?$/);\n"
            "  if (m) out.push('[' + m[1] + '] ' + m[2]);\n"
            "}\n"
            "return out.length ? out.slice(-10).join('\\n') : 'No RMON event logs';"
        )
        res = zbx(token, "item.create", {
            "hostid": tid,
            "name": "RMON Event Log (latest)",
            "key_": log_key,
            "type": 18,
            "master_itemid": ids["rmon.event.walk"],
            "value_type": 4,
            "history": "7d",
            "trends": "0",
            "preprocessing": [
                {"type": "21", "params": js, "error_handler": "0", "error_handler_params": ""},
                {"type": "20", "params": "1h", "error_handler": "0", "error_handler_params": ""},
            ],
            "tags": [{"tag": "rmon-group", "value": "event"}],
        })
        ids[log_key] = res["itemids"][0]
    else:
        ids[log_key] = existing[log_key]

    return ids


def ensure_lld_rule(
    token: str,
    tid: str,
    key_: str,
    name: str,
    master_itemid: str,
    mappings: list[tuple[str, str]],
    lifetime: str = "7d",
) -> str:
    existing = zbx(token, "discoveryrule.get", {
        "hostids": [tid],
        "filter": {"key_": [key_]},
        "output": ["itemid"],
    })
    if existing:
        return existing[0]["itemid"]

    res = zbx(token, "discoveryrule.create", {
        "hostid": tid,
        "name": name,
        "key_": key_,
        "type": 18,  # Dependent
        "master_itemid": master_itemid,
        "delay": "0",
        "lifetime_type": 0,
        "lifetime": lifetime,
        "enabled_lifetime_type": 2,
        "enabled_lifetime": "0",
        "preprocessing": pp_walk_json(mappings),
    })
    return res["itemids"][0]


def ensure_item_proto(
    token: str,
    tid: str,
    ruleid: str,
    existing_map: dict[str, str],
    spec: dict[str, Any],
) -> str:
    key_ = spec["key_"]
    if key_ in existing_map:
        return existing_map[key_]
    payload = {
        "hostid": tid,
        "ruleid": ruleid,
        "history": spec.get("history", "7d"),
        "trends": spec.get("trends", "365d" if spec["value_type"] in (0, 3) else "0"),
        **spec,
    }
    res = zbx(token, "itemprototype.create", payload)
    iid = res["itemids"][0]
    existing_map[key_] = iid
    return iid


def ensure_trigger_proto(
    token: str,
    existing_descs: set[str],
    description: str,
    expression: str,
    priority: int,
    comments: str = "",
) -> None:
    if description in existing_descs:
        return
    zbx(token, "triggerprototype.create", {
        "description": description,
        "expression": expression,
        "priority": priority,
        "comments": comments,
    })
    existing_descs.add(description)


def ensure_graph_proto(
    token: str,
    existing_names: set[str],
    name: str,
    gitems: list[dict[str, Any]],
    graphtype: int = 0,
    ymin_type: int = 1,
    yaxismin: float = 0.0,
) -> None:
    if name in existing_names:
        return
    zbx(token, "graphprototype.create", {
        "name": name,
        "width": 900,
        "height": 240,
        "graphtype": graphtype,
        "ymin_type": ymin_type,
        "yaxismin": yaxismin,
        "gitems": gitems,
    })
    existing_names.add(name)


def build_statistics_lld(token: str, tid: str, master_id: str, vms: dict[str, str]) -> None:
    ruleid = ensure_lld_rule(
        token, tid,
        "rmon.stats.discovery",
        "RMON Statistics Discovery (etherStatsTable)",
        master_id,
        [
            ("{#RMON_DATASOURCE}", "1.3.6.1.2.1.16.1.1.1.2"),
            ("{#RMON_OWNER}", "1.3.6.1.2.1.16.1.1.1.20"),
            ("{#RMON_STATUS}", "1.3.6.1.2.1.16.1.1.1.21"),
        ],
    )
    existing = {
        p["key_"]: p["itemid"]
        for p in zbx(token, "itemprototype.get", {"discoveryids": [ruleid], "output": ["itemid", "key_"]})
    }
    base = "1.3.6.1.2.1.16.1.1.1"
    tag = [{"tag": "rmon-group", "value": "statistics"}]

    proto_defs = [
        {"name": "RMON Stats [{#SNMPINDEX}]: DataSource", "key_": "rmon.stats.datasource[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 4, "trends": "0", "preprocessing": pp_static_text(f"{base}.2.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Owner", "key_": "rmon.stats.owner[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 4, "trends": "0", "preprocessing": pp_static_text(f"{base}.20.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Status", "key_": "rmon.stats.status[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint(f"{base}.21.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Traffic (bps)", "key_": "rmon.stats.octets.bps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "bps", "preprocessing": pp_rate_bps(f"{base}.4.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Packets (pps)", "key_": "rmon.stats.pkts.pps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.5.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Broadcast (pps)", "key_": "rmon.stats.broadcast.pps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.6.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Multicast (pps)", "key_": "rmon.stats.multicast.pps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.7.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Drop Events (pps)", "key_": "rmon.stats.drop_events[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.3.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: CRC/Align Errors (pps)", "key_": "rmon.stats.crc_align_errors[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.8.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Undersize Pkts (pps)", "key_": "rmon.stats.undersize_pkts[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.9.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Oversize Pkts (pps)", "key_": "rmon.stats.oversize_pkts[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.10.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Fragments (pps)", "key_": "rmon.stats.fragments[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.11.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Jabbers (pps)", "key_": "rmon.stats.jabbers[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.12.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Collisions (pps)", "key_": "rmon.stats.collisions[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.13.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 64B (pps)", "key_": "rmon.stats.pkts64[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.14.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 65-127B (pps)", "key_": "rmon.stats.pkts65_127[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.15.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 128-255B (pps)", "key_": "rmon.stats.pkts128_255[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.16.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 256-511B (pps)", "key_": "rmon.stats.pkts256_511[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.17.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 512-1023B (pps)", "key_": "rmon.stats.pkts512_1023[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.18.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Frame 1024-1518B (pps)", "key_": "rmon.stats.pkts1024_1518[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{base}.19.{{#SNMPINDEX}}"), "tags": tag},
        {
            "name": "RMON Stats [{#SNMPINDEX}]: Unicast (pps)",
            "key_": "rmon.stats.unicast.pps[{#SNMPINDEX}]",
            "type": 15,  # Calculated
            "delay": "1s",
            "value_type": 0,
            "units": "pps",
            "params": (
                "max(0, last(//rmon.stats.pkts.pps[{#SNMPINDEX}])"
                " - last(//rmon.stats.broadcast.pps[{#SNMPINDEX}])"
                " - last(//rmon.stats.multicast.pps[{#SNMPINDEX}]))"
            ),
            "tags": tag,
        },
        {
            "name": "RMON Stats [{#SNMPINDEX}]: Total Errors (pps)",
            "key_": "rmon.stats.errors.total.pps[{#SNMPINDEX}]",
            "type": 15,  # Calculated
            "delay": "1s",
            "value_type": 0,
            "units": "pps",
            "params": (
                "last(//rmon.stats.crc_align_errors[{#SNMPINDEX}])"
                " + last(//rmon.stats.undersize_pkts[{#SNMPINDEX}])"
                " + last(//rmon.stats.oversize_pkts[{#SNMPINDEX}])"
                " + last(//rmon.stats.fragments[{#SNMPINDEX}])"
                " + last(//rmon.stats.jabbers[{#SNMPINDEX}])"
                " + last(//rmon.stats.collisions[{#SNMPINDEX}])"
            ),
            "tags": tag,
        },
        {"name": "RMON Stats [{#SNMPINDEX}]: Counter32 octets (MB, repart a 0 tous les ~4295 MB)", "key_": "rmon.stats.megabytes.total[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "MB", "preprocessing": pp_total_mb_from_octets(f"{base}.4.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Payload estime (MB, Counter32, PAS un total depuis le demarrage)", "key_": "rmon.stats.payload.total_mb[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "MB", "preprocessing": [{"type": "21", "params": js_payload_total_mb(), "error_handler": "0", "error_handler_params": ""}], "tags": tag},
        {"name": "RMON Stats [{#SNMPINDEX}]: Throughput L2 (MB/s)", "key_": "rmon.stats.megabytes_per_sec[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "MB/s", "preprocessing": pp_rate_mbps_from_octets(f"{base}.4.{{#SNMPINDEX}}"), "tags": tag},
        {
            "name": "RMON Stats [{#SNMPINDEX}]: Real Payload Throughput (MB/s)",
            "key_": "rmon.stats.payload.mb_per_sec[{#SNMPINDEX}]",
            "type": 15,
            "delay": "1s",
            "value_type": 0,
            "units": "MB/s",
            "params": (
                "max(0, (last(//rmon.stats.octets.bps[{#SNMPINDEX}]) / 8"
                " - 18 * last(//rmon.stats.pkts.pps[{#SNMPINDEX}])) / 1000000)"
            ),
            "tags": tag,
        },
        {
            "name": "RMON Stats [{#SNMPINDEX}]: Frame-Size Est. Payload (MB/s)",
            "key_": "rmon.stats.mtu_hist.mb_per_sec[{#SNMPINDEX}]",
            "type": 15,
            "delay": "1s",
            "value_type": 0,
            "units": "MB/s",
            "params": (
                "(46 * last(//rmon.stats.pkts64[{#SNMPINDEX}])"
                " + 78 * last(//rmon.stats.pkts65_127[{#SNMPINDEX}])"
                " + 173.5 * last(//rmon.stats.pkts128_255[{#SNMPINDEX}])"
                " + 365.5 * last(//rmon.stats.pkts256_511[{#SNMPINDEX}])"
                " + 749.5 * last(//rmon.stats.pkts512_1023[{#SNMPINDEX}])"
                " + 1253 * last(//rmon.stats.pkts1024_1518[{#SNMPINDEX}])) / 1000000"
            ),
            "tags": tag,
        },
        {
            "name": "RMON Stats [{#SNMPINDEX}]: Wire Speed Incl. Preamble/IFG (Mbps)",
            "key_": "rmon.stats.wire.mbps[{#SNMPINDEX}]",
            "type": 15,
            "delay": "1s",
            "value_type": 0,
            "units": "Mbps",
            "params": "(last(//rmon.stats.octets.bps[{#SNMPINDEX}]) + 160 * last(//rmon.stats.pkts.pps[{#SNMPINDEX}])) / 1000000",
            "tags": tag,
        },
    ]

    pids = {d["key_"]: ensure_item_proto(token, tid, ruleid, existing, d) for d in proto_defs}

    existing_trigs = {
        t["description"]
        for t in zbx(token, "triggerprototype.get", {"discoveryids": [ruleid], "output": ["description"]})
    }
    ensure_trigger_proto(
        token, existing_trigs,
        "RMON Stats [{#SNMPINDEX}]: CRC/Align errors detected",
        f"min(/{TEMPLATE_HOST}/rmon.stats.crc_align_errors[{{#SNMPINDEX}}],30s)>0",
        2,
        "Erreurs CRC ou d'alignement detectees par RMON etherStatsCRCAlignErrors.",
    )
    ensure_trigger_proto(
        token, existing_trigs,
        "RMON Stats [{#SNMPINDEX}]: Packet drop events detected",
        f"min(/{TEMPLATE_HOST}/rmon.stats.drop_events[{{#SNMPINDEX}}],30s)>0",
        2,
        "Pertes de paquets detectees par la sonde RMON (etherStatsDropEvents).",
    )
    ensure_trigger_proto(
        token, existing_trigs,
        "RMON Stats [{#SNMPINDEX}]: Fragments or Jabbers detected",
        (
            f"last(/{TEMPLATE_HOST}/rmon.stats.fragments[{{#SNMPINDEX}}])>0 or "
            f"last(/{TEMPLATE_HOST}/rmon.stats.jabbers[{{#SNMPINDEX}}])>0"
        ),
        3,
        "Trames fragments (<64B) ou jabbers (>1518B avec erreur CRC) detectees.",
    )
    ensure_trigger_proto(
        token, existing_trigs,
        "RMON Stats [{#SNMPINDEX}]: Collisions detected",
        f"min(/{TEMPLATE_HOST}/rmon.stats.collisions[{{#SNMPINDEX}}],30s)>0",
        1,
        "Collisions Ethernet detectees (verifier le duplex du port).",
    )

    existing_graphs = {
        g["name"]
        for g in zbx(token, "graphprototype.get", {"discoveryids": [ruleid], "output": ["name"]})
    }
    ensure_graph_proto(
        token, existing_graphs,
        "RMON [{#SNMPINDEX}]: Traffic (bps)",
        [{"itemid": pids["rmon.stats.octets.bps[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 5, "calc_fnc": 2}],
    )
    ensure_graph_proto(
        token, existing_graphs,
        "RMON [{#SNMPINDEX}]: Packet Rate (Unicast / Broadcast / Multicast)",
        [
            {"itemid": pids["rmon.stats.unicast.pps[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.broadcast.pps[{#SNMPINDEX}]"], "color": "F63100", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.multicast.pps[{#SNMPINDEX}]"], "color": "2774A4", "drawtype": 0, "calc_fnc": 2},
        ],
        graphtype=1,
    )
    ensure_graph_proto(
        token, existing_graphs,
        "RMON [{#SNMPINDEX}]: Frame Size Distribution (64 to 1518B)",
        [
            {"itemid": pids["rmon.stats.pkts64[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.pkts65_127[{#SNMPINDEX}]"], "color": "2774A4", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.pkts128_255[{#SNMPINDEX}]"], "color": "F63100", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.pkts256_511[{#SNMPINDEX}]"], "color": "A54F10", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.pkts512_1023[{#SNMPINDEX}]"], "color": "FC6EA3", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.pkts1024_1518[{#SNMPINDEX}]"], "color": "6C59DC", "drawtype": 0, "calc_fnc": 2},
        ],
        graphtype=1,
    )
    ensure_graph_proto(
        token, existing_graphs,
        "RMON [{#SNMPINDEX}]: Errors, Drops & Collisions",
        [
            {"itemid": pids["rmon.stats.crc_align_errors[{#SNMPINDEX}]"], "color": "F63100", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.drop_events[{#SNMPINDEX}]"], "color": "FFA000", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.undersize_pkts[{#SNMPINDEX}]"], "color": "2774A4", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.oversize_pkts[{#SNMPINDEX}]"], "color": "6C59DC", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.fragments[{#SNMPINDEX}]"], "color": "A54F10", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.jabbers[{#SNMPINDEX}]"], "color": "FC6EA3", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.collisions[{#SNMPINDEX}]"], "color": "888888", "drawtype": 0, "calc_fnc": 2},
        ],
    )
    ensure_graph_proto(
        token, existing_graphs,
        "RMON [{#SNMPINDEX}]: Real Throughput (MB/s L2 vs Payload vs Frame-Size Est.)",
        [
            {"itemid": pids["rmon.stats.megabytes_per_sec[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 5, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.payload.mb_per_sec[{#SNMPINDEX}]"], "color": "2774A4", "drawtype": 0, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.mtu_hist.mb_per_sec[{#SNMPINDEX}]"], "color": "FFA000", "drawtype": 2, "calc_fnc": 2},
        ],
    )
    ensure_graph_proto(
        token, existing_graphs,
        # Nom conservé (le graphe existe déjà et est retrouvé par son nom ; le renommer en
        # créerait un second) MAIS la courbe est un Counter32 qui repart à 0 tous les ~4,29 Go.
        "RMON [{#SNMPINDEX}]: Total Volume Passed Since Up (MB)",
        [
            {"itemid": pids["rmon.stats.megabytes.total[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 5, "calc_fnc": 2},
            {"itemid": pids["rmon.stats.payload.total_mb[{#SNMPINDEX}]"], "color": "2774A4", "drawtype": 0, "calc_fnc": 2},
        ],
    )


def js_latest_history_col(col: int, scale: float = 1.0) -> str:
    return (
        "var lines = value.split(/\\r?\\n/);\n"
        "var bestS = -1, bestV = null;\n"
        f"var re = /^\\.1\\.3\\.6\\.1\\.2\\.1\\.16\\.2\\.2\\.1\\.{col}\\.{{#SNMPINDEX}}\\.(\\d+)\\s*=\\s*(?:[A-Za-z0-9]+:\\s*)?(-?\\d+)/;\n"
        "for (var i = 0; i < lines.length; i++) {\n"
        "  var m = lines[i].match(re);\n"
        "  if (m) {\n"
        "    var s = parseInt(m[1], 10);\n"
        "    if (s > bestS) { bestS = s; bestV = parseFloat(m[2]); }\n"
        "  }\n"
        "}\n"
        "if (bestV === null) throw 'No sample';\n"
        f"return bestV * {scale};"
    )


def build_history_lld(token: str, tid: str, master_id: str, vms: dict[str, str]) -> None:
    ruleid = ensure_lld_rule(
        token, tid,
        "rmon.history.discovery",
        "RMON History Discovery (historyControlTable)",
        master_id,
        [
            ("{#RMON_DATASOURCE}", "1.3.6.1.2.1.16.2.1.1.2"),
            ("{#RMON_OWNER}", "1.3.6.1.2.1.16.2.1.1.6"),
        ],
    )
    existing = {
        p["key_"]: p["itemid"]
        for p in zbx(token, "itemprototype.get", {"discoveryids": [ruleid], "output": ["itemid", "key_"]})
    }
    ctrl = "1.3.6.1.2.1.16.2.1.1"
    tag = [{"tag": "rmon-group", "value": "history"}]

    proto_defs = [
        {"name": "RMON History [{#SNMPINDEX}]: DataSource", "key_": "rmon.history.datasource[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 4, "trends": "0", "preprocessing": pp_static_text(f"{ctrl}.2.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Buckets Granted", "key_": "rmon.history.buckets_granted[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "preprocessing": pp_static_uint(f"{ctrl}.4.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Interval (s)", "key_": "rmon.history.interval[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "units": "s", "preprocessing": pp_static_uint(f"{ctrl}.5.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Status", "key_": "rmon.history.status[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint(f"{ctrl}.7.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Latest Utilization (%)", "key_": "rmon.history.utilization[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "%", "preprocessing": [{"type": "21", "params": js_latest_history_col(15, 0.01), "error_handler": "0", "error_handler_params": ""}], "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Latest Sample Octets", "key_": "rmon.history.octets[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "units": "B", "preprocessing": [{"type": "21", "params": js_latest_history_col(5, 1.0), "error_handler": "0", "error_handler_params": ""}], "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Latest Sample Pkts", "key_": "rmon.history.pkts[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "preprocessing": [{"type": "21", "params": js_latest_history_col(6, 1.0), "error_handler": "0", "error_handler_params": ""}], "tags": tag},
        {"name": "RMON History [{#SNMPINDEX}]: Latest Sample CRC Errors", "key_": "rmon.history.crc_errors[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "preprocessing": [{"type": "21", "params": js_latest_history_col(9, 1.0), "error_handler": "0", "error_handler_params": ""}], "tags": tag},
    ]
    pids = {d["key_"]: ensure_item_proto(token, tid, ruleid, existing, d) for d in proto_defs}

    existing_graphs = {
        g["name"]
        for g in zbx(token, "graphprototype.get", {"discoveryids": [ruleid], "output": ["name"]})
    }
    ensure_graph_proto(
        token, existing_graphs,
        "RMON History [{#SNMPINDEX}]: Utilization (%)",
        [{"itemid": pids["rmon.history.utilization[{#SNMPINDEX}]"], "color": "1A7C11", "drawtype": 5, "calc_fnc": 2}],
    )


def build_alarm_lld(token: str, tid: str, master_id: str, vms: dict[str, str]) -> None:
    ruleid = ensure_lld_rule(
        token, tid,
        "rmon.alarm.discovery",
        "RMON Alarm Discovery (alarmTable)",
        master_id,
        [
            ("{#ALARM_VARIABLE}", "1.3.6.1.2.1.16.3.1.1.3"),
            ("{#RMON_OWNER}", "1.3.6.1.2.1.16.3.1.1.11"),
        ],
    )
    existing = {
        p["key_"]: p["itemid"]
        for p in zbx(token, "itemprototype.get", {"discoveryids": [ruleid], "output": ["itemid", "key_"]})
    }
    base = "1.3.6.1.2.1.16.3.1.1"
    tag = [{"tag": "rmon-group", "value": "alarm"}]
    proto_defs = [
        {"name": "RMON Alarm [{#SNMPINDEX}]: Interval (s)", "key_": "rmon.alarm.interval[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "units": "s", "preprocessing": pp_static_uint(f"{base}.2.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Variable OID", "key_": "rmon.alarm.variable[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 4, "trends": "0", "preprocessing": pp_static_text(f"{base}.3.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Sample Type", "key_": "rmon.alarm.sample_type[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "valuemapid": vms["RMON AlarmSampleType"], "preprocessing": pp_static_uint(f"{base}.4.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Value", "key_": "rmon.alarm.value[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "preprocessing": pp_walk_val(f"{base}.5.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Rising Threshold", "key_": "rmon.alarm.rising_threshold[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "preprocessing": pp_walk_val(f"{base}.7.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Falling Threshold", "key_": "rmon.alarm.falling_threshold[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "preprocessing": pp_walk_val(f"{base}.8.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Alarm [{#SNMPINDEX}]: Status", "key_": "rmon.alarm.status[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint(f"{base}.12.{{#SNMPINDEX}}"), "tags": tag},
    ]
    for d in proto_defs:
        ensure_item_proto(token, tid, ruleid, existing, d)

    existing_trigs = {
        t["description"]
        for t in zbx(token, "triggerprototype.get", {"discoveryids": [ruleid], "output": ["description"]})
    }
    ensure_trigger_proto(
        token, existing_trigs,
        "RMON Alarm [{#SNMPINDEX}] ({#ALARM_VARIABLE}): Rising threshold exceeded",
        (
            f"last(/{TEMPLATE_HOST}/rmon.alarm.value[{{#SNMPINDEX}}])>="
            f"last(/{TEMPLATE_HOST}/rmon.alarm.rising_threshold[{{#SNMPINDEX}}])"
        ),
        4,
        "Seuil haut RMON alarmRisingThreshold atteint ou depasse.",
    )


def build_hosts_lld(token: str, tid: str, master_id: str, vms: dict[str, str]) -> None:
    # hostControlTable
    ctrl_id = ensure_lld_rule(
        token, tid,
        "rmon.host_control.discovery",
        "RMON Hosts Control Discovery (hostControlTable)",
        master_id,
        [("{#RMON_DATASOURCE}", "1.3.6.1.2.1.16.4.1.1.2")],
    )
    existing_c = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [ctrl_id], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "hosts"}]
    for d in [
        {"name": "RMON HostControl [{#SNMPINDEX}]: DataSource", "key_": "rmon.hostctrl.datasource[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 4, "trends": "0", "preprocessing": pp_static_text("1.3.6.1.2.1.16.4.1.1.2.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON HostControl [{#SNMPINDEX}]: Table Size", "key_": "rmon.hostctrl.table_size[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "preprocessing": pp_walk_val("1.3.6.1.2.1.16.4.1.1.3.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON HostControl [{#SNMPINDEX}]: Status", "key_": "rmon.hostctrl.status[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.4.1.1.6.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, ctrl_id, existing_c, d)

    # hostTable
    host_id = ensure_lld_rule(
        token, tid,
        "rmon.host.discovery",
        "RMON Hosts Discovery (hostTable)",
        master_id,
        [("{#HOST_MAC}", "1.3.6.1.2.1.16.4.2.1.1")],
        lifetime="1d",
    )
    existing_h = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [host_id], "output": ["itemid", "key_"]})}
    hb = "1.3.6.1.2.1.16.4.2.1"
    for d in [
        {"name": "RMON Host [{#SNMPINDEX}] ({#HOST_MAC}): In (pps)", "key_": "rmon.host.in_pkts[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{hb}.4.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Host [{#SNMPINDEX}] ({#HOST_MAC}): Out (pps)", "key_": "rmon.host.out_pkts[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{hb}.5.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Host [{#SNMPINDEX}] ({#HOST_MAC}): In (bps)", "key_": "rmon.host.in_bps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "bps", "preprocessing": pp_rate_bps(f"{hb}.6.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Host [{#SNMPINDEX}] ({#HOST_MAC}): Out (bps)", "key_": "rmon.host.out_bps[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "bps", "preprocessing": pp_rate_bps(f"{hb}.7.{{#SNMPINDEX}}"), "tags": tag},
        {"name": "RMON Host [{#SNMPINDEX}] ({#HOST_MAC}): Out Errors (pps)", "key_": "rmon.host.out_errors[{#SNMPINDEX}]", "type": 18, "master_itemid": master_id, "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps(f"{hb}.8.{{#SNMPINDEX}}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, host_id, existing_h, d)


def build_remaining_llds(token: str, tid: str, masters: dict[str, str], vms: dict[str, str]) -> None:
    # 5. hostTopN
    topn_ctrl = ensure_lld_rule(token, tid, "rmon.hosttopn_control.discovery", "RMON HostTopN Control Discovery", masters["rmon.hosttopn.walk"], [("{#RMON_OWNER}", "1.3.6.1.2.1.16.5.1.1.9")])
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [topn_ctrl], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "hostTopN"}]
    for d in [
        {"name": "RMON TopN Control [{#SNMPINDEX}]: Duration (s)", "key_": "rmon.topnctrl.duration[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.hosttopn.walk"], "value_type": 3, "units": "s", "preprocessing": pp_static_uint("1.3.6.1.2.1.16.5.1.1.5.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON TopN Control [{#SNMPINDEX}]: Granted Size", "key_": "rmon.topnctrl.granted_size[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.hosttopn.walk"], "value_type": 3, "preprocessing": pp_static_uint("1.3.6.1.2.1.16.5.1.1.7.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON TopN Control [{#SNMPINDEX}]: Status", "key_": "rmon.topnctrl.status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.hosttopn.walk"], "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.5.1.1.10.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, topn_ctrl, ex, d)

    topn_tbl = ensure_lld_rule(token, tid, "rmon.hosttopn.discovery", "RMON HostTopN Report Discovery", masters["rmon.hosttopn.walk"], [("{#HOST_MAC}", "1.3.6.1.2.1.16.5.2.1.3")], lifetime="1d")
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [topn_tbl], "output": ["itemid", "key_"]})}
    for d in [
        {"name": "RMON TopN [{#SNMPINDEX}]: Address", "key_": "rmon.topn.address[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.hosttopn.walk"], "value_type": 4, "trends": "0", "preprocessing": pp_walk_val("1.3.6.1.2.1.16.5.2.1.3.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON TopN [{#SNMPINDEX}]: Rate", "key_": "rmon.topn.rate[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.hosttopn.walk"], "value_type": 0, "preprocessing": pp_walk_val("1.3.6.1.2.1.16.5.2.1.4.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, topn_tbl, ex, d)

    # 6. matrixControl
    mat = ensure_lld_rule(token, tid, "rmon.matrix_control.discovery", "RMON Matrix Control Discovery", masters["rmon.matrix.walk"], [("{#RMON_DATASOURCE}", "1.3.6.1.2.1.16.6.1.1.2")])
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [mat], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "matrix"}]
    for d in [
        {"name": "RMON MatrixControl [{#SNMPINDEX}]: Table Size", "key_": "rmon.matrix.table_size[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.matrix.walk"], "value_type": 3, "preprocessing": pp_walk_val("1.3.6.1.2.1.16.6.1.1.3.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON MatrixControl [{#SNMPINDEX}]: Status", "key_": "rmon.matrix.status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.matrix.walk"], "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.6.1.1.6.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, mat, ex, d)

    # 7. filter / channel
    flt = ensure_lld_rule(token, tid, "rmon.channel.discovery", "RMON Filter Channel Discovery", masters["rmon.filter.walk"], [("{#CHANNEL_DESC}", "1.3.6.1.2.1.16.7.2.1.10")])
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [flt], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "filter"}]
    for d in [
        {"name": "RMON Channel [{#SNMPINDEX}]: Matches (pps)", "key_": "rmon.channel.matches[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.filter.walk"], "value_type": 0, "units": "pps", "preprocessing": pp_rate_pps("1.3.6.1.2.1.16.7.2.1.9.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Channel [{#SNMPINDEX}]: DataControl", "key_": "rmon.channel.data_control[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.filter.walk"], "value_type": 3, "valuemapid": vms["RMON ChannelDataControl"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.7.2.1.4.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Channel [{#SNMPINDEX}]: Status", "key_": "rmon.channel.status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.filter.walk"], "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.7.2.1.12.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, flt, ex, d)

    # 8. capture / bufferControl
    cap = ensure_lld_rule(token, tid, "rmon.capture_buffer.discovery", "RMON Capture Buffer Discovery", masters["rmon.capture.walk"], [("{#RMON_OWNER}", "1.3.6.1.2.1.16.8.1.1.12")])
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [cap], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "capture"}]
    for d in [
        {"name": "RMON Capture [{#SNMPINDEX}]: Full Status", "key_": "rmon.capture.full_status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.capture.walk"], "value_type": 3, "valuemapid": vms["RMON BufferFullStatus"], "preprocessing": pp_walk_val("1.3.6.1.2.1.16.8.1.1.3.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Capture [{#SNMPINDEX}]: Captured Packets", "key_": "rmon.capture.packets[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.capture.walk"], "value_type": 3, "preprocessing": pp_walk_val("1.3.6.1.2.1.16.8.1.1.10.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Capture [{#SNMPINDEX}]: Status", "key_": "rmon.capture.status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.capture.walk"], "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.8.1.1.13.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, cap, ex, d)

    # 9. event
    evt = ensure_lld_rule(token, tid, "rmon.event.discovery", "RMON Event Discovery (eventTable)", masters["rmon.event.walk"], [("{#EVENT_DESC}", "1.3.6.1.2.1.16.9.1.1.2"), ("{#RMON_OWNER}", "1.3.6.1.2.1.16.9.1.1.6")])
    ex = {p["key_"]: p["itemid"] for p in zbx(token, "itemprototype.get", {"discoveryids": [evt], "output": ["itemid", "key_"]})}
    tag = [{"tag": "rmon-group", "value": "event"}]
    for d in [
        {"name": "RMON Event [{#SNMPINDEX}]: Description", "key_": "rmon.event.description[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.event.walk"], "value_type": 4, "trends": "0", "preprocessing": pp_static_text("1.3.6.1.2.1.16.9.1.1.2.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Event [{#SNMPINDEX}]: Type", "key_": "rmon.event.type[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.event.walk"], "value_type": 3, "valuemapid": vms["RMON EventType"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.9.1.1.3.{#SNMPINDEX}"), "tags": tag},
        {"name": "RMON Event [{#SNMPINDEX}]: Last Time Sent", "key_": "rmon.event.last_sent[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.event.walk"], "value_type": 3, "units": "uptime", "preprocessing": pp_walk_val("1.3.6.1.2.1.16.9.1.1.5.{#SNMPINDEX}") + [{"type": "1", "params": "0.01", "error_handler": "0", "error_handler_params": ""}], "tags": tag},
        {"name": "RMON Event [{#SNMPINDEX}]: Status", "key_": "rmon.event.status[{#SNMPINDEX}]", "type": 18, "master_itemid": masters["rmon.event.walk"], "value_type": 3, "valuemapid": vms["RMON EntryStatus"], "preprocessing": pp_static_uint("1.3.6.1.2.1.16.9.1.1.7.{#SNMPINDEX}"), "tags": tag},
    ]:
        ensure_item_proto(token, tid, evt, ex, d)


def link_hosts(token: str, tid: str, hostids: list[str]) -> None:
    for hid in hostids:
        hosts = zbx(token, "host.get", {"hostids": [hid], "selectParentTemplates": ["templateid"]})
        if not hosts:
            raise RuntimeError(f"Hostid {hid} introuvable")
        current = [t["templateid"] for t in hosts[0]["parentTemplates"]]
        if tid in current:
            print(f"Hote {hid} ({hosts[0]['host']}) deja lie a {tid}.")
            continue
        merged = [{"templateid": t} for t in current + [tid]]
        zbx(token, "host.update", {"hostid": hid, "templates": merged})
        print(f"Hote {hid} ({hosts[0]['host']}) lie au template {tid}.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--link-hostid", action="append", default=[], help="HostID a lier au template RMON-MIB by SNMP")
    args = ap.parse_args()

    token = get_token()
    tid = ensure_template(token)
    vms = ensure_valuemaps(token, tid)
    masters = ensure_master_items(token, tid)
    build_statistics_lld(token, tid, masters["rmon.stats.walk"], vms)
    build_history_lld(token, tid, masters["rmon.history.walk"], vms)
    build_alarm_lld(token, tid, masters["rmon.alarm.walk"], vms)
    build_hosts_lld(token, tid, masters["rmon.hosts.walk"], vms)
    build_remaining_llds(token, tid, masters, vms)

    if args.link_hostid:
        link_hosts(token, tid, args.link_hostid)

    print(f"Termine. templateid={tid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
