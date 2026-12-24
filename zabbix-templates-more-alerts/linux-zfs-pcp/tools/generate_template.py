#!/usr/bin/env python3
"""Build the extended alerts version of the ZFS PCP template from the standard one (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

VERSION = "7.0-1"
FILES = ["template_linux_zfs_pcp_agent2.yaml"]
FAST, SLOW, EXTRA = "pcp.fetch[zfs-fast]", "pcp.fetch[zfs-slow]", "pcp.fetch[zfs-extra]"
PMCD_OK, FETCH_MS = "pcp.collector.pmcd.ok", "pcp.collector.fetch_ms"
SLOW_OK, FAST_COUNT, SLOW_COUNT = "pcp.collector.slow.ok", "pcp.collector.fast.metrics", "pcp.collector.slow.metrics"
EXTRA_OK, PID, SEQ = "pcp.collector.extra.ok", "pcp.pmcd.pid", "pcp.pmcd.seqnum"
AVAILABLE, HIT, RETRANS = "pcp.mem.available_pct", "pcp.zfs.arc.demand_hit_pct", "pcp.network.tcp.retrans_pct"
SMART_RULE = "pcp.discovery[smart.attributes.temperature_celsius.raw]"
PMDA_RULE, DISK_RULE, IF_RULE = "pcp.pmda.list", "pcp.discovery[disk.dev.total]", "pcp.discovery[network.interface.in.bytes]"
I = "[{#PCP.INST}]"
TEMP, HEALTH = f"pcp.smart.attributes.temperature_celsius.raw{I}", f"pcp.smart.health{I}"
AWAIT, RATIO = f"pcp.disk.await_ms{I}", f"pcp.disk.await_ratio{I}"
IF_ERRORS, IF_DROPS, IF_UTIL = f"pcp.net.if.errors{I}", f"pcp.net.if.drops{I}", f"pcp.net.if.util{I}"

MACROS = [
    ("INTERVAL.EXTRA", "30s", "Polling interval of the profile used only by the added alerts."),
    ("NODATA.SLOW", "3m", "Time without any slow or extra data before the alert."),
    ("FAST.VALUES.MIN", "94", "Average threshold for the share of the expected fast values received, in %."),
    ("FETCH.SLOW.MS", "1000", "A fast reading that takes longer than this, in ms, means that pmcd was blocked."),
    ("FETCH.SLOW.COUNT", "5", "Warning threshold for the number of blocked readings within 10 minutes."),
    ("PARTIAL.MAX", "2", "Number of metrics that may be missing, compared with the last 24 hours, before the alert."),
    ("RESTARTS.MAX", "3", "Average threshold for the number of restarts of pmcd, or of its modules, within 1 hour."),
    ("PMDA.ESSENTIAL.MATCHES", "^(linux|pmcd|smart|zfs)$", "Modules whose failure is High instead of Warning."),
    ("DISK.MATCHES", "^(sd[a-z]+|nvme[0-9]+n[0-9]+)$", "Disks to watch."),
    ("DISK.OPS.MIN", "2", "Operations per second under which the latency of a disk is not calculated."),
    ("DISK.RATIO.MAX", "3", "Average threshold for the latency of a disk divided by the median of the similar disks. Accepts the disk name as context."),
    ("DISK.RATIO.AWAIT.MIN", "20", "Latency, in ms, under which a disk is never called slower than the others."),
    ("DISK.AWAIT.MAX.WARN", "100", "Warning threshold for the latency of a disk, in ms. Accepts the disk name as context."),
    ("ARC.OPS.MIN", "100", "Requests per second under which the hit ratio of the ZFS cache is not calculated."),
    ("ARC.HIT.MIN.WARN", "70", "Warning threshold for the hit ratio of the ZFS cache over 1 hour, in %."),
    ("ARC.HIT.USUAL", "90", "The alert on the cache needs at least this ratio over the 24 hours before, in %."),
    ("BLOCKED.MAX", "10", "Average threshold for the number of tasks blocked on disk or network, averaged over 15 minutes."),
    ("WRITEBACK.MAX", "1M", "Warning threshold for the data being written that never falls under this size for 10 minutes."),
    ("MEM.AVAILABLE.MIN", "5", "Average threshold for the available memory, in %."),
    ("ALLOCSTALL.MAX", "10", "Warning threshold for the direct memory reclaims per second, over 10 minutes."),
    ("SLAB.MAX.WARN", "25", "Warning threshold for the memory of the kernel itself, in % of the RAM, for 1 hour."),
    ("RPC.ERRORS.MAX", "0.1", "Warning threshold for the refused RPC requests per second, over 5 minutes."),
    ("NFS.STALE.MAX", "1", "Warning threshold for the stale NFS file handles per second, over 10 minutes."),
    ("TCP.OUT.MIN", "100", "Segments sent per second under which the share of retransmissions is not calculated."),
    ("TCP.RETRANS.MAX", "5", "Warning threshold for the retransmitted TCP segments, in % over 10 minutes."),
    ("IF.NOT_MATCHES", "^(lo|(docker|br-|veth|virbr|tap|fw|bonding_masters).*)$", "Network interfaces to ignore."),
    ("IF.ERRORS.MAX", "0.1", "Warning threshold for the network errors per second, over 10 minutes. Accepts the interface name as context."),
    ("IF.DROPS.MAX", "10", "Warning threshold for the dropped packets per second, over 10 minutes. Accepts the interface name as context."),
    ("IF.UTIL.MAX", "90", "Warning threshold for the utilization of a network interface, in % over 15 minutes. Accepts the interface name as context."),
    ("SMART.TEMP.MAX.CRIT", "60", "High threshold for the temperature of a disk, in °C."),
    ("SMART.NODATA", "15m", "Time without SMART values of a disk, read within the last day, before the alert."),
]


def m(name: str, context: str = "") -> str:
    return "{$PCPZFS." + name + (f':"{context}"' if context else "") + "}"


NUMBERS = "var m = JSON.parse(value).metrics;\nfunction n(k) {\n    if (typeof m[k] !== 'number') { throw k + ' is missing'; }\n    return m[k];\n}\n"
JS_COUNT = "var d = JSON.parse(value);\nif (d.pmcd_ok !== 1) { throw 'pmcd did not answer'; }\nreturn Object.keys(d.metrics).length;"
JS_AVAILABLE = NUMBERS + "return Math.round(n('mem.util.available') / 1024 / n('hinv.physmem') * 10000) / 100;"  # KiB and MiB
JS_HIT = NUMBERS + """var hits = n('zfs.arc.demand.data_hits') + n('zfs.arc.demand.metadata_hits');
var all = hits + n('zfs.arc.demand.data_misses') + n('zfs.arc.demand.metadata_misses');
if (all < Number('{$PCPZFS.ARC.OPS.MIN}')) { throw 'too few requests'; }
return Math.round(hits / all * 10000) / 100;"""
JS_RETRANS = NUMBERS + """if (n('network.tcp.outsegs') < Number('{$PCPZFS.TCP.OUT.MIN}')) { throw 'too few segments'; }
return Math.round(n('network.tcp.retranssegs') / n('network.tcp.outsegs') * 10000) / 100;"""
JS_LATENCY = """var m = JSON.parse(value).metrics, ops = m['disk.dev.total'] || {}, busy = m['disk.dev.total_rawactive'] || {};
var disk = '{#PCP.INST}', least = Number('{$PCPZFS.DISK.OPS.MIN}');
function latency(d) {
    return ops[d] > 0 && ops[d] >= least && typeof busy[d] === 'number' ? busy[d] / ops[d] : -1;
}
var mine = latency(disk);
if (mine < 0) { throw 'too few operations'; }
"""
JS_AWAIT = JS_LATENCY + "return Math.round(mine * 100) / 100;"
# Only disks of the same kind (sd or nvme) are compared, and only when at least two others are working.
JS_RATIO = JS_LATENCY + """var others = [];
Object.keys(ops).forEach(function (d) {
    if (d !== disk && d.slice(0, 2) === disk.slice(0, 2) && latency(d) >= 0) { others.push(latency(d)); }
});
if (others.length < 2) { throw 'no disk to compare with'; }
others.sort(function (a, b) { return a - b; });
var half = Math.floor(others.length / 2);
var median = others.length % 2 ? others[half] : (others[half - 1] + others[half]) / 2;
return Math.round(mine / Math.max(median, 0.1) * 100) / 100;"""
JS_IF = """var m = JSON.parse(value).metrics;
function n(k) {
    if (!m[k] || typeof m[k]['{#PCP.INST}'] !== 'number') { throw k + ' is missing'; }
    return m[k]['{#PCP.INST}'];
}
"""
JS_IF_ERRORS = JS_IF + "return n('network.interface.in.errors') + n('network.interface.out.errors');"
JS_IF_DROPS = JS_IF + "return n('network.interface.in.drops') + n('network.interface.out.drops');"
JS_IF_UTIL = JS_IF + """var speed = n('network.interface.speed') * 1048576;
if (speed <= 0) { throw 'unknown speed'; }
return Math.round(Math.max(n('network.interface.in.bytes'), n('network.interface.out.bytes')) / speed * 10000) / 100;"""


def path(p: str, discard: bool = True) -> list[dict]:
    return [{"type": "JSONPATH", "parameters": [p]} | ({"error_handler": "DISCARD_VALUE"} if discard else {})]


def heartbeat(delay: str) -> list[dict]:
    return [{"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": [delay]}]


def build(filename: str) -> dict:
    x = extend.Extended("linux-zfs-pcp", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it. It needs the profile zfs-extra.metrics."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    r = x.ref
    rules = {d["key"]: d for d in x.tpl["discovery_rules"]}
    last1 = "{ITEM.LASTVALUE1}"
    master = {i["key"]: (i.get("master_item") or {}).get("key", "") for i in x.tpl["items"]}
    master |= {i["key"]: i["master_item"]["key"] for d in rules.values() for i in d["item_prototypes"]}

    def keys_of(text: str) -> set[str]:
        return set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", text))

    def item(rule: str, key: str, name: str, source: str, steps: list[dict], text: str, component: str, **extra) -> str:
        node = {"uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0", "history": m("HISTORY.SLOW"),
                "trends": m("TRENDS"), "value_type": "FLOAT", "description": text, "master_item": {"key": source}, "preprocessing": steps,
                "tags": [{"tag": "component", "value": component}, {"tag": "collector", "value": "pcp"}]} | extra
        (rules[rule]["item_prototypes"] if rule else x.tpl["items"]).append(node)
        master[key] = source
        return r(key)

    def alert(rule: str, name: str, expression: str, priority: str, text: str, last: str, *, depends: tuple[dict, ...] = (), **kw) -> dict:
        keys = keys_of(expression + kw.get("recovery", ""))
        # A silent collector is one problem: every alert waits for the alerts about its own source.
        if "nodata(" not in expression:
            sources = {master[k] for k in keys}
            depends = (*depends, *(t for source in sorted(sources) for t in silent[source]))
        t = x.trigger(name, expression, priority, text, opdata=last, depends=depends, **kw)
        home, kind = (rules[rule] if rule else x.export), "trigger_prototypes" if rule else "triggers"
        if len(keys) == 1:
            pool = home["item_prototypes"] if rule else x.tpl["items"]
            home = next((i for i in pool if i["key"] in keys), home)
        home.setdefault(kind, []).append(t)
        return t

    silent = {FAST: [x.trigger_named("PCP collector cannot reach pmcd"), x.trigger_named("PCP fast collector: no data received")], SLOW: [], EXTRA: []}
    ok, fetch = r(PMCD_OK), r(FETCH_MS)

    # --- The collector itself
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{EXTRA}"), "name": "PCP: Get extra metrics snapshot", "type": "ZABBIX_PASSIVE", "key": EXTRA, "delay": m("INTERVAL.EXTRA"),
        "history": "0", "trends": "0", "value_type": "TEXT",
        "description": "Master item polling zabbix-agent2-plugin-pcp (profile zfs-extra), read only by the added alerts.",
        "tags": [{"tag": "component", "value": "raw"}, {"tag": "collector", "value": "pcp"}]})
    slow_ok = item("", SLOW_OK, "PCP: Slow collector status", SLOW, path("$.pmcd_ok", False), "1 when the slow profile was read, 0 otherwise.", "collector", value_type="UNSIGNED")
    extra_ok = item("", EXTRA_OK, "PCP: Extra collector status", EXTRA, path("$.pmcd_ok", False), "1 when the extra profile was read, 0 otherwise, for example when its file is not installed.", "collector", value_type="UNSIGNED")
    fast_n = item("", FAST_COUNT, "PCP: Number of fast metrics received", FAST, extend.script(JS_COUNT) + heartbeat("5m"), "Metrics present in the last fast reading.", "collector", value_type="UNSIGNED")
    slow_n = item("", SLOW_COUNT, "PCP: Number of slow metrics received", SLOW, extend.script(JS_COUNT) + heartbeat("5m"), "Metrics present in the last slow reading.", "collector", value_type="UNSIGNED")
    pid = item("", PID, "PCP: pmcd process ID", EXTRA, path("$.metrics['pmcd.pid']"), "Changes each time pmcd starts.", "collector", value_type="UNSIGNED", trends="0")
    seq = item("", SEQ, "PCP: pmcd configuration sequence number", EXTRA, path("$.metrics['pmcd.seqnum']"), "pmcd adds 1 each time it starts one of its modules.", "collector", value_type="UNSIGNED", trends="0")

    # When fast data stops too, the standard alert says it all: one problem, not three.
    for label, source, status, sees in (("Slow", SLOW, slow_ok, "SMART, memory and the state of the modules"), ("Extra", EXTRA, extra_ok, "Disks, network, cache and restarts")):
        silent[source] = [alert("", f"PCP: {label} collector: no data received", f"nodata({status},{m('NODATA.SLOW')})=1 and nodata({ok},{m('NODATA.FAST')})=0", "AVERAGE",
                                f"{sees} are not watched any more, although fast data still arrives. One module answers too late: Zabbix gives up after its agent timeout (3s by default). Find the module with the most CPU time (ps -eo time,args | grep pmda), then restart pmcd.",
                                f"Last status: {last1}")]
    share = [f"count({ok},{w})*{m('INTERVAL.FAST')}/300*100" for w in ("5m", "5m:now-5m", "5m:now-10m")]
    alert("", f"PCP: Fast data has holes (<{m('FAST.VALUES.MIN')}% of the values for 15m)",
          " and ".join(f"{s}<{m('FAST.VALUES.MIN')} and {s}>0" for s in share), "AVERAGE",
          "Values are lost again and again although the collector answers, so no other alert sees it. pmcd serves one request at a time: while it waits for a slow module, for up to 5s, everybody waits, and Zabbix gives up after 3s. Losses at the same second of each minute point to pmlogger, which reads more modules than Zabbix (network.persocket every 60s by default). Find the module with the most CPU time (ps -eo time,args | grep pmda), restart pmcd to recover, then remove that module or its lines from the pmlogger configuration.",
          "Last status: {ITEM.LASTVALUE1}", scope="performance", recovery=f"count({ok},10m)*{m('INTERVAL.FAST')}/600*100>=97")
    alert("", f"PCP: pmcd is blocked again and again (>={m('FETCH.SLOW.COUNT')} readings over {m('FETCH.SLOW.MS')}ms in 10m)",
          f'count({fetch},10m,"ge","{m("FETCH.SLOW.MS")}")>={m("FETCH.SLOW.COUNT")}', "WARNING",
          "One module of pmcd answers more and more slowly. Nothing is lost yet: values disappear once it takes more than the 3s timeout of Zabbix. Look for the module with the most CPU time (ps -eo time,args | grep pmda), and restart pmcd before that.",
          f"Last reading: {last1}", scope="performance", recovery=f'count({fetch},10m,"ge","{m("FETCH.SLOW.MS")}")=0')
    frozen = r("pcp.kernel.all.pswitch")
    alert("", "PCP: Kernel counters are frozen", f"max({frozen},5m)=0", "AVERAGE",
          "A running system always switches between tasks. pmcd answers, but the values of its linux module no longer move: every graph and alert of this template reads old data. Restart pmcd and look at /var/log/pcp/pmcd/linux.log.",
          f"Context switches: {last1}")
    partial = {}
    for label, count in (("Fast", fast_n), ("Slow", slow_n)):
        partial[label] = alert("", f"PCP: {label} data is partial (metrics are missing)", f"max({count},10m)<max({count},1d)-{m('PARTIAL.MAX')}", "AVERAGE",
                               "pmcd answers, but a module that worked within the last 24 hours gives nothing any more. See which one with 'pcp' and 'pminfo -f pmcd.agent.status' on the host. If a module was removed on purpose, the problem closes by itself within 24 hours.",
                               f"Metrics now: {last1}", manual_close=True)
    changes = f"changecount({pid},1h)"
    loop = alert("", f"PCP: pmcd keeps restarting (>={m('RESTARTS.MAX')} times in 1h)", f"{changes}>={m('RESTARTS.MAX')}", "AVERAGE",
                 "Each restart leaves a hole in the data and resets the counters. Read /var/log/pcp/pmcd/pmcd.log and pmcd.log.prev, and 'systemctl status pmcd'.", f"PID: {last1}")
    alert("", "PCP: pmcd has been restarted", f"changecount({pid},10m)>0 and {changes}<{m('RESTARTS.MAX')}", "INFO",
          "Normal after an update or a restart that you started. Closes by itself within 10 minutes.", f"PID: {last1}", scope="notice", manual_close=True, depends=(loop,))
    starts = f"(last({seq})-min({seq},1h))"
    mods = alert("", f"PCP: Modules of pmcd keep restarting (>={m('RESTARTS.MAX')} times in 1h)", f"{changes}=0 and {starts}>={m('RESTARTS.MAX')}", "AVERAGE",
                 "pmcd stops a module that takes more than 5s to answer and starts it again, too fast for the state of the modules to show it. Find it in /var/log/pcp/pmcd/pmcd.log (CleanupAgent), then fix or remove it.",
                 "Sequence number: {ITEM.LASTVALUE2}")
    alert("", "PCP: A module of pmcd has been restarted", f"{changes}=0 and last({seq})>min({seq},10m) and {starts}<{m('RESTARTS.MAX')}", "WARNING",
          "pmcd itself did not restart. Either an administrator did it, or the module crashed or took more than 5s to answer. Look for CleanupAgent in /var/log/pcp/pmcd/pmcd.log. Closes by itself within 10 minutes.",
          "Sequence number: {ITEM.LASTVALUE2}", manual_close=True, depends=(mods,))
    alert("", "PCP: Extra profile cannot be read", f"max({extra_ok},10m)=0 and min({ok},1m)=1", "INFO",
          "The added alerts about disks, network, cache, memory and restarts do not work. Install files/zfs-extra.metrics in /etc/zabbix/pcp-profiles/ with mode 0644; no restart is needed.",
          f"Status: {last1}", scope="notice")
    rules[PMDA_RULE]["overrides"] = [{
        "name": "Essential modules", "step": "1", "filter": {"conditions": [{"macro": "{#PMDA.NAME}", "value": m("PMDA.ESSENTIAL.MATCHES"), "formulaid": "A"}]},
        "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": "is not healthy", "severity": "HIGH"}]}]

    # --- Memory, tasks, writes
    available = item("", AVAILABLE, "PCP (30s): Available memory", EXTRA, extend.script(JS_AVAILABLE), "Memory that programs can still get without swapping. Most of the ZFS cache is not counted in it.", "memory", units="%")
    low = alert("", f"PCP: Memory is almost exhausted (<{m('MEM.AVAILABLE.MIN')}% available for 5m)", f"max({available},5m)<{m('MEM.AVAILABLE.MIN')}", "AVERAGE",
                "The kernel is about to kill a process. Find what grows (ps aux --sort=-rss), and check zfs_arc_max if the ZFS cache does not give memory back fast enough.",
                f"Available: {last1}", scope="performance", recovery=f"min({available},5m)>{m('MEM.AVAILABLE.MIN')}+2")
    stall = r("pcp.mem.vmstat.allocstall_normal")
    alert("", f"PCP: Programs wait for memory (>{m('ALLOCSTALL.MAX')} direct reclaims/s for 10m)", f"avg({stall},10m)>{m('ALLOCSTALL.MAX')}", "WARNING",
          "Programs must free memory themselves before they get any: everything slows down. Often a large copy, or a ZFS cache that is too large for this server.",
          f"Now: {last1}", scope="performance", recovery=f"avg({stall},10m)<{m('ALLOCSTALL.MAX')}/2", depends=(low,))
    slab = r("pcp.linux.pcp.mem.slab_pct")
    alert("", f"PCP: The kernel itself uses too much memory (>{m('SLAB.MAX.WARN')}% for 1h)", f"min({slab},1h)>{m('SLAB.MAX.WARN')}", "WARNING",
          "Memory that no process shows: a leak in a kernel module, or millions of cached files. See the largest caches with slabtop -s c.", f"Slab: {last1}", scope="capacity")
    blocked = r("pcp.kernel.all.blocked")
    alert("", f"PCP: Many tasks are stuck waiting for storage (>{m('BLOCKED.MAX')} for 15m)", f"avg({blocked},15m)>{m('BLOCKED.MAX')}", "AVERAGE",
          "These tasks cannot even be killed. A dying disk, a suspended pool or a lost network share is the usual cause. List them with ps -eo state,pid,wchan,args | grep ^D, then read dmesg and zpool status.",
          f"Blocked: {last1}", scope="performance", recovery=f"avg({blocked},5m)<{m('BLOCKED.MAX')}/2")
    writeback = r("pcp.linux.pcp.mem.writeback_bytes")
    alert("", f"PCP: Writes do not reach the disk (>{m('WRITEBACK.MAX')} waiting for 10m)", f"min({writeback},10m)>{m('WRITEBACK.MAX')}", "WARNING",
          "Data of the system disk or of a network share stays in memory and would be lost by a power cut. Look at the latency of the disks and at dmesg. ZFS writes are not counted here.",
          f"Waiting: {last1}", scope="performance")

    # --- ZFS cache, NFS, TCP
    hit = item("", HIT, "PCP ZFS (30s): ARC demand hit ratio", EXTRA, extend.script(JS_HIT), "Share of the requests of programs served from memory, data and metadata. No value when there are few requests.", "zfs", units="%")
    alert("", f"PCP ZFS: Cache efficiency has collapsed (<{m('ARC.HIT.MIN.WARN')}% for 1h)",
          f"count({hit},1h)>=60 and avg({hit},1h)<{m('ARC.HIT.MIN.WARN')} and avg({hit},1d:now-1h)>{m('ARC.HIT.USUAL')}", "WARNING",
          "Requests that memory served the day before now go to the disks. Either the cache was forced to shrink (memory taken by a program), or a new job reads everything (backup, indexing, scan). Closes by itself once this becomes the usual ratio.",
          f"Hit ratio: {last1}", scope="performance", recovery=f"avg({hit},1h)>{m('ARC.HIT.MIN.WARN')}+5 or avg({hit},1d:now-1h)<={m('ARC.HIT.USUAL')}")
    errors, stale = r("pcp.rpc.server.rpcerr"), r("pcp.rpc.server.fh_stale")
    alert("", f"PCP NFS: Requests are refused (>{m('RPC.ERRORS.MAX')}/s for 5m)", f"avg({errors},5m)>{m('RPC.ERRORS.MAX')}", "WARNING",
          "A client sends requests that this server rejects: address missing from /etc/exports, wrong authentication, or a scan of the network. The bad client, bad auth and bad format items tell which one.", f"Refused: {last1}")
    alert("", f"PCP NFS: Clients use files that no longer exist (>{m('NFS.STALE.MAX')}/s for 10m)", f"avg({stale},10m)>{m('NFS.STALE.MAX')}", "WARNING",
          "Stale file handles: a shared dataset was unmounted, replaced or rolled back while clients used it. Their programs get errors until the share is mounted again on each client.", f"Now: {last1}")
    retrans = item("", RETRANS, "PCP (30s): TCP segments retransmitted", EXTRA, extend.script(JS_RETRANS), "Share of the sent segments that had to be sent again. No value when there is little traffic.", "network", units="%")
    alert("", f"PCP: The network loses packets (>{m('TCP.RETRANS.MAX')}% sent again over 10m)", f"count({retrans},10m)>=10 and avg({retrans},10m)>{m('TCP.RETRANS.MAX')}", "WARNING",
          "Bad cable or port, saturated link, or wrong MTU somewhere on the way. Look at the errors of the interfaces and of the switch ports. A distant or Wi-Fi client can also cause it: ss -ti shows the connections concerned.",
          f"Sent again: {last1}", scope="performance")

    # --- Disks
    def rule(key: str, name: str, text: str, conditions: list[dict]) -> None:
        rules[key] = {"uuid": x.uid(f"discovery/{key}"), "name": name, "type": "ZABBIX_PASSIVE", "key": key, "delay": m("LLD.INTERVAL"),
                      "filter": {"conditions": conditions}, "lifetime": "7d", "description": text, "item_prototypes": []}
        x.tpl["discovery_rules"].append(rules[key])

    rule(DISK_RULE, "PCP disks discovery", "Discovers the disks seen by the linux module of pmcd.", [{"macro": "{#PCP.INST}", "value": m("DISK.MATCHES"), "formulaid": "A"}])
    disk_tag = {"tags": [{"tag": "component", "value": "disk"}, {"tag": "disk", "value": "{#PCP.INST}"}]}
    wait = item(DISK_RULE, AWAIT, "PCP Disk (30s): Latency ({#PCP.INST})", EXTRA, extend.script(JS_AWAIT), "Average time of a request, waiting included. No value when the disk is almost idle.", "disk", units="ms", **disk_tag)
    ratio = item(DISK_RULE, RATIO, "PCP Disk (30s): Latency compared with the other disks ({#PCP.INST})", EXTRA, extend.script(JS_RATIO), "Latency divided by the median of the other disks of the same kind. 1 is normal in a pool. No value with less than two others at work.", "disk", **disk_tag)
    limit = m("DISK.RATIO.MAX", "{#PCP.INST}")
    slower = alert(DISK_RULE, f"PCP Disk: {{#PCP.INST}} is much slower than the others (>{limit} times for 10m)",
                   f"count({ratio},10m)>=8 and min({ratio},10m)>{limit} and min({wait},10m)>{m('DISK.RATIO.AWAIT.MIN')}", "AVERAGE",
                   "In a pool, one slow disk slows down everything, often weeks before SMART or ZFS report an error. Look at dmesg, at smartctl -x (pending sectors, command timeouts) and at the cable, and prepare a replacement disk.",
                   "Times slower: {ITEM.LASTVALUE1}, latency: {ITEM.LASTVALUE3}", scope="performance", recovery=f"max({ratio},5m)<{limit}")
    limit = m("DISK.AWAIT.MAX.WARN", "{#PCP.INST}")
    alert(DISK_RULE, f"PCP Disk: {{#PCP.INST}} answers slowly (>{limit}ms for 15m)", f"count({wait},15m)>=12 and min({wait},15m)>{limit}", "WARNING",
          "When all the disks are concerned, the pool has more work than it can do (copy, scrub, resilver) or the controller has a problem. Raise the limit if this is normal for this server.",
          f"Latency: {last1}", scope="performance", depends=(slower,))

    # --- SMART
    smart = rules[SMART_RULE]
    # By default a lost disk is disabled at once, and the alert about its loss with it.
    smart["enabled_lifetime_type"] = "DISABLE_NEVER"
    smart_tag = {"tags": [{"tag": "component", "value": "smart"}, {"tag": "disk", "value": "{#PCP.INST}"}]}
    health = item(SMART_RULE, HEALTH, "PCP SMART (30s): Health ({#PCP.INST})", EXTRA,
                  path(f"$.metrics['smart.health']['{{#PCP.INST}}']") + [{"type": "NOT_MATCHES_REGEX", "parameters": ["^$"], "error_handler": "DISCARD_VALUE"}] + heartbeat("1h"),
                  "Verdict of the disk on itself: PASSED or OK. Virtual disks give none.", "smart", value_type="CHAR", trends="0", **smart_tag)
    alert(SMART_RULE, "PCP SMART: {#PCP.INST} says that it is failing", f'find({health},,"regexp","^(PASSED|OK)$")=0', "HIGH",
          "The disk itself expects to fail soon. Check the backups, then replace it: zpool replace. smartctl -a gives the attribute that is out of limits.", f"Health: {last1}")
    temp = r(TEMP)
    limit = m("SMART.TEMP.MAX.CRIT")
    hot = alert(SMART_RULE, f"PCP SMART: {{#PCP.INST}} is dangerously hot (>{limit}°C)", f"min({temp},5m)>{limit}", "HIGH",
                "Above this temperature a disk loses years of life and can stop. Check the fans and the air conditioning, and shut the server down if it keeps rising.",
                f"Temperature: {last1}", scope="performance", recovery=f"max({temp},5m)<{limit}-3")
    warm = next(t for i in smart["item_prototypes"] for t in i.get("trigger_prototypes", []) if "High disk temperature" in t["name"])
    warm["dependencies"] = warm.get("dependencies", []) + [extend.dependency(hot)]
    alert(SMART_RULE, "PCP SMART: {#PCP.INST} no longer gives any value", f"nodata({temp},{m('SMART.NODATA')})=1 and count({temp},1d)>0 and nodata({slow_ok},{m('NODATA.SLOW')})=0", "AVERAGE",
          "This disk was read within the last day and is not any more, although pmcd works: dead or unplugged disk, or smartctl that hangs on it. Look at lsblk, dmesg and zpool status. If it was removed on purpose, close the problem by hand; it also closes after 24 hours.",
          f"Last temperature: {last1}", manual_close=True, depends=(partial["Slow"],))

    # --- Network interfaces
    rule(IF_RULE, "PCP network interfaces discovery", "Discovers the network interfaces seen by the linux module of pmcd.",
         [{"macro": "{#PCP.INST}", "value": m("IF.NOT_MATCHES"), "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}])
    if_tag = {"tags": [{"tag": "component", "value": "network"}, {"tag": "interface", "value": "{#PCP.INST}"}]}
    bad = item(IF_RULE, IF_ERRORS, "PCP Network (30s): Errors ({#PCP.INST})", EXTRA, extend.script(JS_IF_ERRORS), "Errors per second, both directions.", "network", units="/s", **if_tag)
    drops = item(IF_RULE, IF_DROPS, "PCP Network (30s): Dropped packets ({#PCP.INST})", EXTRA, extend.script(JS_IF_DROPS), "Dropped packets per second, both directions.", "network", units="/s", **if_tag)
    util = item(IF_RULE, IF_UTIL, "PCP Network (30s): Utilization ({#PCP.INST})", EXTRA, extend.script(JS_IF_UTIL), "Busiest direction, in % of the speed given by the driver. RDMA traffic is not counted.", "network", units="%", **if_tag)
    for value, macro, name, unit, window, text in (
            (bad, "IF.ERRORS.MAX", "has errors", "/s", "10m", "Damaged frames: bad cable, connector, SFP module or port. Replace the cable first, then try another port."),
            (drops, "IF.DROPS.MAX", "drops packets", "/s", "10m", "The system cannot follow, or receives packets that nobody wants. Look at ethtool -S (ring buffer), at the load of the processors and at a broadcast storm."),
            (util, "IF.UTIL.MAX", "is saturated", "%", "15m", "Every client shares what is left. Find the transfer with ss -ti or the traffic graphs, and limit or move it.")):
        limit = m(macro, "{#PCP.INST}")
        alert(IF_RULE, f"PCP Network: {{#PCP.INST}} {name} (>{limit}{unit} for {window})", f"avg({value},{window})>{limit}", "WARNING", text, f"Now: {last1}",
              scope="performance", recovery=f"avg({value},{window})<{limit}*0.8")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
