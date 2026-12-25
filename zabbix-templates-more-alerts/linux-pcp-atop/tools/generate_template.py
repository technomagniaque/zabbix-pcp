#!/usr/bin/env python3
"""Build the extended alerts version of the atop-style PCP templates from the standard ones (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

The computer can be a workstation: switched off, asleep or starting up, it must raise nothing. Durations are counted in values really
received, never in elapsed time, because min(x,3m) is true with the first value alone. SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

VERSION = "7.0-1"
FILES = ["template_linux_pcp_atop_agent2.yaml", "template_linux_pcp_atop_agent2_active.yaml"]
INST = "{#PCP.INST}"
CPU_RULE, DISK_RULE, DM_RULE, NET_RULE = (f"pcp.discovery[{k}]" for k in ("kernel.percpu.cpu.user", "disk.dev.read", "disk.dm.read", "network.interface.in.bytes"))
HOG = "proc.top_mem.first"

MACROS = [
    ("COLLECTOR.ALERTS", "1", "Set it to 0 on a host that also has linux-workstation-pcp: that template already announces the failures of pmcd, and one failure would open two alerts."),
    ("NODATA.SLOW", "5m", "Time without slow values, while the computer is running, before the alert."),
    ("NODATA.KERNEL", "2m", "Time without kernel or process values, while pmcd answers, before the alert."),
    ("FAST.VALUES.MIN", "90", "Warning threshold for the share of the expected fast values received, in %."),
    ("FAST.VALUES.OFF", "50", "Share of the expected fast values, in %, under which the computer is taken as switched off or asleep during a part of the time."),
    ("FETCH.SLOW.MS", "1000", "A fast reading that takes longer than this, in ms, means that pmcd was blocked."),
    ("FETCH.SLOW.COUNT", "5", "Warning threshold for the number of blocked readings within 10 minutes."),
    ("PMCD.LOST.MAX", "5", "Warning threshold for the number of times pmcd was lost and came back within 1 hour."),
    ("PSI.CPU.HIGH", "75", "Average threshold for the share of the time during which a task waits for a processor (PSI cpu.some), in %, over 15 minutes."),
    ("PSI.MEM.SOME.WARN", "10", "Warning threshold for the share of the time during which a task waits for memory (PSI memory.some), in %, over 10 minutes."),
    ("PSI.IO.SOME.WARN", "60", "Warning threshold for the share of the time during which a task waits for storage (PSI io.some), in %, over 30 minutes."),
    ("CPU.STEAL.WARN", "10", "Warning threshold for the processor time that the hypervisor gives to others, in %, over 15 minutes."),
    ("CPU.INTR.WARN", "30", "Warning threshold for the processor time spent on interrupts, in %, over 10 minutes."),
    ("CORE.IDLE.MIN", "5", "A processor whose idle time stays under this, in %, over 30 minutes is taken as fully busy. Accepts the processor name as context; 0 disables the alert."),
    ("CORE.TOTAL.MAX", "50", "Total processor utilization, in %, above which one busy processor is not announced: the whole computer is working."),
    ("CORE.SYS.WARN", "80", "Warning threshold for the time that one processor spends in the kernel, in %, over 10 minutes. Accepts the processor name as context."),
    ("LOAD.PER_CPU.HIGH", "4", "Average threshold for the 5-minute load average per logical processor, during 15 minutes."),
    ("HOG.MEM.PCT.WARN", "75", "Warning threshold for the memory (resident and swapped) of the largest process, in % of the physical memory, over 15 minutes."),
    ("PROC.STUCK.MIN", "1", "Number of blocked processes (state D) that must be reached at every reading for {$ATOP.PROC.STUCK.TIME}. Raise it if a driver always keeps some."),
    ("PROC.STUCK.TIME", "30m", "Time during which processes are blocked at every reading before the alert."),
    ("PROC.BLOCKED.HIGH", "50", "Average threshold for the number of blocked processes (state D) during 5 minutes."),
    ("PROC.ZOMBIE.HIGH", "200", "Warning threshold for the number of zombie processes during 10 minutes."),
    ("PROC.GROWTH.MAX", "1000", "Warning threshold for the number of processes gained within 1 hour."),
    ("NFS.CLIENT.RETRANS.MIN", "5", "Number of NFS requests sent again within 15 minutes under which nothing is said."),
    ("NFS.CLIENT.RETRANS.PCT", "5", "Average threshold for the share of the NFS requests sent again within 15 minutes, in %."),
    ("NFS.SERVER.ERRORS.MIN", "60", "Number of NFS requests refused by this server within 10 minutes under which nothing is said."),
    ("NFS.SERVER.ERRORS.PCT", "5", "Warning threshold for the share of the NFS requests refused by this server within 10 minutes, in %."),
    ("DISK.STUCK.TIME", "3m", "Time during which requests wait and none completes before the alert. Accepts the disk or volume name as context."),
    ("DISK.READ.MS.WARN", "200", "Warning threshold for the time taken by a read, in ms. Accepts the disk name as context."),
    ("DISK.READ.MS.HIGH", "1000", "Average threshold for the time taken by a read, in ms. Accepts the disk name as context."),
    ("DISK.WRITE.MS.WARN", "1000", "Warning threshold for the time taken by a write, in ms. Many writes wait together, so it is normally longer than for the reads. Accepts the disk name as context."),
    ("DISK.QUEUE.WARN", "64", "Warning threshold for the average number of requests in the queue of a disk, over 15 minutes. Accepts the disk name as context."),
    ("DISK.UTIL.LONG.WARN", "90", "Warning threshold for the time during which a disk is busy, in %, over 1 hour. Accepts the disk name as context."),
    ("DM.AWAIT.WARN", "1000", "Warning threshold for the time taken by a request on a logical volume, in ms. Accepts the volume name as context."),
    ("DM.QUEUE.WARN", "128", "Warning threshold for the average number of requests in the queue of a logical volume, over 15 minutes. Accepts the volume name as context."),
    ("NET.ERRORS.MAX", "100", "Warning threshold for the number of damaged frames within 1 hour. Accepts the interface name as context."),
    ("NET.DROPS.PCT", "1", "Warning threshold for the share of the packets dropped within 15 minutes, in %. Accepts the interface name as context."),
    ("NET.DROPS.MIN", "1000", "Number of packets dropped within 15 minutes under which nothing is said. Accepts the interface name as context."),
    ("NET.FULL.PCT", "90", "Warning threshold for the use of the link, in % of its speed, over 15 minutes. Accepts the interface name as context."),
    ("NET.FULL.MIN", "5M", "Traffic, in bit/s, under which the use of the link is not judged. Interfaces without a known speed (Wi-Fi) are never judged."),
    ("NET.FLAPS.MAX", "5", "Warning threshold for the number of times the link was lost and came back within 1 hour. Accepts the interface name as context."),
]


def m(name: str, context: str = "") -> str:
    return "{$ATOP." + name + (f':"{context}"' if context else "") + "}"


FAST = m("FAST.INTERVAL")


def lasted(ref: str, window: str) -> str:
    """The window really holds most of its values: the computer was running."""
    return f"count({ref},{window})*{FAST}>=0.8*{window}"


def present(ref: str, window: str) -> str:
    """For an item that some computers do not have: "0 and unknown" is 0, so the trigger never stays in the unknown state."""
    return f"count({ref},{window})>0"


def absent(ref: str, window: str) -> str:
    """For a recovery expression. Zabbix evaluates it even while the alert is closed: with a missing value it makes the alert unknown,
    whatever the guards of the problem expression. Seen on a real server (wireless card without a known speed)."""
    return f"count({ref},{window})=0"


def running(ref: str, window: str) -> str:
    """Guard of the standard alerts: most of their short window, and 4 of the last 5 minutes, so that a quick restart counts as a start."""
    return f"count({ref},{window})*{FAST}>=0.6*{window} and count({ref},5m)*{FAST}>=0.8*5m"


def build(filename: str) -> dict:
    x = extend.Extended("linux-pcp-atop", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    rules = {d["key"]: d for d in x.tpl["discovery_rules"]}
    last1, last2 = "{ITEM.LASTVALUE1}", "{ITEM.LASTVALUE2}"

    # --- The only added item: the standard one is a text of five lines, which no alert can compare with the memory of the computer.
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{HOG}"), "name": "PCP atop (30s): Memory of the largest process", "type": "DEPENDENT", "key": f"pcp.atop.{HOG}",
        "history": m("HISTORY.SLOW"), "trends": m("TRENDS"), "units": "B",
        "description": "Resident and swapped memory of the process that uses the most. Its name is in the item Top 5 memory consumers.",
        "preprocessing": extend.script("var m = JSON.parse(value).metrics['proc.hog.mem'], most = 0;\nvar names = Object.keys(m);\nif (!names.length) throw 'no process';\n"
                                       "names.forEach(function (k) { most = Math.max(most, Number(m[k])); });\nif (isNaN(most)) throw 'not a number';\nreturn most * 1024;"),
        "master_item": {"key": "pcp.fetch[atop-slow]"}, "tags": [dict(t) for t in x.item("pcp.atop.proc.top_mem")["tags"]]})
    nodes = {i["key"]: i for i in x.tpl["items"]} | {i["key"]: i for d in rules.values() for i in d["item_prototypes"]}

    def r(key: str) -> str:
        if f"pcp.atop.{key}" not in nodes:
            raise KeyError(key)
        return x.ref(f"pcp.atop.{key}")

    def alert(rule: str, name: str, expression: str, priority: str, text: str, last: str, *, scope: str = "performance", **kw) -> dict:
        used = re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or ""))
        t = x.trigger(name, expression, priority, text, opdata=last, scope=scope, **kw)
        home = nodes[used[0]] if len(set(used)) == 1 else rules[rule] if rule else x.export
        home.setdefault("trigger_prototypes" if rule else "triggers", []).append(t)
        return t

    # --- Alerts of the standard version: same thresholds, but the first values after a start or a wake-up are not enough.
    standard = list(x.triggers()) + [t for d in rules.values() for i in d["item_prototypes"] for t in i.get("trigger_prototypes", [])]
    std = {t["name"].removeprefix("PCP atop").lstrip(": "): t for t in standard}
    ok = r("collector.pmcd.ok")
    mine = f"{m('COLLECTOR.ALERTS')}=1"
    for t in standard:
        if "pmcd unreachable" in t["name"]:
            t["expression"] = f"max({ok},2m)=0 and count({ok},2m)*{FAST}>=60 and {mine}"
            continue
        ref, window = re.search(r"(/" + re.escape(x.host) + r"/(?:[^\[,)]|\[[^\]]*\])+),(\d+m)\)", t["expression"]).groups()
        body = f"({t['expression']})" if " or " in t["expression"] else t["expression"]
        t["expression"] = f"{body} and {running(ref, window)}"
        if "hinv.ncpu" in body:  # slow profile, one value an hour
            t["expression"] += " and " + present(r("hinv.ncpu"), "1d")
        t["description"] += " The computer must have been running for 4 of the last 5 minutes."
    down = x.trigger_named("PCP atop: pmcd unreachable by Agent 2 plugin")
    down["description"] += (" Nothing else of this template is watched meanwhile. Look at systemctl status pmcd and at /var/log/pcp/pmcd/pmcd.log. "
                            "If pmcd is running, check that the .metrics files are in /etc/zabbix/pcp-profiles/ and readable by the agent.")

    def named(start: str) -> dict:
        return next(t for n, t in std.items() if n.startswith(start))

    cpu, avail, iowait, swap, blocked, zombies, load, psi_cpu, psi_mem, psi_io = (named(n) for n in (
        "CPU utilization", "Available memory", "CPU I/O wait", "Active swap", "Uninterruptible", "Zombie", "Load average", "CPU PSI", "Memory PSI", "I/O PSI"))

    # --- Collector. nodata() is also evaluated while the computer is off: the values of pmcd.ok prove that it is running, and for long enough.
    idle, procs, uptime, fetch = r("cpu.util.idle"), r("proc.total"), r("kernel.uptime"), r("collector.fetch_ms")
    gone = m("NODATA.KERNEL")
    alive = f'nodata({ok},1m)=0 and count({ok},{gone},"eq","1")*{FAST}>=0.5*{gone}'
    pmda = "Look at its log in /var/log/pcp/pmcd/, then run systemctl restart pmcd."
    blind = alert("", "PCP atop: Kernel values are missing although pmcd answers", f"nodata({idle},{gone})=1 and {alive} and {mine}", "AVERAGE",
                  f"The linux module of pmcd has stopped: processors, memory, disks and network are no longer watched. {pmda}", f"Last idle time: {last1}%", scope="availability")
    # This one is not linked to COLLECTOR.ALERTS: only this template needs the proc module.
    alert("", "PCP atop: Process values are missing although pmcd answers", f"nodata({procs},{gone})=1 and {alive}", "WARNING",
          f"The proc module of pmcd has stopped: blocked and zombie processes and the largest consumers are no longer watched. {pmda}", f"Last number of processes: {last1}", scope="availability", depends=(blind,))
    slow = m("NODATA.SLOW")
    alert("", f"PCP atop: Slow values stopped arriving (nothing for {slow})", f"nodata({uptime},{slow})=1 and nodata({ok},1m)=0 and count({idle},{slow})*{FAST}>=0.5*{slow}", "WARNING",
          "Fast values still arrive, but the largest consumers of processor and memory and the speed of the links are unknown. Either atop-slow.metrics is missing from /etc/zabbix/pcp-profiles/, or reading every process takes longer than the timeout of Zabbix (3s by default): raise the timeout of the item.",
          f"Last uptime: {last1}", scope="availability", depends=(blind,))
    low, off = m("FAST.VALUES.MIN"), m("FAST.VALUES.OFF")
    shares = [f"count({ok},5m{s})*{FAST}/3" for s in ("", ":now-5m", ":now-10m")]
    alert("", f"PCP atop: Fast values have holes (<{low}% of the values for 15m)", " and ".join(f"{s}<{low} and {s}>={off}" for s in shares) + f" and {mine}", "WARNING",
          "The computer is running but values are lost regularly, so short events are missed. Either the network is poor (Wi-Fi, VPN), or pmcd waits for a slow module: it serves one request at a time. Find it with ps -eo time,args | grep pmda. systemctl restart pmcd often gives a normal speed back.",
          f"Last status: {last1}", recovery=f"{shares[0]}>={low}+2")
    ms, times = m("FETCH.SLOW.MS"), m("FETCH.SLOW.COUNT")
    alert("", f"PCP atop: pmcd is blocked again and again (>={times} readings over {ms}ms in 10m)", f'count({fetch},10m,"ge","{ms}")>={times} and {mine}', "WARNING",
          "A module of pmcd answers slowly and everybody waits for it. Values disappear once this takes longer than the timeout of Zabbix (3s by default). Find the module with the most processor time: ps -eo time,args | grep pmda. Then restart pmcd, or remove this module.",
          f"Last reading: {last1}", recovery=f'count({fetch},10m,"ge","{ms}")=0')
    lost = m("PMCD.LOST.MAX")
    alert("", f"PCP atop: pmcd keeps being lost (>={lost} times in 1h)", f"changecount({ok},1h)>={lost}*2 and changecount({ok},30m)>0 and {mine}", "WARNING",
          "pmcd stops and starts again and again, too briefly for the alert about an unreachable pmcd. Each time leaves a hole and resets the rates. Look at systemctl status pmcd, /var/log/pcp/pmcd/pmcd.log and pmcd.log.prev.",
          f"Status: {last1}", scope="availability", recovery=f"changecount({ok},30m)=0")

    def level(rule: str, name: str, key: str, window: str, limit: str, margin: str, priority: str, text: str, last: str, **kw) -> dict:
        """The average stays above a limit. The standard alerts want every single second above it, so one quiet second hides them."""
        ref = r(key)
        return alert(rule, name, f"avg({ref},{window})>{limit} and {lasted(ref, window)}", priority, text, last, recovery=f"avg({ref},5m)<={margin}*{limit}", **kw)

    # --- Pressure, processors, load
    top = " Look at the item Top 5 CPU consumers (average since each process started) and at top."
    limit = m("PSI.CPU.HIGH")
    starved = level("", f"PCP atop: Programs wait for a processor most of the time (>{limit}% for 15m)", "psi.cpu.some.60s", "15m", limit, "0.8", "AVERAGE",
                    "There is much more work than the processors can do, and everything is slow. Stop or delay a heavy job, lower its priority (nice), or move it elsewhere." + top, f"cpu.some: {last1}%")
    limit = m("PSI.IO.SOME.WARN")
    waiting = level("", f"PCP atop: Programs wait for storage most of the time (>{limit}% for 30m)", "psi.io.some.10s", "30m", limit, "0.7", "WARNING",
                    "Some programs are held up by a disk, a volume or a network share. The alerts about disks and volumes tell which one; iotop tells which program. A backup, a scrub or a large copy explains it.", f"io.some: {last1}%", depends=(psi_io,))
    limit = m("PSI.MEM.SOME.WARN")
    squeezed = level("", f"PCP atop: Programs are slowed down by the lack of memory (>{limit}% for 10m)", "psi.memory.some.10s", "10m", limit, "0.5", "WARNING",
                     "The kernel spends its time freeing memory, or reading again what it has just freed. It is the step before a computer that freezes. Close programs, starting with the item Top 5 memory consumers, or add memory.",
                     f"memory.some: {last1}%", scope="capacity", depends=(psi_mem, avail))
    limit = m("CPU.STEAL.WARN")
    level("", f"PCP atop: The hypervisor does not give enough processor time (steal >{limit}% for 15m)", "cpu.util.steal", "15m", limit, "0.7", "WARNING",
          "This virtual machine wants to work but its processors are given to others. Nothing can be corrected inside it: look at the load of the hypervisor, at the number of virtual processors it has sold, and at a limit set on this machine.", f"Steal: {last1}%")
    limit = m("CPU.INTR.WARN")
    level("", f"PCP atop: Interrupts take a lot of processor time (>{limit}% for 10m)", "cpu.util.intr", "10m", limit, "0.7", "WARNING",
          "A device or the network keeps the processors busy. Look at which line increases fast in /proc/interrupts and /proc/softirqs: network flood, faulty device or driver, interrupts all sent to one processor.", f"Interrupts: {last1}%")
    limit = m("CPU.WARN")
    level("", f"PCP atop: Processors have been busy for a long time (>{limit}% on average for 1h)", "cpu.util.total", "1h", limit, "0.8", "WARNING",
          "The standard alert wants every second above the limit, and a single quiet second hides it. If no long job is expected, a program is stuck in a loop." + top, f"Utilization: {last1}%", depends=(cpu, psi_cpu, starved))
    limit, load5, ncpu = m("LOAD.PER_CPU.HIGH"), r("load.5m"), r("hinv.ncpu")
    crowded = x.trigger_named(blocked["name"])
    many = alert("", f"PCP atop: Very many processes are blocked (>{m('PROC.BLOCKED.HIGH')} for 5m)", f"min({r('proc.blocked')},5m)>{m('PROC.BLOCKED.HIGH')} and {lasted(r('proc.blocked'), '5m')}", "AVERAGE",
                 "Programs pile up behind a disk, a volume or a network share that no longer answers, and cannot even be killed. List them with ps -eo state,wchan:30,args | grep ^D, then look at dmesg. Do not restart before you know what is stuck: data not written yet would be lost.",
                 f"Blocked: {last1}", scope="availability", recovery=f"max({r('proc.blocked')},2m)<{m('PROC.BLOCKED.HIGH')}/2")
    heavy = alert("", f"PCP atop: Load has stayed very high (>{limit} per processor for 15m)", f"min({load5},15m)>{limit}*last({ncpu}) and {present(ncpu, '1d')} and {lasted(load5, '15m')}", "AVERAGE",
                  "Far more programs want to work, or are blocked, than there are processors. If the processors are busy, find the program with top. If they are idle, programs are blocked by storage: ps -eo state,wchan:30,args | grep ^D.",
                  f"Load: {last1}, processors: {last2}", recovery=f"{absent(ncpu, '1d')} or last({load5})<=0.7*{limit}*last({ncpu})", depends=(starved, many, psi_io))
    sys_, limit = r(f"percpu.sys[{INST}]"), m("CORE.SYS.WARN", INST)
    kernel = level(CPU_RULE, f"PCP atop CPU [{INST}]: Processor only works for the kernel (>{limit}% for 10m)", f"percpu.sys[{INST}]", "10m", limit, "0.7", "WARNING",
                   "Something keeps one processor inside the kernel: a driver in a loop, a lock that everybody wants, memory being compacted. Look at perf top -C with the number of the processor, and at dmesg for soft lockup.", f"System: {last1}%", depends=(starved,))
    rest, limit, total = r(f"percpu.idle[{INST}]"), m("CORE.IDLE.MIN", INST), r("cpu.util.total")
    alert(CPU_RULE, f"PCP atop CPU [{INST}]: One processor is fully busy although the others are not (for 30m)",
          f"avg({rest},30m)<{limit} and {lasted(rest, '30m')} and avg({total},30m)<{m('CORE.TOTAL.MAX')}", "WARNING",
          "A program that uses only one processor is stuck in a loop or is too slow, and the total utilization hides it. Find it with ps -eo psr,pcpu,args --sort=-pcpu. For a processor reserved for a virtual machine, set {$ATOP.CORE.IDLE.MIN} to 0 with its name as context.",
          f"Idle: {last1}%, total utilization: {{ITEM.LASTVALUE3}}%", recovery=f"avg({rest},5m)>={limit}+10", depends=(kernel,))

    # --- Memory and processes
    hog, limit, memory = r(HOG), m("HOG.MEM.PCT.WARN"), r("mem.total")
    alert("", f"PCP atop: One process uses most of the memory (>{limit}% for 15m)", f"min({hog},15m)*100>{limit}*last({memory}) and {present(memory, '10m')} and count({hog},15m)*{m('SLOW.INTERVAL')}>=0.8*15m", "WARNING",
          "It may be a leak: the kernel will end up killing a program, not always this one. Its name is in the item Top 5 memory consumers. Look at the graph: memory that only goes up is a leak, restart the program. For a database or a virtual machine sized that way, raise the limit.",
          f"Largest process: {last1}, memory of the computer: {last2}", scope="capacity", recovery=f"{absent(memory, '10m')} or last({hog})*100<=({limit}-5)*last({memory})", depends=(avail, psi_mem))
    d, least, time_ = r("proc.blocked"), m("PROC.STUCK.MIN"), m("PROC.STUCK.TIME")
    stuck = alert("", f"PCP atop: Processes have been blocked without a break for {time_}", f"min({d},{time_})>={least} and {lasted(d, time_)}", "WARNING",
                  "At least one program waits for a device or a share that does not answer, and cannot be killed. List them with ps -eo state,wchan:30,args | grep ^D. Usual reasons: NFS server that is gone, dying disk, driver. A server whose disks never rest can show this without any fault: raise {$ATOP.PROC.STUCK.MIN}.",
                  f"Blocked: {last1}", scope="availability", recovery=f"max({d},2m)<{least}", depends=(many, blocked, psi_io, waiting))
    z, limit = r("proc.defunct"), m("PROC.ZOMBIE.HIGH")
    crowd = alert("", f"PCP atop: Zombie processes fill the process table (>{limit} for 10m)", f"min({z},10m)>{limit} and {lasted(z, '10m')}", "WARNING",
                  "A program does not collect the end of its children. Once the process table is full, nothing can be started any more, not even a login. Find the parent with ps -eo state,ppid,comm | grep ^Z and restart it: killing the zombies does nothing.",
                  f"Zombies: {last1}", scope="capacity", recovery=f"max({z},2m)<0.7*{limit}")
    limit = m("PROC.GROWTH.MAX")
    alert("", f"PCP atop: The number of processes grows quickly (>{limit} more in 1h)", f"min({procs},5m)-min({procs},1h)>{limit} and {present(procs, '5m')} and {lasted(procs, '1h')}", "WARNING",
          "A program or a scheduled job starts processes that never end. New ones will be refused once the limit is reached. Count them by name: ps -eo comm | sort | uniq -c | sort -n | tail.",
          f"Processes: {last1}", scope="capacity", recovery=f"last({procs})-min({procs},1h)<=0.5*{limit}", depends=(crowd,))

    # --- NFS
    again, calls = r("rpc.client.retrans"), r("rpc.client.ops")
    alert("", f"PCP atop: NFS servers answer too late or not at all (>={m('NFS.CLIENT.RETRANS.PCT')}% of the requests sent again in 15m)",
          f"sum({again},15m)*{FAST}>={m('NFS.CLIENT.RETRANS.MIN')} and sum({again},15m)*100>={m('NFS.CLIENT.RETRANS.PCT')}*sum({calls},15m) and sum({again},10m)*{FAST}>=1 and {present(calls, '15m')} and {lasted(again, '15m')}", "AVERAGE",
          "This computer sends NFS requests again because no answer came. Programs that use the share are frozen, and a session can be too. The counter covers all the shares: find the one that does not answer with nfsstat -m and ping. It closes about 10 minutes after the return of the server.",
          f"Sent again per second: {last1}, requests per second: {{ITEM.LASTVALUE3}}", scope="availability", recovery=f"sum({again},10m)*{FAST}<1")
    errors, served = r("rpc.server.errors"), r("rpc.server.ops")
    alert("", f"PCP atop: This NFS server refuses requests (>={m('NFS.SERVER.ERRORS.PCT')}% in 10m)",
          f"sum({errors},10m)*{FAST}>={m('NFS.SERVER.ERRORS.MIN')} and sum({errors},10m)*100>={m('NFS.SERVER.ERRORS.PCT')}*sum({served},10m) and {present(served, '10m')} and {lasted(errors, '10m')}", "WARNING",
          "The server throws requests away before reading them: client that is not allowed, wrong or expired identity (Kerberos), damaged or unknown request. Look at the log of the kernel and at exportfs -v; nfsstat -s gives the reason (badauth, badclnt, badfmt).",
          f"Refused per second: {last1}, requests per second: {{ITEM.LASTVALUE3}}", scope="availability", recovery=f"sum({errors},10m)*{FAST}<0.5*{m('NFS.SERVER.ERRORS.MIN')}")

    # --- Disks. A second without any request has a latency of 0: only the seconds at work are counted.
    def quoted(limit: str) -> str:
        """A macro with a context inside a quoted parameter."""
        return limit.replace('"', '\\"')

    def slowly(ref: str, limit: str) -> str:
        late = f'count({ref},10m,"gt","{quoted(limit)}")'
        return f'{late}*{FAST}>=60 and {late}>=0.5*count({ref},10m,"gt","0") and {lasted(ref, "10m")}'

    def smooth(ref: str, limit: str) -> str:
        return f'count({ref},10m,"gt","{quoted(limit)}")*{FAST}<20'

    for rule, word, kind, severity, busy in ((DISK_RULE, "Disk", "disk", "HIGH", f"min({r(f'disk.inflight[{INST}]')},{{t}})>0 and {present(r(f'disk.inflight[{INST}]'), '{t}')}"), (DM_RULE, "DM", "dm", "AVERAGE", f"min({r(f'dm.util[{INST}]')},{{t}})>=99 and {present(r(f'dm.util[{INST}]'), '{t}')}")):
        reads, writes, t = r(f"{kind}.read_iops[{INST}]"), r(f"{kind}.write_iops[{INST}]"), m("DISK.STUCK.TIME", INST)
        frozen = alert(rule, f"PCP atop {word} [{INST}]: Requests are waiting and none completes (for {t})", f"{busy.replace("{t}", t)} and max({reads},{t})=0 and max({writes},{t})=0 and {lasted(reads, t)}", severity,
                       ("The disk no longer answers, and the programs that use it are frozen. Look at dmesg for timeouts and resets, then at the cable, the controller and the disk. Save what can be saved from elsewhere before you restart."
                        if kind == "disk" else "The volume no longer answers. If the disk below it is announced too, start with it. Otherwise look at lvs (a thin pool that is full keeps the writes waiting) and at dmsetup status."),
                       f"{'Waiting requests' if kind == 'disk' else 'Busy'}: {last1}{'' if kind == 'disk' else '%'}, reads per second: {last2}", scope="availability", recovery=f"max({reads},1m)+max({writes},1m)>0 or max({r(f'{kind}.util[{INST}]')},1m)=0")
        if kind == "disk":
            read, write = r(f"disk.r_await[{INST}]"), r(f"disk.w_await[{INST}]")
            high, warn, slow_w = m("DISK.READ.MS.HIGH", INST), m("DISK.READ.MS.WARN", INST), m("DISK.WRITE.MS.WARN", INST)
            dying = alert(rule, f"PCP atop Disk [{INST}]: Reads are extremely slow (>{high}ms)", slowly(read, high), "AVERAGE",
                          "A healthy disk never takes that long for most of its reads: it probably tries damaged sectors again and again. Check the backup, then look at dmesg and at smartctl -a. A USB stick or a shingled hard disk (SMR) can do it during a large copy.",
                          f"Last read: {last1}", recovery=smooth(read, high), depends=(frozen,))
            tired = alert(rule, f"PCP atop Disk [{INST}]: Reads are slow (>{warn}ms)", slowly(read, warn), "WARNING",
                          "Opening files and programs is slow. Either the disk has too much to do (iotop tells for whom), or it is wearing out: look at smartctl -a and compare with the same disk elsewhere. Raise the limit for a USB disk.",
                          f"Last read: {last1}", recovery=smooth(read, warn), depends=(dying, frozen))
            late = alert(rule, f"PCP atop Disk [{INST}]: Writes are slow (>{slow_w}ms)", slowly(write, slow_w), "WARNING",
                         "Programs that wait for their data to be safe are held up, and what is not written yet would be lost by a power cut. Usual reasons: SSD without free blocks (run fstrim), SMR disk, disabled write cache, RAID being rebuilt.",
                         f"Last write: {last1}", recovery=smooth(write, slow_w), depends=(dying, frozen))
            busy_std = next(v for n, v in std.items() if "Utilization high" in n)
            limit = m("DISK.UTIL.LONG.WARN", INST)
            level(rule, f"PCP atop Disk [{INST}]: Disk has been busy for a long time (>{limit}% on average for 1h)", f"disk.util[{INST}]", "1h", limit, "0.8", "WARNING",
                  "The standard alert wants every second above the limit, and a single quiet second hides it. Find the program with iotop. A scrub, a RAID check or a backup explains it. An NVMe drive can show 100% and still have room: look at its latency.",
                  f"Busy: {last1}%", depends=(busy_std, tired, late, dying, frozen))
            before, limit = (frozen, dying, tired, late), m("DISK.QUEUE.WARN", INST)
        else:
            await_, limit = r(f"dm.await[{INST}]"), m("DM.AWAIT.WARN", INST)
            late = alert(rule, f"PCP atop DM [{INST}]: Volume is slow (>{limit}ms per request)", slowly(await_, limit), "WARNING",
                         "Requests on this logical or encrypted volume take too long. If the disk below it is announced too, start with it. Otherwise the volume itself is the reason: snapshot that has become large, thin pool almost full (lvs), limit set on a virtual machine.",
                         f"Last request: {last1}", recovery=smooth(await_, limit), depends=(frozen,))
            before, limit = (frozen, late), m("DM.QUEUE.WARN", INST)
        level(rule, f"PCP atop {word} [{INST}]: Requests pile up (more than {limit} in the queue for 15m)", f"{kind}.avg_qlen[{INST}]", "15m", limit, "0.7", "WARNING",
              "More requests arrive than can be served, although each one is still fast enough not to be announced. Find the program with iotop, and spread or delay the work. Raise the limit for a fast drive or an array that is meant to work like this.",
              f"Queue: {last1}", depends=before)

    # --- Network
    nic = f"PCP atop NIC [{INST}]"
    bad_std, drop_std = (next(v for n, v in std.items() if s in n) for s in ("Interface errors", "Packet drops"))
    rx, tx = r(f"net.in.errors[{INST}]"), r(f"net.out.errors[{INST}]")
    limit = m("NET.ERRORS.MAX", INST)
    alert(NET_RULE, f"{nic}: Damaged frames keep coming back (>={limit} in 1h)", f"(sum({rx},1h)+sum({tx},1h))*{FAST}>={limit} and (sum({rx},15m)+sum({tx},15m))*{FAST}>=0.05*{limit}", "WARNING",
          "The standard alert wants errors at every second for a minute; a bad link gives them in bursts. Change the cable, then the port or the module, and look at ethtool -S.",
          f"Received: {last1}/s, sent: {last2}/s", recovery=f"(sum({rx},15m)+sum({tx},15m))*{FAST}<0.05*{limit}", depends=(bad_std,))
    lost_in, lost_out, packets = r(f"net.in.drops[{INST}]"), r(f"net.out.drops[{INST}]"), f"(sum({r(f'net.in.pps[{INST}]')},15m)+sum({r(f'net.out.pps[{INST}]')},15m))"
    dropped, recent = f"(sum({lost_in},15m)+sum({lost_out},15m))", f"(sum({lost_in},5m)+sum({lost_out},5m))*{FAST}"
    limit = m("NET.DROPS.PCT", INST)
    alert(NET_RULE, f"{nic}: Packets are lost (>={limit}% for 15m)", f"{dropped}*{FAST}>={m('NET.DROPS.MIN', INST)} and {dropped}*100>={limit}*{packets} and {recent}>=0.1*{m('NET.DROPS.MIN', INST)} and {lasted(lost_in, '15m')}", "WARNING",
          "The computer throws packets away because it does not take them fast enough: transfers slow down. Look at ethtool -S and at ethtool -g (raise the size of the rings), and at the interrupts. Packets of an unknown protocol are counted too: raise the limit if a switch sends some all the time.",
          f"Received: {last1}/s, sent: {last2}/s", recovery=f"{recent}<0.1*{m('NET.DROPS.MIN', INST)}", depends=(drop_std,))
    speed, limit, floor = r(f"net.speed[{INST}]"), m("NET.FULL.PCT", INST), m("NET.FULL.MIN")
    down_, up = r(f"net.in.bps[{INST}]"), r(f"net.out.bps[{INST}]")
    # Without any value of the speed (Wi-Fi), last(speed) is unknown: present() makes the whole expression 0.
    full = [f"(avg({b},15m)>{floor} and avg({b},15m)*100>{limit}*last({speed}) and last({speed})>0 and {present(speed, '10m')} and {lasted(b, '15m')})" for b in (down_, up)]
    alert(NET_RULE, f"{nic}: Link is full (>{limit}% of its speed for 15m)", " or ".join(full), "WARNING",
          "Everything that uses this link slows down. Find the program with iftop or nethogs. If a copy or a backup is expected, limit its rate or move it to the night. A gigabit card that works at 100 Mbit/s is quickly full: look at ethtool and at the cable.",
          f"Received: {last1}, speed: {{ITEM.LASTVALUE3}}", scope="capacity", recovery=f"{absent(speed, '10m')} or (avg({down_},5m)*100<=({limit}-15)*last({speed}) and avg({up},5m)*100<=({limit}-15)*last({speed}))")
    link, limit = r(f"net.running[{INST}]"), m("NET.FLAPS.MAX", INST)
    alert(NET_RULE, f"{nic}: Link keeps going down (>={limit} times in 1h)", f"changecount({link},1h)>={limit}*2 and changecount({link},30m)>0", "WARNING",
          "The link is lost for a moment and comes back, and each time cuts the connections. Change the cable or the module, then try another port of the switch. For a wireless card, look at the signal and at the energy saving.",
          f"Link: {last1}", scope="availability", recovery=f"changecount({link},30m)=0")

    # --- One cause, one alert
    for t, masters in ((psi_mem, (avail,)), (swap, (avail, psi_mem, squeezed)), (iowait, (psi_io, waiting)), (blocked, (many, psi_io, waiting)), (psi_cpu, (starved,)),
                       (cpu, (psi_cpu, starved)), (load, (heavy, cpu, psi_cpu, starved, psi_io, many, blocked)), (zombies, (crowd,)),
                       (next(v for n, v in std.items() if "Latency await" in n), "disk"), (next(v for n, v in std.items() if "Utilization high" in n), "util")):
        if isinstance(masters, str):
            on_disk = [p for p in rules[DISK_RULE]["trigger_prototypes"] + [q for i in rules[DISK_RULE]["item_prototypes"] for q in i.get("trigger_prototypes", [])]]
            words = ("none completes", "extremely slow", "Reads are slow", "Writes are slow") + (("Latency await",) if masters == "util" else ())
            masters = tuple(p for p in on_disk if any(w in p["name"] for w in words))
        t.setdefault("dependencies", []).extend(extend.dependency(p) for p in masters)
    everything = {t["name"]: t for t in x.triggers()} | {t["name"]: t for d in rules.values() for t in d.get("trigger_prototypes", []) + [q for i in d["item_prototypes"] for q in i.get("trigger_prototypes", [])]}
    for t in everything.values():  # the expressions were changed after the dependencies were written
        if "dependencies" in t:
            t["dependencies"] = [extend.dependency(everything[dep["name"]]) for dep in t["dependencies"]]
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
