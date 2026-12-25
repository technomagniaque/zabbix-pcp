#!/usr/bin/env python3
"""Build the extended alerts version of the RMON template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_rmon_snmp.yaml"]
STATS, CONTROL, ENTRIES, RULE = "rmon.ether.stats.get", "rmon.ether.control.get", "rmon.ether.entries", "rmon.ether.discovery"
UPTIME, STORM, ERRORS, ACTIVE = "rmon.system.uptime[sysUpTime.0]", "rmon.ether.storm.ports", "rmon.ether.errors.ports", "rmon.ether.active.ports"
WEEK = "168h:now/h-24h"  # hourly trends of 7 days; the last 24 hours are left out, or a surge would become its own reference
NAME = "{#IFNAME}"

UNUSED = {"ANOMALY.SEASONS": "Not used by the extended alerts version, which always compares with the last 4 weeks.",
          "ANOMALY.STDDEV.MAX": "Not used by the extended alerts version: see {$RMON.ANOMALY.RATIO}."}
MACROS = [
    ("IF.CRITICAL", "0", "Set to 1, with the interface name as context, for each port that always carries traffic (uplink, server, access point). "
     "The alerts about a silent port exist only for these ports."),
    ("IF.SILENT.TIME", "5m", "High threshold for the time without a single packet on an important port. Must hold at least 4 readings."),
    ("IF.USUAL.PCT", "10", "Warning threshold for the traffic of an important port over the last hour, in % of the same hour of the last two weeks."),
    ("UTIL.WARN", "90", "Warning threshold for the load of a link over 15 minutes, in % of its speed. Up to 200 is possible when the device counts both directions."),
    ("ERRORS.PCT.WARN", "0.1", "Average threshold for the damaged frames over 15 minutes, in % of all packets."),
    ("ERRORS.PCT.MIN", "0.1", "Below this number of damaged frames per second, their share of the packets is ignored (idle links)."),
    ("ERRORS.HOUR.MIN", "6", "Warning threshold for the number of damaged frames per hour, when it is reached in each of the last 3 hours."),
    ("ERRORS.PORTS.MIN", "3", "Average threshold for the number of ports with errors at the same time. Must be at least 2."),
    ("STORM.PORTS.MIN", "2", "High threshold for the number of ports above {$RMON.BCAST.PPS.WARN} broadcasts per second at the same time."),
    ("BCAST.PEAK.MIN", "100", "Below this broadcast rate (pps), a rate higher than usual is ignored."),
    ("ANOMALY.CONTROL", "1", "Set to 0, with the interface name as context, to switch off the comparisons with the previous weeks for a port."),
    ("ANOMALY.RATIO", "3", "A rate is abnormal when it is above this number of times the highest of the same hours of the last 4 weeks."),
    ("SMALL.PCT", "80", "Warning threshold for the share of 64 octet frames over 5 minutes, in % of all packets."),
    ("SMALL.PPS.MIN", "100000", "Below this packet rate (pps), a flood of small frames is ignored."),
]


def m(name: str, context: str = "") -> str:
    return "{$RMON." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("rmon", filename)
    rule = next(r for r in x.tpl["discovery_rules"] if r["key"] == RULE)
    r = x.ref

    def standard(name: str) -> dict:
        pool = list(x.triggers()) + rule["trigger_prototypes"]
        for i in rule["item_prototypes"]:
            pool += i.get("trigger_prototypes", [])
        return next(t for t in pool if t["name"] == name)

    def hide(by: dict, *names: str) -> None:
        """A standard alert that says less than a new one waits for it."""
        for name in names:
            t = standard(name)
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    def alert(name: str, event: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        t = x.trigger(name, expression, priority, text, opdata=last, **kw)
        out: dict = {}
        for k, v in t.items():  # event_name comes right after name, as in the standard version
            out[k] = v
            if k == "name":
                out["event_name"] = event
        port = NAME in name
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home, kind = (rule if port else x.export), "trigger_prototypes" if port else "triggers"
        if len(keys) == 1:
            home = next(i for i in (rule["item_prototypes"] if port else x.tpl["items"]) if i["key"] in keys)
        home.setdefault(kind, []).append(out)
        return out

    def add_item(key: str, name: str, text: str, **extra) -> str:
        x.tpl["items"].append({"uuid": x.uid(f"item/{key}"), "name": f"RMON: {name}", "key": key, "history": "7d", "description": text}
                              | extra | {"tags": [{"tag": "component", "value": "network"}, {"tag": "rmon", "value": "status"}]})
        return r(key)

    nodata = standard("RMON: No statistics data")
    entries = r(ENTRIES)

    # --- Four values about the whole device: one small SNMP request, and three computed by the Zabbix server
    uptime = add_item(UPTIME, "Device uptime",
                      "MIB: SNMPv2-MIB sysUpTime\nTime since the SNMP agent of the device started. It proves that the device still answers when the statistics walk does not.",
                      type="SNMP_AGENT", snmp_oid="get[1.3.6.1.2.1.1.3.0]", delay="1m", units="uptime",
                      preprocessing=[{"type": "MULTIPLIER", "parameters": ["0.01"]}])
    rate = "rmon.ether.{}.rate[*]"
    storm = add_item(STORM, "Ports with a high broadcast rate",
                     "Number of ports whose broadcast rate, averaged over 2 minutes, is above {$RMON.BCAST.PPS.WARN}.",
                     type="CALCULATED", delay="30s", params=f'count(avg_foreach(//{rate.format("bcast")},2m),"gt",{m("BCAST.PPS.WARN")})')
    bad = add_item(ERRORS, "Ports with frame errors",
                   "Number of ports whose frame errors, averaged over 5 minutes, are above {$RMON.CRC.WARN}.",
                   type="CALCULATED", delay="1m", params=f'count(avg_foreach(//{rate.format("errors")},5m),"gt",{m("CRC.WARN")})')
    # count(), not sum(): sum() of ports without a recent value is an error, and the item would become unsupported
    active = add_item(ACTIVE, "Ports with traffic", "Number of ports whose last packet rate, read within 2 minutes, is above 0.",
                      type="CALCULATED", delay="1m", params=f'count(last_foreach(//{rate.format("pkts")},2m),"gt",0)')
    x.tpl["items"].sort(key=lambda i: i["key"])

    last1 = "{ITEM.LASTVALUE1}"

    # --- The device as a whole
    stopped = alert("RMON: Statistics have stopped although the device answers", "RMON: No statistics for 10m although the device answers SNMP",
                    f"count({entries},10m)=0 and count({uptime},10m)>=8", "AVERAGE",
                    "The device answers a simple SNMP question but not the walk of its statistics: no storm and no error would be seen any more. "
                    "Usual causes: the walk takes longer than the timeout of the SNMP agent items (raise {$RMON.INTERVAL.FAST} and that timeout), an SNMP view that hides 1.3.6.1.2.1.16, "
                    "or a management processor that is overloaded.", f"Device uptime: {{ITEM.LASTVALUE2}}")
    hide(stopped, nodata["name"])
    empty = alert("RMON: All etherStats entries have disappeared", "RMON: etherStatsTable became empty (it had entries within the last 24h)",
                  f'count({entries},10m)>=3 and count({entries},10m,"gt","0")=0 and count({entries},1d:now-10m,"gt","0")>0', "AVERAGE",
                  "The device had RMON entries and has none now: no storm and no error is seen any more. Most often it restarted without a saved configuration, or RMON was switched off. "
                  "Enable the statistics of each port again and save the configuration. Closes by itself after 24 hours if this was wanted.",
                  f"Entries: {last1}", depends=(nodata,), manual_close=True)
    hide(empty, "RMON: etherStatsTable is empty")
    alert("RMON: Fewer etherStats entries than before", "RMON: Fewer etherStats entries than within the last 24h",
          f'count({entries},15m,"gt","0")>0 and count({entries},1d:now-15m)>0 and max({entries},15m)<max({entries},1d:now-15m)', "WARNING",
          "Some ports are no longer watched: a member of the stack or a line card is lost, or the RMON configuration of these ports was removed. "
          "Compare the ports of Latest data with the device. Closes by itself after 24 hours if this was wanted.",
          f"Entries: {last1}", depends=(nodata, empty), manual_close=True)
    third = [f"count({entries},20m{s})" for s in ("", ":now-20m", ":now-40m")]
    alert("RMON: Statistics arrive with holes", "RMON: More than 40% of the statistics are missing in each part of the last hour",
          f"{m('INTERVAL.FAST')}<=30 and " + " and ".join(f"{c}>0 and {c}<12" for c in third), "WARNING",
          "The device does not answer the walk in time, again and again: short storms and errors are missed, and the rates are averages over longer times. "
          "Time one walk with snmpbulkwalk, then raise {$RMON.INTERVAL.FAST} above three times that duration. If the walk is short, look for lost packets on the way to the device.",
          f"Entries: {last1}", scope="performance", depends=(nodata,))
    frozen = alert("RMON: No packet is counted on any port", "RMON: No packet counted on any port for 4m",
                   f'count({active},4m)>=3 and count({active},4m,"gt","0")=0 and count({active},1d:now-4m,"gt","0")>0 and count({entries},4m,"gt","0")>=3', "AVERAGE",
                   "The device answers but its counters no longer move. Either nothing crosses it any more (look at its uplink), or its statistics are frozen, and then every storm and error alert is blind. "
                   "Compare with the counters on its command line; a restart of the device usually frees them. Closes by itself after 24 hours.",
                   f"Ports with traffic: {last1}", depends=(nodata,), manual_close=True)
    n = m("STORM.PORTS.MIN")
    loop = alert("RMON: Broadcast storm on several ports", f"RMON: Broadcast storm on several ports at once (>={n} ports above {m('BCAST.PPS.WARN')} pps)",
                 f'count({storm},90s)>=2 and min({storm},90s)>={n} and count({entries},5m,"gt","0")>0', "HIGH",
                 "Almost always a loop: two ports joined by a cable, or a small switch plugged twice. The whole network slows down, then stops. "
                 "Sort the broadcast rates in Latest data to find the ports, unplug the last cable that was added or these ports one by one, then check that spanning tree is enabled. "
                 "The broadcast alerts of the ports wait for this one.", f"Ports: {last1}",
                 recovery=f"count({storm},5m)>0 and max({storm},5m)<{n}", depends=(nodata,))
    n = m("ERRORS.PORTS.MIN")
    many = alert("RMON: Frame errors on several ports", f"RMON: Frame errors on several ports at once (>={n} ports)",
                 f'count({bad},10m)>=8 and min({bad},10m)>={n} and count({entries},5m,"gt","0")>0', "AVERAGE",
                 "Several cables do not fail on the same day. Look for what these ports share: power supply or board of the device, a bundle of cables near a power line, missing earth, heat. "
                 "Sort the frame errors in Latest data to find the ports.", f"Ports: {last1}", scope="performance",
                 recovery=f"count({bad},10m)>0 and max({bad},10m)<{n}", depends=(nodata,))

    # --- One port
    def item(key: str) -> str:
        return r(next(i["key"] for i in rule["item_prototypes"] if i["key"].startswith(f"rmon.ether.{key}[")))

    def port(title: str, detail: str, *args, depends: tuple = (), **kw) -> dict:
        return alert(f"RMON [{NAME}]: {title}", f"RMON [{NAME}]: {title}{detail}", *args, depends=(*depends, nodata), **kw)

    bits, pkts, bcast, errors = (item(f"{k}.rate") for k in ("bits", "pkts", "bcast", "errors"))
    crc, frag, coll, width = item("crc.rate"), item("fragments.rate"), item("collisions.rate"), item("counter.bits")
    small = r("rmon.ether.frames.rate[etherStatsPkts64Octets.{#SNMPINDEX}]")
    p = f"RMON [{NAME}]: "
    sat, storm_high, storm_warn = (standard(p + n) for n in ("Broadcast/multicast storm is saturating the link", "Broadcast storm", "High broadcast rate"))
    mcast_warn, crc_high = standard(p + "High multicast rate"), standard(p + "High CRC/alignment error rate")
    crc_warn, fragments, runts, jabbers = (standard(p + n) for n in ("CRC/alignment errors", "Fragments", "Undersize frames (runts)", "Jabbers"))
    hide(loop, storm_high["name"], storm_warn["name"])
    hide(many, crc_warn["name"], fragments["name"], runts["name"], jabbers["name"])

    # --- The comparisons with the previous weeks could not open. baselinedev() counts the abnormal hour in its own standard deviation, so
    #     with 4 weeks it never exceeds 2, and the threshold is 3. It is also unknown as long as the previous week is missing.
    hour = "1h:now/h"

    def correct(what: str, value: str, macro: str) -> dict:
        t = standard(p + f"Abnormal {what} compared to previous weeks")
        on, floor, times = m("ANOMALY.CONTROL", NAME), m(macro, NAME), m("ANOMALY.RATIO", NAME)
        weeks = [f"{hour}-{n}w" for n in range(1, 5)]
        known = [f"trendcount({value},{w})>0" for w in weeks]
        top = "max(" + ",".join(f"trendavg({value},{w})" for w in weeks) + ")"
        t["expression"] = (f"{on}=1 and trendcount({value},{hour})>0 and " + " and ".join(known) + f" and count({value},15m)>0"
                           f" and trendavg({value},{hour})>{floor} and trendavg({value},{hour})>{times}*{top}"
                           f" and avg({value},15m)>{floor} and avg({value},15m)>{times}*{top}")
        new = {"recovery_mode": "RECOVERY_EXPRESSION",
               "recovery_expression": f"{on}<>1 or count({value},15m)=0 or " + " or ".join(k.replace(">0", "=0") for k in known)
               + f" or avg({value},15m)<0.8*{floor} or avg({value},15m)<0.8*{times}*{top}",
               "event_name": p + f"Abnormal {what} (last hour >{times} times the highest of the same hours of the last 4 weeks)",
               "description": f"The average {what} of the last full hour and of the last 15 minutes is far above each of the same hours of the last 4 weeks. It is not always a failure: "
               "a large copy, a first backup or a new device does it too. Find what started at that time on this port. Needs 4 weeks of history. Closes when the rate is back, "
               "by hand if it is explained, and {$RMON.ANOMALY.CONTROL} set to 0 for this port switches it off."}
        keep = dict(t)
        t.clear()
        for k, v in keep.items():
            t[k] = new.get(k, v)
            if k == "expression":
                t |= {n: new[n] for n in ("recovery_mode", "recovery_expression")}
        return t

    abnormal = {k: correct(what, value, f"ANOMALY.{k}.MIN") for k, what, value in (
        ("BITS", "traffic", bits), ("PKTS", "packet rate", pkts), ("BCAST", "broadcast rate", bcast), ("MCAST", "multicast rate", item("mcast.rate")),
        ("ERRORS", "frame error rate", errors))}
    hide(abnormal["BITS"], abnormal["PKTS"]["name"])

    critical, t = m("IF.CRITICAL", NAME), m("IF.SILENT.TIME")
    silent = port("Important port carries nothing", f" (no packet for {t})",
                  f'{critical}=1 and count({pkts},{t})>=3 and count({pkts},{t},"gt","0")=0', "HIGH",
                  "This port is declared as important with {$RMON.IF.CRITICAL}, and not one packet was counted. Even an idle link carries some broadcasts, so the link is down or the device at the other end is dead. "
                  "Look at the cable, the module and the power of that device.", f"Packets: {last1}",
                  recovery=f'{critical}<>1 or count({pkts},{t},"gt","0")>0', depends=(frozen,))
    floor, pct = m("ANOMALY.BITS.MIN", NAME), m("IF.USUAL.PCT", NAME)
    before = [f"trendavg({bits},{hour}-{n}w)" for n in (1, 2)]
    port("Important port carries far less traffic than usual", f" (last hour <{pct}% of the same hour of the last two weeks)",
         f"{critical}=1 and " + " and ".join(f"trendcount({bits},{hour}{s})>0" for s in ("", "-1w", "-2w"))
         + "".join(f" and {b}>{floor}" for b in before)
         + f" and trendavg({bits},{hour})*100<{pct}*min({before[0]},{before[1]}) and avg({bits},15m)*100<{pct}*min({before[0]},{before[1]})", "WARNING",
         "The link works, but what usually crosses it at this hour does not: a stopped service or backup, a failed route, or traffic that moved to another link. "
         "Normal on a holiday: close the problem by hand. Hours that are always quiet (below {$RMON.ANOMALY.BITS.MIN}) are ignored.",
         f"Traffic: {last1}", scope="performance", depends=(silent,), manual_close=True)
    load, warn = f"100*(avg({bits},15m)+160*avg({pkts},15m))", m("UTIL.WARN", NAME)
    full = port("Link is saturated", f" (>{warn}% of its speed for 15m)",
         f"count({bits},15m)>=10 and {load}>{warn}*{{#IFSPEED.LIMIT}}", "WARNING",
         "Everything that crosses this link is slow. Find who uses it (flow records, busiest ports): backup, download, infected device. If this is normal use, plan a faster link. "
         "Never opens when the device does not tell the speed of the port.", "Traffic: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE3}", scope="performance",
         recovery=f"{load}<({warn}-10)*{{#IFSPEED.LIMIT}}", depends=(sat, storm_high, standard(p + "Multicast storm")))
    hide(full, abnormal["BITS"]["name"], abnormal["PKTS"]["name"])
    ew, cw = m("ERRORS.WINDOW"), m("CRC.WARN", NAME)
    duplex = port("Duplex mismatch", " (collisions together with damaged frames)",
                  f"avg({coll},{ew})>{m('COLLISIONS.WARN', NAME)} and avg({crc},{ew})+avg({frag},{ew})>{cw}", "AVERAGE",
                  "Collisions together with damaged frames: one side of the link is full duplex and the other is half duplex. It works, at a small part of its speed. "
                  "Set both sides to automatic negotiation, or both to the same fixed speed and duplex.", "Collisions: {ITEM.LASTVALUE1}, CRC: {ITEM.LASTVALUE2}, fragments: {ITEM.LASTVALUE3}",
                  scope="performance", recovery=f"max({coll},{ew})<={m('COLLISIONS.WARN', NAME)}", depends=(crc_high,))
    hide(duplex, p + "Collisions", fragments["name"], crc_warn["name"])
    share, least = m("ERRORS.PCT.WARN", NAME), m("ERRORS.PCT.MIN", NAME)
    ratio = port("Many damaged frames", f" (>{share}% of the packets for 15m)",
                 f"count({errors},15m)>=10 and avg({errors},15m)>{least} and 100*avg({errors},15m)>{share}*avg({pkts},15m)", "AVERAGE",
                 "So many frames are lost that connections slow down or drop. Change the cable or the module, clean the optical connectors, then try another port.",
                 "Errors: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE4}", scope="performance",
                 recovery=f"count({errors},15m)=0 or avg({errors},15m)<{least}/2 or 200*avg({errors},15m)<{share}*avg({pkts},15m)", depends=(crc_high, duplex))
    hide(ratio, crc_warn["name"], fragments["name"], runts["name"], jabbers["name"])
    per_hour = m("ERRORS.HOUR.MIN", NAME)
    hours = [f"{hour}{s}" for s in ("", "-1h", "-2h")]
    port("Frame errors come back every hour", f" (>={per_hour} in each of the last 3 hours)",
         " and ".join(f"trendcount({errors},{h})>0" for h in hours) + "".join(f" and 3600*trendavg({errors},{h})>={per_hour}" for h in hours)
         + f' and count({errors},1h,"gt","0")>0', "WARNING",
         "Few errors, but without end, and too rare for the other alerts. This is often the first sign of a cable, a connector or a module that is about to fail. "
         "Change the cable at the next occasion. Closes after one hour without any error.", f"Errors: {last1}", scope="performance",
         depends=(crc_high, crc_warn, ratio, fragments, runts, jabbers, abnormal["ERRORS"]))
    least = m("BCAST.PEAK.MIN", NAME)
    peak = port("Broadcast rate is higher than all the last 7 days", f" (>{least} pps for 10m)",
                f"trendcount({bcast},{WEEK})>=24 and avg({bcast},10m)>{least} and avg({bcast},10m)>trendmax({bcast},{WEEK})", "WARNING",
                "Not a storm yet, but the average of 10 minutes is above the highest reading of the week. Look for a new or failing device that floods the network, or for the start of a loop. "
                "Capture some packets on this port to read the source address. If this is the new normal, the alert closes within a day.",
                f"Broadcast: {last1}", scope="performance", depends=(storm_warn,),
                recovery=f"trendcount({bcast},{WEEK})=0 or avg({bcast},10m)<=0.8*{least} or avg({bcast},10m)<=0.8*trendmax({bcast},{WEEK})")
    hide(peak, abnormal["BCAST"]["name"])
    share, least = m("SMALL.PCT", NAME), m("SMALL.PPS.MIN", NAME)
    flood = port("Flood of small frames", f" (>{share}% of 64 octets, >{least} pps for 5m)",
         f"count({small},5m)>=3 and avg({pkts},5m)>{least} and 100*avg({small},5m)>{share}*avg({pkts},5m)", "WARNING",
         "Typical of an attack (SYN flood), a scan or an infected device: such a flood exhausts firewalls and routers long before the link is full. "
         "Find the source with flow records or a capture, then block it. On a fast link, the acknowledgements of a very large download look the same: raise {$RMON.SMALL.PPS.MIN} for that port.",
         "64 octets: {ITEM.LASTVALUE1}, packets: {ITEM.LASTVALUE2}", scope="security",
         recovery=f"count({small},5m)=0 or avg({pkts},5m)<0.8*{least} or 100*avg({small},5m)<0.8*{share}*avg({pkts},5m)", depends=(sat, storm_warn, mcast_warn))
    hide(flood, abnormal["PKTS"]["name"])
    port("Counters wrap between two readings", " (32-bit counters, link too fast for the polling interval)",
         f"last({width})=32 and {{#IFSPEED}}*{m('INTERVAL.FAST')}>=34359738368", "INFO",
         "This port only has 32-bit counters. At full speed they go around in less than {$RMON.INTERVAL.FAST}, so a busy link looks idle, and the storm and saturation alerts can miss it. "
         "Lower {$RMON.INTERVAL.FAST} if the device can stand it, or watch the traffic of this port with the 64-bit counters of IF-MIB.", f"Counter width: {last1}", scope="notice")

    for macro in x.tpl["macros"]:
        macro["description"] = {m(n): text for n, text in UNUSED.items()}.get(macro["macro"], macro["description"])
    x.tpl["macros"] += [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Tell it which ports always carry traffic: {$RMON.IF.CRITICAL}, set to 1 with the interface name as context.\n"
        "Set {$RMON.INTERVAL.FAST} according to the device size (default 5s, see README).\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
