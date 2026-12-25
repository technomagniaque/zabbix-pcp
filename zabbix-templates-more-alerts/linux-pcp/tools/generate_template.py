#!/usr/bin/env python3
"""Build the extended alerts version of the Linux PCP template from the standard one (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

No item is added: every alert reads values that pcp2zabbix and pcp-lld-publisher already send.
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
FILES = ["template_linux_pcp_pcp2zabbix.yaml"]
NVME, JBD2 = "{#PCP.NVME}", "{#PCP.JBD2}"

MACROS = [
    ("INTERVAL.FAST", "1", "Interval of pcp2zabbix@fast in seconds, as a plain number. Change it if fast.conf uses another one."),
    ("FAST.VALUES.MIN", "94", "Average threshold for the share of the expected fast values received, in %."),
    ("RESTARTS.MAX", "3", "Average threshold for the number of times the collector services stopped and started again within 1 hour."),
    ("OOM.MAX", "3", "High threshold for the number of processes killed within 1 hour because memory ran out."),
    ("PAGETABLES.MAX", "10", "Warning threshold for the memory used by page tables, in % of the RAM."),
    ("SLAB.UNRECLAIMABLE.MAX", "25", "Warning threshold for the kernel memory that cannot be freed, in % of the RAM."),
    ("SHMEM.MAX", "50", "Average threshold for shared memory and tmpfs, in % of the RAM."),
    ("RECLAIM.SCAN.MIN", "1000", "Pages scanned per second under which the efficiency of memory reclaim is not judged."),
    ("RECLAIM.MIN", "30", "Average threshold for the share of the scanned pages that could be freed, in %."),
    ("WRITEBACK.MAX", "1M", "Warning threshold for the data being written that never falls under this size for 10 minutes."),
    ("DIRTY.MAX", "15", "Warning threshold for the data not written to disk yet, in % of the RAM. The kernel starts to write at 10 and blocks the programs at 20 by default."),
    ("ZSWAP.LIMIT.MAX", "0.1", "Warning threshold for the times per second that the zswap pool is full, over 10 minutes."),
    ("ZSWAP.REJECT.MAX", "1", "Warning threshold for the pages per second that zswap could not store, over 10 minutes."),
    ("TCP.LISTENDROPS.BURST.MAX", "30", "Warning threshold for the number of TCP connections refused within 10 minutes."),
    ("TCP.CLOSE_WAIT.MAX", "100", "Warning threshold for the connections that a local program does not close."),
    ("TCP.TIME_WAIT.MAX", "20000", "Warning threshold for the connections in TIME_WAIT. A client has about 28000 local ports for each destination."),
    ("TCP.ESTABLISHED.USUAL", "50", "Usual number of connections under which their sudden loss is not watched."),
    ("TCP.ESTABLISHED.MIN", "10", "Average threshold for the connections left, in % of the hour before."),
    ("FORKS.MAX", "300", "Warning threshold for the processes created per second, over 10 minutes."),
    ("JBD2.COMMITS.MAX", "100", "Warning threshold for the journal transactions per second, over 1 hour. Accepts the journal name as context."),
    ("JBD2.NODATA", "10m", "Time without values of a journal, seen within the last day, before the alert. Accepts the journal name as context."),
    ("NVME.NODATA", "15m", "Time without SMART values of an NVMe drive, seen within the last day, before the alert. Keep it above {$PCP.NODATA.SLOW}."),
    ("NVME.EVENT.WINDOW", "1d", "Period in which new media errors and unsafe shutdowns are looked for."),
    ("NVME.WEAR.MAX.CRIT", "100", "High threshold for the NVMe endurance used, in %. It can exceed 100."),
    ("NVME.WEAR.WINDOW", "168h", "Period in which the speed of NVMe wear is measured, from the hourly trends. Write it in hours, never in days: Zabbix would not evaluate the alert."),
    ("NVME.WEAR.SPEED.MAX", "2", "Warning threshold for the endurance used within {$PCP.NVME.WEAR.WINDOW}, in points of %."),
    ("NVME.SPARE.WINDOW", "168h", "Period in which the loss of NVMe spare blocks is measured, from the hourly trends. Write it in hours, never in days: Zabbix would not evaluate the alert."),
    ("NVME.SPARE.DROP.MAX", "3", "Warning threshold for the spare blocks lost within {$PCP.NVME.SPARE.WINDOW}, in points of %."),
]


def m(name: str, context: str = "") -> str:
    return "{$PCP." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("linux-pcp", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    rules = {d["key"]: d for d in x.tpl["discovery_rules"]}
    nodes = {i["key"]: i for i in x.tpl["items"]} | {i["key"]: i for d in rules.values() for i in d["item_prototypes"]}
    last1, last2 = "{ITEM.LASTVALUE1}", "{ITEM.LASTVALUE2}"

    def r(key: str) -> str:
        if f"pcp.{key}" not in nodes:
            raise KeyError(key)
        return x.ref(f"pcp.{key}")

    def standard(name: str) -> dict:
        found = [t for n in nodes.values() for t in n.get("triggers", []) + n.get("trigger_prototypes", []) if t["name"].startswith(name)]
        if len(found) != 1:
            raise KeyError(name)
        return found[0]

    def alert(rule: str, name: str, expression: str, priority: str, text: str, last: str, *, depends: tuple[dict, ...] = (), **kw) -> dict:
        used = re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or ""))
        t = x.trigger(name, expression, priority, text, opdata=last, depends=depends, **kw)
        kind = "trigger_prototypes" if rule else "triggers"
        home = nodes[used[0]] if len(set(used)) == 1 else rules[rule] if rule else x.export
        home.setdefault(kind, []).append(t)
        return t

    def silence(name: str, by: dict) -> None:
        """The standard alert ``name`` waits for the added one, more precise or more serious, about the same cause."""
        t = standard(name)
        t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    # --- Collector
    switches, alive = r("kernel.all.pswitch"), r("vfs.inodes.count")
    no_fast, no_pmcd, no_slow = standard("PCP fast telemetry"), standard("PCP pmcd service"), standard("PCP pcp2zabbix@slow")
    alert("", f"PCP slow telemetry (30s) stopped arriving (nothing for {m('NODATA.SLOW')})", f"nodata({alive},{m('NODATA.SLOW')})=1", "WARNING",
          "The slow metrics are not received, although their service is said to be active: memory, out of memory kills and SMART are no longer watched. Look at journalctl -u pcp2zabbix@slow, then restart this service.",
          f"Last value: {last1}", depends=(no_pmcd, no_slow))

    def share(shift: str) -> str:
        return f"count({switches},5m{shift})*{m('INTERVAL.FAST')}/3"

    low, shifts = m("FAST.VALUES.MIN"), ("", ":now-5m", ":now-10m")
    alert("", f"PCP fast telemetry has holes (<{low}% of the values for 15m)",
          " and ".join(f"{share(s)}<{low}" for s in shifts) + " and " + " and ".join(f"{share(s)}>0" for s in shifts[1:]), "AVERAGE",
          "Values are lost regularly, so graphs and alerts miss short events. pmcd serves one request at a time: a slow module blocks everybody. Find it with ps -eo time,rss,args | grep pmda, and look at the load of the host. systemctl restart pmcd often gives a normal speed back.",
          f"Last value: {last1}", recovery=f"{share('')}>={low}+2", depends=(no_fast,))  # which itself waits for pmcd
    alert("", "PCP counters are frozen (no context switch for 5m)", f"max({switches},5m)=0 and count({switches},5m)*{m('INTERVAL.FAST')}/3>=50", "AVERAGE",
          "A running system always switches tasks. pmcd still answers, but its linux module gives the same values again and again: no alert of this template can be trusted. Run systemctl restart pmcd.",
          f"Context switches: {last1}", depends=(no_fast,))  # which itself waits for pmcd
    services = [r(f"exporter.{s}.active") for s in ("pmcd", "fast", "slow")]
    recent = "(" + "+".join(f"changecount({s},30m)" for s in services) + ")"
    alert("", f"PCP collector services keep restarting (>={m('RESTARTS.MAX')} times in 1h)",
          f"({' + '.join(f'changecount({s},1h)' for s in services)})/2>={m('RESTARTS.MAX')}".replace(" + ", "+") + f" and {recent}>0", "AVERAGE",
          "pmcd, pcp2zabbix@fast or pcp2zabbix@slow stops and starts again and again. The state is read every 30 seconds, so there are probably more restarts than counted. Look at systemctl status and journalctl -u of the three services.",
          "pmcd: {ITEM.LASTVALUE1}, fast: {ITEM.LASTVALUE2}, slow: {ITEM.LASTVALUE3}", recovery=f"{recent}=0")

    # --- Memory
    kills = r("linux.pcp.oom_kill_total")
    # last() - min() and not max() - min(): the counter goes back to 0 at each boot.
    silence("Kernel OOM kill detected", alert(
        "", f"Memory: Processes are killed again and again (>={m('OOM.MAX')} in 1h)", f"last({kills})-min({kills},1h)>={m('OOM.MAX')}", "HIGH",
        "Killing one process was not enough: memory runs out again. Find the victims with journalctl -k -g 'Killed process', then the program that grows with ps -eo rss,args --sort=-rss, and stop it or limit it (MemoryMax in its systemd unit).",
        f"Kills since boot: {last1}"))
    slab, percent = r("linux.pcp.mem.slab_bytes"), r("linux.pcp.mem.slab_pct")

    def memory(key: str, window: str, macro: str, compare: str = ">", margin: str = "") -> str:
        """Share of the RAM of an item in bytes: the template has no item for the RAM, but the slab is known in bytes and in %."""
        return f"avg({r(key)},{window})*avg({percent},{window}){compare}{m(macro)}{margin}*avg({slab},{window})"

    alert("", f"Memory: Page tables use too much memory (>{m('PAGETABLES.MAX')}% of the RAM for 30m)", memory("linux.pcp.mem.pagetables_bytes", "30m", "PAGETABLES.MAX"), "WARNING",
          "Many processes map the same large memory, each with its own tables: typical of a database without huge pages. Use huge pages (huge_pages in PostgreSQL) or fewer connections. grep VmPTE /proc/*/status gives the processes.",
          f"Page tables: {last1}", scope="performance", recovery=memory("linux.pcp.mem.pagetables_bytes", "30m", "PAGETABLES.MAX", "<", "*0.8"))
    alert("", f"Memory: The kernel holds too much memory (>{m('SLAB.UNRECLAIMABLE.MAX')}% of the RAM for 1h)", memory("linux.pcp.mem.slab_unreclaimable_bytes", "1h", "SLAB.UNRECLAIMABLE.MAX"), "WARNING",
          "This memory belongs to no process and cannot be freed on demand: probably a leak in a kernel module or driver. slabtop -s c gives the cache concerned. Only a restart gives leaked memory back. Raise the limit if this is normal, for example with a large ZFS cache.",
          f"Unreclaimable: {last1}", scope="capacity", recovery=memory("linux.pcp.mem.slab_unreclaimable_bytes", "1h", "SLAB.UNRECLAIMABLE.MAX", "<", "*0.8"))
    alert("", f"Memory: Files in memory take too much space (>{m('SHMEM.MAX')}% of the RAM for 10m)", memory("linux.pcp.mem.shmem_bytes", "10m", "SHMEM.MAX"), "AVERAGE",
          "Files in a tmpfs (/tmp, /dev/shm, /run) or shared memory fill the RAM, containers included. The kernel cannot free them, so it will kill processes instead. Look at df -h -t tmpfs and ipcs -m, and move large files to a disk. Raise the limit for a database with a large shared memory.",
          f"Shared memory and tmpfs: {last1}", scope="capacity", recovery=memory("linux.pcp.mem.shmem_bytes", "10m", "SHMEM.MAX", "<", "*0.9"))
    scan, steal = r("mem.vmstat.pgscan_kswapd"), r("mem.vmstat.pgsteal_kswapd")
    alert("", f"Memory: The kernel hardly finds memory to free (<{m('RECLAIM.MIN')}% of the pages scanned for 10m)",
          f"avg({scan},10m)>{m('RECLAIM.SCAN.MIN')} and avg({steal},10m)*100<{m('RECLAIM.MIN')}*avg({scan},10m)", "AVERAGE",
          "The kernel looks for memory and most pages are in use: the host is about to become very slow, then to kill processes. Find the largest programs with ps -eo rss,args --sort=-rss and stop or move one.",
          f"Scanned: {last1}, freed: {last2}", scope="performance",
          recovery=f"avg({scan},10m)<{m('RECLAIM.SCAN.MIN')}*0.8 or avg({steal},10m)*100>({m('RECLAIM.MIN')}+10)*avg({scan},10m)")
    writeback, dirty = r("linux.pcp.mem.writeback_bytes"), r("linux.pcp.mem.dirty_bytes")
    stuck = alert("", f"Memory: Writes do not reach the disk (>{m('WRITEBACK.MAX')} waiting for 10m)", f"min({writeback},10m)>{m('WRITEBACK.MAX')}", "WARNING",
                  "Data being written never finishes: a disk or a network share hangs, or the disk has more work than it can do. Look at dmesg, at iostat -x 1 and at the network mounts (findmnt -t nfs4,cifs).",
                  f"Being written: {last1}", scope="performance", recovery=f"min({writeback},5m)<{m('WRITEBACK.MAX')}*0.5")
    alert("", f"Memory: A lot of data is not on disk yet (>{m('DIRTY.MAX')}% of the RAM for 15m)", f"min({dirty},15m)*avg({percent},15m)>{m('DIRTY.MAX')}*avg({slab},15m)", "WARNING",
          "A power cut or a crash now would lose this data, and stopping the host will take long. A program writes faster than the disk. Find it with iotop or pidstat -d 1. Lower vm.dirty_bytes and vm.dirty_background_bytes if this is usual.",
          f"Not written: {last1}", scope="performance", recovery=memory("linux.pcp.mem.dirty_bytes", "5m", "DIRTY.MAX", "<", "*0.8"), depends=(stuck,))
    limit, failed, refused = r("zswap.pool_limit_hit"), r("zswap.reject_alloc_fail"), r("zswap.reject_reclaim_fail")
    full = alert("", f"Zswap: The compressed pool is full (>{m('ZSWAP.LIMIT.MAX')} times/s for 10m)", f"avg({limit},10m)>{m('ZSWAP.LIMIT.MAX')}", "WARNING",
                 "Pages now go to the swap disk, much slower. The host needs more memory than it has: find the largest programs. If memory is left, raise /sys/module/zswap/parameters/max_pool_percent.",
                 f"Limit reached: {last1}", scope="capacity", recovery=f"avg({limit},10m)<{m('ZSWAP.LIMIT.MAX')}*0.5")
    alert("", f"Zswap: Pages cannot be stored (>{m('ZSWAP.REJECT.MAX')}/s for 10m)", f"avg({failed},10m)+avg({refused},10m)>{m('ZSWAP.REJECT.MAX')}", "WARNING",
          "zswap finds no memory for its pool, or cannot move old pages to the swap disk. Check that a swap device is active and not full (swapon --show), and which program takes the memory.",
          f"Allocation failures: {last1}, reclaim failures: {last2}", scope="performance",
          recovery=f"avg({failed},10m)+avg({refused},10m)<{m('ZSWAP.REJECT.MAX')}*0.5", depends=(full,))

    # --- TCP and processes
    drops = r("network.tcp.listendrops")
    alert("", f"TCP: Connections are refused in bursts (>{m('TCP.LISTENDROPS.BURST.MAX')} in 10m)", f"avg({drops},10m)*600>{m('TCP.LISTENDROPS.BURST.MAX')}", "WARNING",
          "A local service does not accept its connections fast enough at times: its clients wait or fail. ss -ltn shows the full queue (Recv-Q above Send-Q). Raise the backlog of the service and net.core.somaxconn, or give it more workers.",
          f"Now: {last1}", scope="performance", recovery=f"avg({drops},10m)*600<{m('TCP.LISTENDROPS.BURST.MAX')}*0.5", depends=(standard("TCP listen queue drops"),))
    leaking, waiting, connected = (r(f"network.tcpconn.{s}") for s in ("close_wait", "time_wait", "established"))
    alert("", f"TCP: A program does not close its connections (>{m('TCP.CLOSE_WAIT.MAX')} in CLOSE_WAIT for 30m)", f"min({leaking},30m)>{m('TCP.CLOSE_WAIT.MAX')}", "WARNING",
          "The other side has left and the local program keeps the connection open: it is stuck or has a bug, and will run out of file descriptors. ss -tnp state close-wait gives the program. Restart it.",
          f"CLOSE_WAIT: {last1}", scope="performance", recovery=f"max({leaking},5m)<{m('TCP.CLOSE_WAIT.MAX')}*0.8")
    alert("", f"TCP: Local ports may run out (>{m('TCP.TIME_WAIT.MAX')} in TIME_WAIT for 10m)", f"min({waiting},10m)>{m('TCP.TIME_WAIT.MAX')}", "WARNING",
          "Programs open and close connections very fast. Once the local ports toward one destination are used up, new connections fail. ss -tn state time-wait gives the destination. Use persistent connections or a connection pool.",
          f"TIME_WAIT: {last1}", scope="capacity", recovery=f"max({waiting},5m)<{m('TCP.TIME_WAIT.MAX')}*0.8")
    usual = f"avg({connected},1h:now-10m)"
    alert("", f"TCP: Almost all connections were lost (<{m('TCP.ESTABLISHED.MIN')}% of the hour before)",
          f"{usual}>{m('TCP.ESTABLISHED.USUAL')} and avg({connected},5m)*100<{m('TCP.ESTABLISHED.MIN')}*{usual}", "AVERAGE",
          "Clients or services left at the same time: service stopped, network or firewall change, link down. Look at the services and at the network. Closes when they come back, or when this has become the usual number.",
          f"Connections: {last1}", recovery=f"{usual}<={m('TCP.ESTABLISHED.USUAL')} or avg({connected},5m)*100>({m('TCP.ESTABLISHED.MIN')}+10)*{usual}")
    forks = r("kernel.all.sysfork")
    alert("", f"Kernel: Too many processes are created (>{m('FORKS.MAX')}/s for 10m)", f"avg({forks},10m)>{m('FORKS.MAX')}", "WARNING",
          "A script runs in a loop, or a service crashes and starts again without a pause. systemctl list-units --state=activating, or execsnoop, shows it. Raise the limit on a host that compiles software.",
          f"Processes created: {last1}", scope="performance", recovery=f"avg({forks},10m)<{m('FORKS.MAX')}*0.8")

    # --- ext4 journals
    rule, commits = "pcp.jbd2.discovery", r(f"jbd2.transaction.count[{JBD2}]")
    maximum, delay = m("JBD2.COMMITS.MAX", JBD2), m("JBD2.NODATA", JBD2)
    alert(rule, f"Journal {JBD2}: A program forces writes all the time (>{maximum} transactions/s for 1h)", f"avg({commits},1h)>{maximum}", "WARNING",
          "Each transaction waits for the disk: this slows down the other programs and wears out an SSD. Find the program with iotop -o or pidstat -d 1. A database should group its commits. Raise the limit for this journal if this is normal.",
          f"Transactions: {last1}", scope="performance", recovery=f"avg({commits},1h)<{maximum}*0.8")
    alert(rule, f"Journal {JBD2}: The file system is no longer there (no value for {delay})",
          f"nodata({commits},{delay})=1 and nodata({commits},1d)=0 and nodata({switches},{m('NODATA.FAST')})=0", "AVERAGE",
          "This ext4 file system was mounted within the last day and is not any more, although PCP works: disk lost, or volume unmounted. Programs may now write in the empty folder below. Look at findmnt, lsblk and dmesg. If it was done on purpose, close the problem by hand; it also closes after 24 hours.",
          f"Last value: {last1}", manual_close=True)

    # --- NVMe
    rule = "pcp.nvme.discovery"
    s = {k: r(f"smart.nvme_attributes.{k}[{NVME}]") for k in
         ("critical_warning", "media_and_data_integrity_errors", "unsafe_shutdowns", "available_spare", "percentage_used", "composite_temperature")}
    warning, errors, unsafe, spare, wear, temperature = s.values()
    window = m("NVME.EVENT.WINDOW")
    silence("NVMe SMART critical warning", alert(
        rule, f"NVMe {NVME}: The drive no longer accepts writes", f"bitand(last({warning}),8)=8", "DISASTER",
        "The drive has put itself in read-only mode to protect its data (bit 3 of critical_warning). Everything that writes on it fails. Copy the data now, then replace the drive. Do not restart the host before the copy: the drive may not come back.",
        f"Flags: {last1}"))
    silence("NVMe SMART media integrity errors", alert(
        rule, f"NVMe {NVME}: Media errors are increasing (new ones within {window})", f"last({errors})-min({errors},{window})>0", "HIGH",
        "The drive could not read back some data without error, and it happens again now: data is being lost. Check the backups, look at dmesg for the files concerned, and replace the drive.",
        f"Errors: {last1}"))
    alert(rule, f"NVMe {NVME}: Power was lost without warning (within {window})", f"last({unsafe})-min({unsafe},{window})>0", "WARNING",
          "The drive was not told to stop before it lost power: power cut, host crash, forced power off, or drive that disconnects by itself. If the host did not restart (uptime), suspect the drive, its slot or its power supply. Otherwise look for the reason of the crash and check the file systems.",
          f"Unsafe shutdowns: {last1}")
    # Trends and not history: 7 days of values every 30s would fill the value cache of the server.
    # trendcount() first: without it the trigger is in the unknown state until the first hourly trend exists.
    alert(rule, f"NVMe {NVME}: Spare blocks are being used up (>={m('NVME.SPARE.DROP.MAX')} points in {m('NVME.SPARE.WINDOW')})",
          f"trendcount({spare},{m('NVME.SPARE.WINDOW')}:now/h)>0 and trendmax({spare},{m('NVME.SPARE.WINDOW')}:now/h)-last({spare})>={m('NVME.SPARE.DROP.MAX')}", "WARNING",
          "The drive replaces memory blocks that fail, and more of them fail now. It is an early sign, long before the limit. Check the backups and plan a replacement.",
          f"Spare: {last1}", scope="capacity")
    silence("NVMe wear >=", alert(
        rule, f"NVMe {NVME}: The rated endurance is exceeded (>={m('NVME.WEAR.MAX.CRIT')}%)", f"last({wear})>={m('NVME.WEAR.MAX.CRIT')}", "HIGH",
        "The drive has written more than its maker guarantees. It can work for a long time or become read-only at any moment. Replace it now, while it can still be copied.",
        f"Used: {last1}", scope="capacity"))
    alert(rule, f"NVMe {NVME}: The drive wears out too fast (>={m('NVME.WEAR.SPEED.MAX')} points in {m('NVME.WEAR.WINDOW')})",
          f"trendcount({wear},{m('NVME.WEAR.WINDOW')}:now/h)>0 and last({wear})-trendmin({wear},{m('NVME.WEAR.WINDOW')}:now/h)>={m('NVME.WEAR.SPEED.MAX')}", "WARNING",
          "At this speed the endurance of a new drive is used up in about a year. Something writes a lot: database, logs, swap, or backup. Find it with iotop -ao, then reduce it or move it to another drive.",
          f"Used: {last1}", scope="capacity")
    alert(rule, f"NVMe {NVME}: The drive no longer gives any value (for {m('NVME.NODATA')})",
          f"nodata({temperature},{m('NVME.NODATA')})=1 and nodata({temperature},1d)=0 and nodata({alive},{m('NODATA.SLOW')})=0", "AVERAGE",
          "SMART of this drive was read within the last day and is not any more, although PCP works: dead drive, drive lost by the bus, or smart module of pmcd that stopped. Look at lsblk, at dmesg and at pminfo -f smart.nvme_attributes. If it was removed on purpose, close the problem by hand; it also closes after 24 hours.",
          f"Last temperature: {last1}", manual_close=True)
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
