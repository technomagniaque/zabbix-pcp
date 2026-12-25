#!/usr/bin/env python3
"""Build the extended alerts version of the workstation PCP templates from the standard ones (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

No item is added. A workstation is often switched off or asleep: every alert about missing values also needs proof that the
computer is running, and every duration is counted in values really received, never in elapsed time.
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
FILES = ["template_linux_workstation_pcp_agent2.yaml", "template_linux_workstation_pcp_agent2_active.yaml"]
INST, PMDA = "{#PCP.INST}", "{#PMDA.NAME}"
NFS_RULE, SMART_RULE, PMDA_RULE = "pcp.discovery[nfsclient.ops.read.ops]", "pcp.discovery[smart.attributes.temperature_celsius.raw]", "pcp.pmda.list"

MACROS = [
    ("NODATA.SLOW", "5m", "Time without slow values, while the computer is running, before the alert."),
    ("NODATA.KERNEL", "2m", "Time without kernel values, while pmcd answers, before the alert."),
    ("FAST.VALUES.MIN", "90", "Warning threshold for the share of the expected fast values received, in %."),
    ("FAST.VALUES.OFF", "50", "Share of the expected fast values, in %, under which the computer is taken as switched off or asleep during a part of the time."),
    ("FETCH.SLOW.MS", "1000", "A fast reading that takes longer than this, in ms, means that pmcd was blocked."),
    ("FETCH.SLOW.COUNT", "5", "Warning threshold for the number of blocked readings within 10 minutes."),
    ("PMCD.LOST.MAX", "5", "Warning threshold for the number of times pmcd was lost and came back within 1 hour."),
    ("PMDA.FAILS.MAX", "3", "Warning threshold for the number of times a module of pmcd was seen stopped within 1 hour. Accepts the module name as context."),
    ("NFS.ERRORS.MIN", "10", "Number of failed NFS requests within 10 minutes under which nothing is said. Accepts the mount point as context."),
    ("NFS.ERRORS.PCT", "10", "Threshold for the share of failed NFS requests within 10 minutes, in %. Accepts the mount point as context."),
    ("NFS.OPS.MIN", "1", "NFS requests per second, averaged over 5 minutes, under which the response time is not judged."),
    ("NFS.READ.MS.MAX", "500", "Warning threshold for the average response time of the NFS reads, in ms. Accepts the mount point as context."),
    ("NFS.WRITE.MS.MAX", "3000", "Warning threshold for the average response time of the NFS writes, in ms. Many writes wait together, so it is normally longer than for the reads. Accepts the mount point as context."),
    ("SMART.TEMP.WARN", "55", "Warning threshold for the temperature of a disk, in °C. Accepts the disk name as context."),
    ("SMART.TEMP.HIGH", "65", "High threshold for the temperature of a disk, in °C. Accepts the disk name as context."),
    ("SMART.PENDING.AVG", "1", "Average threshold for the number of sectors that a disk cannot read. Accepts the disk name as context."),
    ("SMART.PENDING.HIGH", "10", "High threshold for the number of sectors that a disk cannot read. Accepts the disk name as context."),
    ("SMART.REALLOC.WARN", "1", "Warning threshold for the total number of replaced sectors. Once the disk is accepted as it is, set a higher value with the disk name as context."),
    ("SMART.REALLOC.NEW.AVG", "1", "Average threshold for the number of sectors replaced within {$PCPWS.SMART.REALLOC.WINDOW}."),
    ("SMART.REALLOC.NEW.HIGH", "10", "High threshold for the number of sectors replaced within {$PCPWS.SMART.REALLOC.WINDOW}."),
    ("SMART.REALLOC.WINDOW", "1h", "Period in which newly replaced sectors are looked for. The computer must have been running during the whole period."),
    ("SMART.NODATA", "15m", "Time without values of a disk, while the computer is running, before the alert. Accepts the disk name as context."),
]


def m(name: str, context: str = "") -> str:
    return "{$PCPWS." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("linux-workstation-pcp", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    rules = {d["key"]: d for d in x.tpl["discovery_rules"]}
    nodes = {i["key"]: i for i in x.tpl["items"]} | {i["key"]: i for d in rules.values() for i in d["item_prototypes"]}
    last1, last2 = "{ITEM.LASTVALUE1}", "{ITEM.LASTVALUE2}"
    fast, slow = m("FAST.INTERVAL"), m("SLOW.INTERVAL")

    def r(key: str) -> str:
        if f"pcp.ws.{key}" not in nodes:
            raise KeyError(key)
        return x.ref(f"pcp.ws.{key}")

    def alert(rule: str, name: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        used = re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or ""))
        t = x.trigger(name, expression, priority, text, opdata=last, **kw)
        home = nodes[used[0]] if len(set(used)) == 1 else rules[rule] if rule else x.export
        home.setdefault("trigger_prototypes" if rule else "triggers", []).append(t)
        return t

    ok, fetch, switches, alive = r("collector.pmcd.ok"), r("collector.fetch_ms"), r("kernel.pswitch"), r("vfs.inodes")

    # --- Collector
    down = x.trigger_named("PCP Workstation: pmcd unreachable by Agent 2 plugin")
    # At start-up the first reading is alone in the window and pmcd is not ready yet: the standard expression fires at once.
    down["expression"] = f"max({ok},2m)=0 and count({ok},2m)*{fast}>=60"
    down["description"] += (" Nothing else of this template is watched meanwhile. Look at systemctl status pmcd and at /var/log/pcp/pmcd/pmcd.log. "
                            "If pmcd is running, check that the .metrics files are in /etc/zabbix/pcp-profiles/ and readable by the agent.")
    # nodata() is also evaluated while the computer is off: "nodata(ok)=0" and the count of values prove that it is running, and for long enough.
    def running(window: str) -> str:
        return f'nodata({ok},1m)=0 and count({ok},{window},"eq","1")*{fast}>={window}/2'

    blind = alert("", "PCP Workstation: Kernel values are missing although pmcd answers", f"nodata({switches},{m('NODATA.KERNEL')})=1 and {running(m('NODATA.KERNEL'))}", "AVERAGE",
                  "The linux module of pmcd has stopped: memory, processes killed for lack of memory, TCP and processors are no longer watched. Look at /var/log/pcp/pmcd/linux.log, then run systemctl restart pmcd.",
                  f"Last context switches: {last1}")
    # Kernel values are counted, not the answers of pmcd: when the linux module comes back, the slow values return up to 30s after the fast ones.
    alert("", f"PCP Workstation: Slow values stopped arriving (nothing for {m('NODATA.SLOW')})",
          f"nodata({alive},{m('NODATA.SLOW')})=1 and nodata({ok},1m)=0 and count({switches},{m('NODATA.SLOW')})*{fast}>={m('NODATA.SLOW')}/2", "AVERAGE",
          "Fast values still arrive, but memory, processes killed for lack of memory, SMART and the modules are no longer watched. Either workstation-slow.metrics is missing from /etc/zabbix/pcp-profiles/, or a module answers too late and Zabbix gives up (3s by default). Find the module with the most processor time: ps -eo time,args | grep pmda.",
          f"Last value: {last1}", depends=(blind,))
    shares = [f"count({ok},5m{s})*{fast}/3" for s in ("", ":now-5m", ":now-10m")]
    low, off = m("FAST.VALUES.MIN"), m("FAST.VALUES.OFF")
    alert("", f"PCP Workstation: Fast values have holes (<{low}% of the values for 15m)", " and ".join(f"{s}<{low} and {s}>={off}" for s in shares), "WARNING",
          "The computer is running but values are lost regularly, so short events are missed. Either the network is poor (Wi-Fi, VPN), or pmcd waits for a slow module: it serves one request at a time. Find it with ps -eo time,args | grep pmda. systemctl restart pmcd often gives a normal speed back.",
          f"Last status: {last1}", scope="performance", recovery=f"{shares[0]}>={low}+2")
    alert("", f"PCP Workstation: pmcd is blocked again and again (>={m('FETCH.SLOW.COUNT')} readings over {m('FETCH.SLOW.MS')}ms in 10m)",
          f'count({fetch},10m,"ge","{m("FETCH.SLOW.MS")}")>={m("FETCH.SLOW.COUNT")}', "WARNING",
          "A module of pmcd answers slowly and everybody waits for it. Values disappear once this takes longer than the timeout of Zabbix (3s by default). Find the module with the most processor time: ps -eo time,args | grep pmda. Then restart pmcd, or remove this module.",
          f"Last reading: {last1}", scope="performance", recovery=f'count({fetch},10m,"ge","{m("FETCH.SLOW.MS")}")=0')
    alert("", "PCP Workstation: Kernel counters are frozen (no context switch for 5m)", f"max({switches},5m)=0 and count({switches},5m)*{fast}>=150", "AVERAGE",
          "A running system always switches tasks. pmcd answers, but its linux module gives the same values again and again: no alert of this template can be trusted. Run systemctl restart pmcd.",
          f"Context switches: {last1}")
    lost = m("PMCD.LOST.MAX")
    alert("", f"PCP Workstation: pmcd keeps being lost (>={lost} times in 1h)", f"changecount({ok},1h)>={lost}*2 and changecount({ok},30m)>0", "WARNING",
          "pmcd stops and starts again and again, too briefly for the alert about an unreachable pmcd. Each time leaves a hole and resets the rates. Look at systemctl status pmcd, /var/log/pcp/pmcd/pmcd.log and pmcd.log.prev.",
          f"Status: {last1}", recovery=f"changecount({ok},30m)=0")

    # --- Modules of pmcd
    status, fails = r(f"pmda.status[{PMDA}]"), m("PMDA.FAILS.MAX", PMDA)
    stopped = alert(PMDA_RULE, f"PCP PMDA [{PMDA}]: Module is stopped", f"min({status},5m)>0 and count({status},5m)*{slow}>=150", "WARNING",
                    "What this module measures is no longer watched, and pmcd, which starts a stopped module again after about a minute, does not manage to. Look at its log in /var/log/pcp/pmcd/, then run its Install script again in /var/lib/pcp/pmdas/, or its Remove script if you do not need it. The status is the sum of 1 (not ready), 2 (ended by itself), 4 (could not start), 8 (too slow or protocol error), then 256 times its exit code and 65536 times the signal that ended it.",
                    f"Status: {last1}", recovery=f"last({status})=0")
    alert(PMDA_RULE, f"PCP PMDA [{PMDA}]: Module keeps stopping (seen >={fails} times in 1h)", f'count({status},1h,"gt","0")>={fails} and changecount({status},1h)>=2*{fails}-1 and count({status},30m,"gt","0")>0', "WARNING",
          "pmcd starts this module again each time, but it does not last: it crashes, or takes more than 5 seconds to answer. It is only seen when a reading falls on a stop, so there are probably more. Look for its name in /var/log/pcp/pmcd/pmcd.log.",
          f"Status: {last1}", recovery=f'count({status},30m,"gt","0")=0', depends=(stopped,))

    # --- NFS shares. The response time is a sum: milliseconds waited per second by all the requests together.
    minimum, percent = m("NFS.ERRORS.MIN", INST), m("NFS.ERRORS.PCT", INST)
    for word, name, severity, text in (
            ("write", "Writes fail", "HIGH", "Programs believe that their files are saved, and they may not be. Copy what is open to a local disk. Usual reasons: share full or quota reached, share that became read-only, wrong user, expired Kerberos ticket. Look at dmesg, at df -h on the mount and at the server."),
            ("read", "Reads fail", "AVERAGE", "Files of this share cannot be read. Usual reasons: file or folder removed on the server while it was in use (stale file handle), access right, disk error on the server. Look at dmesg and at the server. If only this computer is concerned, unmount the share and mount it again.")):
        errors, ops = r(f"nfs.{word}.errors[{INST}]"), r(f"nfs.{word}.ops[{INST}]")
        alert(NFS_RULE, f"NFS [{INST}]: {name} (>={percent}% of the requests in 10m)", f"sum({errors},10m)*{fast}>={minimum} and sum({errors},10m)*100>={percent}*sum({ops},10m)", severity,
              text + " A server that has just restarted also refuses requests for a minute or two; they are sent again by themselves.",
              f"Errors per second: {last1}, requests per second: {{ITEM.LASTVALUE3}}", recovery=f"sum({errors},10m)*{fast}<{minimum}/2")
    for word, name, macro, text in (
            ("read", "The server answers slowly to reads", "NFS.READ.MS.MAX", "Opening files and folders of this share is slow."),
            ("write", "The server answers slowly to writes", "NFS.WRITE.MS.MAX", "Saving to this share is slow, and what is not written yet would be lost by a power cut.")):
        waited, ops, limit = r(f"nfs.{word}.rtt[{INST}]"), r(f"nfs.{word}.ops[{INST}]"), m(macro, INST)
        alert(NFS_RULE, f"NFS [{INST}]: {name} (>{limit}ms for 15m)",
              " and ".join(f"sum({waited},5m{s})>{limit}*sum({ops},5m{s}) and sum({ops},5m{s})*{fast}>=300*{m('NFS.OPS.MIN')}" for s in ("", ":now-5m", ":now-10m")), "WARNING",
              text + " Compare with another computer: if it is slow too, look at the disks and the load of the server (iostat -x 1). Otherwise look at the network of this one: Wi-Fi signal, cable, VPN. nfsiostat 1 gives the detail. Raise the limit for a share behind a slow link.",
              f"Milliseconds waited per second by all requests: {last1}, requests per second: {last2}", scope="performance",
              recovery=f"sum({waited},5m)<={limit}*0.7*sum({ops},5m)")

    # --- SATA and SAS disks. By default a lost disk is disabled at once, and the alert about its loss with it.
    rules[SMART_RULE]["enabled_lifetime_type"] = "DISABLE_NEVER"
    temp, pending, replaced = (r(f"smart.{k}[{INST}]") for k in ("temp", "pending", "reallocated"))
    window = m("SMART.REALLOC.WINDOW")
    warm, hot = m("SMART.TEMP.WARN", INST), m("SMART.TEMP.HIGH", INST)
    burning = alert(SMART_RULE, f"SMART [{INST}]: Disk is dangerously hot (>{hot}°C for 5m)", f"min({temp},5m)>{hot} and count({temp},5m)*{slow}>=240", "HIGH",
                    "The disk can stop or lose data. Stop what is using it, and shut the computer down if the temperature keeps rising. Then check the fans, the dust and the space around the disk.",
                    f"Temperature: {last1}", scope="performance", recovery=f"max({temp},5m)<={hot}-3")
    alert(SMART_RULE, f"SMART [{INST}]: Disk is hot (>{warm}°C for 10m)", f"min({temp},10m)>{warm} and count({temp},10m)*{slow}>=480", "WARNING",
          "Heat shortens the life of a disk. Check the fans, the dust and the space around the disk. Many SSDs accept 70°C: raise the limit for them, with the disk name as context.",
          f"Temperature: {last1}", scope="performance", recovery=f"max({temp},5m)<={warm}-3", depends=(burning,))
    many, some = m("SMART.PENDING.HIGH", INST), m("SMART.PENDING.AVG", INST)
    failing = alert(SMART_RULE, f"SMART [{INST}]: Many sectors cannot be read (>={many})", f"last({pending})>={many}", "HIGH",
                    "The disk is failing and files are already damaged. Copy the important files now, then replace the disk. Do not run a repair or a full check before the copy: it can finish the disk off.",
                    f"Unreadable sectors: {last1}")
    alert(SMART_RULE, f"SMART [{INST}]: Some sectors cannot be read (>={some})", f"last({pending})>={some}", "AVERAGE",
          "The files on these sectors are damaged or about to be. Check the backup today, then run smartctl -t long on the disk. The number goes back to 0 once the sectors have been written again; if it comes back, replace the disk. After a power cut, it can be harmless.",
          f"Unreadable sectors: {last1}", depends=(failing,))

    def grown(macro: str) -> str:
        """New replacements. sda and sdb can be swapped at start-up, so the period must hold (almost) all its values."""
        return f"last({replaced})-min({replaced},{window})>={m(macro)} and count({replaced},{window})*{slow}>=0.97*{window}"

    fast_loss = alert(SMART_RULE, f"SMART [{INST}]: Disk is losing sectors quickly (>={m('SMART.REALLOC.NEW.HIGH')} in {window})", grown("SMART.REALLOC.NEW.HIGH"), "HIGH",
                      "The disk replaces damaged sectors one after the other: it is failing. Copy the important files now, then replace it.",
                      f"Replaced since the disk is new: {last1}")
    slow_loss = alert(SMART_RULE, f"SMART [{INST}]: Disk has just replaced damaged sectors (>={m('SMART.REALLOC.NEW.AVG')} in {window})", grown("SMART.REALLOC.NEW.AVG"), "AVERAGE",
                      "The surface or the memory of the disk is wearing out now. Check the backup today, and plan a replacement if it happens again.",
                      f"Replaced since the disk is new: {last1}", depends=(fast_loss,))
    worn = m("SMART.REALLOC.WARN", INST)
    alert(SMART_RULE, f"SMART [{INST}]: Disk has replaced sectors (>={worn})", f"last({replaced})>={worn}", "WARNING",
          "The disk has had damaged sectors and still works. The risk of a failure is higher than for a disk without any: keep a backup. If the number does not change, set the limit just above it for this disk.",
          f"Replaced since the disk is new: {last1}", scope="notice", depends=(slow_loss, fast_loss))
    gone = m("SMART.NODATA", INST)
    alert(SMART_RULE, f"SMART [{INST}]: Disk no longer gives any value (for {gone})",
          f"nodata({temp},{gone})=1 and count({temp},1d)>0 and nodata({alive},{m('NODATA.SLOW')})=0 and count({alive},{gone})*{slow}>={gone}/2", "AVERAGE",
          "This disk was read within the last day and is not any more, although the computer is running: dead or unplugged disk, or smart module of pmcd that has stopped. Look at lsblk and dmesg. If you removed it, close the problem by hand; it also closes after 24 hours.",
          f"Last temperature: {last1}", manual_close=True)
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
