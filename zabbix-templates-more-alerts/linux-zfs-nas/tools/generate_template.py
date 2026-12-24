#!/usr/bin/env python3
"""Generate the "extended alerts" version of the Linux ZFS Storage and File Services template.

Starts from ../../zabbix-templates/linux-zfs-nas/ (never modified) and adds alerts, plus the items
they need. Every threshold and window is a {$LZFS.*} macro.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_linux_zfs_nas_zabbix_agent.yaml"]
VERSION = "7.0-1"
SLOW = "{$LZFS.INTERVAL.SLOW}"
WINDOW = "{$LZFS.EVENT.WINDOW}"
FAST_MASTER, SLOW_MASTER, STATUS = "nas.telemetry[fast]", "nas.telemetry[slow]", "nas.zpool.status"


def arcstat(name: str) -> str:
    return rf'vfs.file.regexp[/proc/spl/kstat/zfs/arcstats,"^{name} +[0-9]+ +(-?[0-9]+)",,,,\1]'


THROTTLE, TARGET, AVAILABLE = arcstat("memory_throttle_count"), arcstat("c"), arcstat("memory_available_bytes")
PORTLIST = "vfs.file.contents[/proc/fs/nfsd/portlist]"
SMB_LISTEN = "net.tcp.listen[{$LZFS.SMB.PORT}]"
ZED = "proc.num[zed]"
CLIENTS = "nas.nfs.rdma.clients"
POOLS_KEY = 'vfs.dir.get[/proc/spl/kstat/zfs,"^state$",,file,,1]'
POOL_STATE = 'vfs.file.contents["/proc/spl/kstat/zfs/{#POOL}/state"]'

MACROS = [
    ("INTERVAL.STATUS", "1m", "Polling interval of nas.zpool.status (devices, errors, scrub, usable space)."),
    ("EVENT.WINDOW", "1h", "How long an alert on an error counter stays open after the last increase."),
    ("NODATA.NATIVE", "10m", "Window without data from the native /proc items before raising a WARNING trigger."),
    ("NODATA.POOL", "5m", "Window without the state of a discovered pool before raising a HIGH trigger."),
    ("NODATA.STATUS", "10m", "Window without data from nas.zpool.status before saying so."),
    ("ERRORS.MAX.HIGH", "10", "High threshold for new read, write and checksum errors of the pool within {$LZFS.EVENT.WINDOW}."),
    ("SLOW.IO.MAX.WARN", "10", "Warning threshold for new disk requests slower than 30s (zio_slow_io_ms) within {$LZFS.EVENT.WINDOW}."),
    ("SCRUB.AGE.WARN", "40d", "Warning threshold for the time since the last complete scrub. A monthly scrub is at most 35 days old."),
    ("SCRUB.AGE.AVG", "75d", "Average threshold for the time since the last complete scrub (two monthly scrubs missed)."),
    ("SCAN.DURATION.MAX", "48h", "Warning threshold for the duration of a scrub or a resilver."),
    ("SCAN.PAUSED.MAX", "1d", "Warning threshold for the time a scrub stays paused or cancelled."),
    ("USABLE.MIN.HIGH", "2", "High threshold (%) for the space that datasets can still use."),
    ("FULL.TIME.AVG", "30d", "Average threshold for the estimated time before the pool is full."),
    ("FULL.TIME.HIGH", "7d", "High threshold for the estimated time before the pool is full."),
    ("POOL.GROWTH.MAX", "3", "Warning threshold (% of the pool size) for the space allocated within 24h."),
    ("POOL.FRAG.MAX.WARN", "50", "Warning threshold (%) for free space fragmentation over 1h."),
    ("ARC.TARGET.MIN.WARN", "10", "Warning threshold (% of the maximum) for the ARC target size over 30m, when memory is also short."),
    ("ARC.FREE.MIN.WARN", "5", "Free memory seen by ZFS (% of the ARC maximum) under which memory is considered short."),
    ("SMB.PORT", "445", "TCP port on which the SMB server must listen."),
    ("SEEN.WINDOW", "7d", "NFS over RDMA is expected if it was seen within this period."),
]

# Reduces the answer of files/nas-zpool-status.sh to a few numbers and one readable line.
JS_STATUS = """var data = JSON.parse(value), pools = data.status.pools || {}, name = Object.keys(pools)[0];
if (!name) {
    throw 'no pool in the answer of zpool status';
}
var pool = pools[name], bad = 0, io = 0, cksum = 0, slow = 0, notes = [];
function num(v) {
    v = Number(v);
    return isNaN(v) ? 0 : v;
}
function walk(vdevs) {
    Object.keys(vdevs || {}).sort().forEach(function (k) {
        var v = vdevs[k], rw = num(v.read_errors) + num(v.write_errors), ck = num(v.checksum_errors), note = [];
        io += rw;
        cksum += ck;
        slow += num(v.slow_ios);
        if (!v.vdevs && ['ONLINE', 'AVAIL', 'INUSE'].indexOf(v.state) < 0) {
            bad++;
            note.push(v.state);
        }
        if (rw) {
            note.push(rw + ' read/write errors');
        }
        if (ck) {
            note.push(ck + ' checksum errors');
        }
        if (note.length) {
            notes.push(k + (v.was ? ' (was ' + v.was + ')' : '') + ': ' + note.join(', '));
        }
        walk(v.vdevs);
    });
}
Object.keys(pool.vdevs || {}).forEach(function (root) {
    walk(pool.vdevs[root].vdevs);
});
['special', 'dedup', 'logs', 'l2cache', 'spares'].forEach(function (group) {
    walk(pool[group]);
});
var scan = pool.scan_stats || {}, resilver = scan['function'] === 'RESILVER', known = resilver || scan['function'] === 'SCRUB';
var out = {bad: bad, io_errors: io, cksum_errors: cksum, slow_ios: slow, data_errors: num(pool.error_count),
    devices: notes.join('; ') || 'no problem', running_since: 0};
if (!known) {
    out.scan = scan['function'] && scan['function'] !== 'NONE' ? 8 : 0;
} else if (scan.state === 'SCANNING') {
    out.scan = resilver ? 5 : num(scan.scrub_pause) ? 2 : 1;
    out.running_since = out.scan === 2 ? 0 : num(scan.start_time);
} else if (scan.state === 'FINISHED') {
    out.scan = resilver ? 6 : 4;
    out.scan_end = num(scan.end_time);
    out.scan_errors = num(scan.errors);
} else {
    out.scan = scan.state !== 'CANCELED' ? 8 : resilver ? 7 : 3;
}
if (out.scan === 0) {
    out.scan_end = 0;
}
out.usable = data.space.usable_b;
out.usable_pct = data.space.used_b + data.space.usable_b > 0 ?
    Math.round(10000 * data.space.usable_b / (data.space.used_b + data.space.usable_b)) / 100 : 0;
return JSON.stringify(out);"""
JS_POOLS = """return JSON.stringify(JSON.parse(value).map(function (f) {
    return {'{#POOL}': f.dirname.split('/').pop()};
}));"""
JS_STATE = """var states = {ONLINE: 0, DEGRADED: 1, FAULTED: 2, SUSPENDED: 3, UNAVAIL: 4, OFFLINE: 5, REMOVED: 6};
value = value.trim();
return states[value] === undefined ? 7 : states[value];"""
JS_PORTS = """return (/^tcp /m.test(value) ? 1 : 0) + (/^rdma /m.test(value) ? 2 : 0);"""

VALUEMAPS = {
    "LZFS pool state": ["ONLINE", "DEGRADED", "FAULTED", "SUSPENDED", "UNAVAIL", "OFFLINE", "REMOVED", "Other"],
    "LZFS scan state": ["Never run", "Scrub running", "Scrub paused", "Scrub cancelled", "Scrub finished",
                        "Resilver running", "Resilver finished", "Resilver cancelled", "Other"],
    "LZFS NFS transports": ["None", "TCP", "RDMA", "TCP and RDMA"],
}


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code]}


OPTIONAL = {"type": "CHECK_NOT_SUPPORTED", "parameters": ["-1"], "error_handler": "DISCARD_VALUE"}
HEARTBEAT = {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$LZFS.HEARTBEAT}"]}


def fix_nodata(x: extend.Extended) -> None:
    """nodata() needs an item that keeps its history; the master items keep none (history: 0).

    Zabbix 8.0 then answers "item history is disabled" and the alert never fires.
    """
    moves = {FAST_MASTER: "zfs.arc.size", SLOW_MASTER: "zfs.pool.size"}

    def walk(node):
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str):
            for master, numeric in moves.items():
                node = node.replace(f"nodata({x.ref(master)},", f"nodata({x.ref(numeric)},")
        return node

    for i in x.tpl["items"]:
        i.update(walk(i))
    for master, numeric in moves.items():
        x.item(numeric).setdefault("triggers", []).extend(x.item(master).pop("triggers"))


def build(filename: str) -> dict:
    x = extend.Extended(ROOT.name, filename)
    fix_nodata(x)
    r = x.ref
    items = x.tpl["items"]
    multi: list[dict] = []  # triggers that read several items

    def item(key, name, description, component, *steps, master=None, delay=SLOW, unit="", kind="", valuemap="", triggers=(), proto=False):
        i = {"uuid": x.uid(f"item/{key}"), "name": name}
        i |= {"type": "DEPENDENT", "key": key, "delay": "0"} if master else {**x.agent_type(), "key": key, "delay": delay}
        i |= {"history": "{$LZFS.HISTORY.SLOW}", "trends": "0" if kind == "TEXT" else "{$LZFS.TRENDS}"}
        if kind:
            i["value_type"] = kind
        if unit:
            i["units"] = unit
        i["description"] = description
        if valuemap:
            i["valuemap"] = {"name": valuemap}
        if steps:
            i["preprocessing"] = list(steps)
        if master:
            i["master_item"] = {"key": master}
        i["tags"] = [{"tag": "component", "value": component}]
        if triggers:
            i["trigger_prototypes" if proto else "triggers"] = list(triggers)
        return i

    def rise(key):
        return f"(last({r(key)})-min({r(key)},{WINDOW}))"

    def on(key: str, *triggers: dict) -> None:
        x.item(key).setdefault("triggers", []).extend(triggers)

    no_fast = x.trigger_named("ZFS NAS telemetry: No fast data from agent")
    no_slow = x.trigger_named("ZFS NAS telemetry: No slow data from agent")

    # --- native items: nothing to install on the host
    items.append(item(
        THROTTLE, "ZFS ARC: Writes delayed for lack of memory",
        "Number of times ZFS delayed writes because memory was short, since boot (memory_throttle_count of arcstats).",
        "memory", HEARTBEAT, triggers=[
            x.trigger("ZFS ARC: Writes are delayed because memory is short", f"{rise(THROTTLE)}>0", "AVERAGE",
                      "ZFS slows down programs that write because the host has no memory left for them; a process may soon be killed. Find what grew with 'ps aux --sort=-rss', stop or limit it, or lower zfs_arc_max if other programs need the memory.",
                      opdata="Total since boot: {ITEM.LASTVALUE1}", scope="performance", manual_close=True),
            x.trigger("ZFS NAS telemetry: Native items have no data", f"nodata({r(THROTTLE)},{{$LZFS.NODATA.NATIVE}})=1", "WARNING",
                      "The agent answers but the items that read /proc directly return nothing, so the pool suspended, memory and NFS listener alerts are blind. Check the error of these items in Zabbix, AllowKey/DenyKey in the agent configuration, and that the zfs module is loaded.",
                      opdata="Last value: {ITEM.LASTVALUE1}", depends=(no_fast,))]))
    items.append(item(
        TARGET, "ZFS ARC: Target size", "Size that ZFS currently aims for (c of arcstats). It goes down when other programs need memory.",
        "memory", HEARTBEAT, unit="B"))
    items.append(item(
        AVAILABLE, "ZFS ARC: Free memory seen by ZFS",
        "Memory that the ARC can still take before it must shrink (memory_available_bytes of arcstats). Negative when memory is short.",
        "memory", unit="B", kind="FLOAT"))
    limit = r("zfs.arc.c_max")
    multi.append(x.trigger(
        "ZFS ARC: Cache squeezed out by other programs (target under {$LZFS.ARC.TARGET.MIN.WARN}% for 30m)",
        f"max({r(TARGET)},30m)*100<last({limit})*{{$LZFS.ARC.TARGET.MIN.WARN}} and max({r(AVAILABLE)},30m)*100<last({limit})*{{$LZFS.ARC.FREE.MIN.WARN}}",
        "WARNING",
        "The read cache has shrunk to almost nothing because the host has no free memory: disks do all the work and everything slows down. Find what grew with 'ps aux --sort=-rss', or raise zfs_arc_min to reserve memory for the cache. A small cache right after a boot, with free memory, does not raise this alert.",
        opdata="Target: {ITEM.LASTVALUE1}, maximum: {ITEM.LASTVALUE2}, free: {ITEM.LASTVALUE3}", scope="performance", depends=(no_fast,),
        recovery=f"min({r(TARGET)},10m)*100>last({limit})*{{$LZFS.ARC.TARGET.MIN.WARN}}*1.5 or min({r(AVAILABLE)},10m)*100>last({limit})*{{$LZFS.ARC.FREE.MIN.WARN}}*2"))
    items.append(item(
        ZED, "ZFS event daemon: Processes", "Number of running zed processes. zed starts hot spares and sends the e-mails of ZFS.",
        "storage", HEARTBEAT, triggers=[
            x.trigger("ZFS event daemon (zed) is not running", f"max({r(ZED)},10m)=0", "WARNING",
                      "Without zed, a hot spare does not replace a failed disk by itself and ZFS sends no e-mail. Start it with 'systemctl enable --now zfs-zed' and read 'journalctl -u zfs-zed'.",
                      opdata="Processes: {ITEM.LASTVALUE1}", recovery=f"last({r(ZED)})>0", depends=(no_fast,))]))

    # --- file services: active for systemd, but do they listen?
    svc_nfs, svc_smb, ports = r("nas.svc.nfs"), r("nas.svc.smb"), r(PORTLIST)
    items.append(item(
        PORTLIST, "NAS NFS: Listening transports",
        "Transports on which the kernel NFS server listens (/proc/fs/nfsd/portlist). No value when the NFS server was never loaded.",
        "network", OPTIONAL, js(JS_PORTS), HEARTBEAT, valuemap="LZFS NFS transports"))
    deaf = x.trigger(
        "NFS: The server is active but no longer listens", f"max({ports},2m)=0 and min({svc_nfs},2m)=1", "HIGH",
        "systemd says that the NFS server is active, but the kernel has no NFS listener: clients hang. Read 'cat /proc/fs/nfsd/portlist' and 'journalctl -u nfs-server', then restart the service.",
        opdata="Listening: {ITEM.LASTVALUE1}", recovery=f"last({ports})>0 or last({svc_nfs})=0")
    multi += [deaf, x.trigger(
        "NFS: RDMA listener is gone, clients cannot use NFS over RDMA",
        f"max({ports},2m)<2 and max({ports},2m)>0 and max({ports},{{$LZFS.SEEN.WINDOW}})>=2 and min({svc_nfs},2m)=1", "HIGH",
        "The NFS server listened on RDMA within {$LZFS.SEEN.WINDOW} and no longer does; clients mounted with proto=rdma hang. It often starts before the RDMA card is ready. Check 'cat /proc/fs/nfsd/portlist' and 'rdma link', then add the listener again with 'echo rdma 20049 > /proc/fs/nfsd/portlist' or restart the NFS server. If RDMA was removed on purpose, close the alert by hand.",
        opdata="Listening: {ITEM.LASTVALUE1}", recovery=f"last({ports})>=2 or last({svc_nfs})=0", manual_close=True, depends=(deaf,))]
    items.append(item(
        SMB_LISTEN, "NAS SMB: Server listens", "1 when a program listens on TCP port {$LZFS.SMB.PORT}.",
        "network", HEARTBEAT, valuemap="LZFS service state"))
    multi.append(x.trigger(
        "SMB: The server is active but no longer listens on port {$LZFS.SMB.PORT}", f"max({r(SMB_LISTEN)},2m)=0 and min({svc_smb},2m)=1", "HIGH",
        "systemd says that the SMB server is active, but nothing listens on its port: clients cannot connect. Read 'ss -ltnp' and the log of the service, then restart it. If it uses another port, set {$LZFS.SMB.PORT}.",
        opdata="Listening: {ITEM.LASTVALUE1}", recovery=f"last({r(SMB_LISTEN)})=1 or last({svc_smb})=0"))
    link = x.trigger_named("RDMA port link is down")
    items.append(item(
        CLIENTS, "NAS NFS/RDMA: Connected clients",
        "Same value as \"NAS NFS/RDMA: Active connections\", stored only when it changes so that a whole day can be compared cheaply.",
        "network", {"type": "JSONPATH", "parameters": ["$.nfs_rdma_conns"]}, HEARTBEAT, master=FAST_MASTER, triggers=[
            x.trigger("NFS/RDMA: All clients have disconnected", f"max({r(CLIENTS)},10m)=0 and max({r(CLIENTS)},1d)>0", "WARNING",
                      "At least one NFS/RDMA client was connected during the last day and none has been for 10 minutes. If clients should be connected, check the network link, the RDMA card and the switch ('rdma link', 'rdma res show cm_id'). Closes by itself after a day; where clients come and go every day, disable this alert on the host.",
                      opdata="Clients: {ITEM.LASTVALUE1}", manual_close=True, recovery=f"last({r(CLIENTS)})>0 or max({r(CLIENTS)},1d)=0", depends=(no_fast, link))]))

    # --- detailed pool state: needs files/nas-zpool-status.sh on the host
    items.append({
        "uuid": x.uid(f"item/{STATUS}"), "name": "ZFS pool: Get detailed status", **x.agent_type(), "key": STATUS, "delay": "{$LZFS.INTERVAL.STATUS}",
        "history": "0", "trends": "0", "value_type": "TEXT",
        "description": "Devices, error counters, scrub and usable space, from files/nas-zpool-status.sh (OpenZFS 2.3 or later, no root access). Not supported while the script is not installed: the other items do not need it.",
        "preprocessing": [js(JS_STATUS)], "tags": [{"tag": "component", "value": "raw"}]})

    def status(key, field, name, description, component="storage", discard=False, **kw):
        path = {"type": "JSONPATH", "parameters": [f"$.{field}"]} | ({"error_handler": "DISCARD_VALUE"} if discard else {})
        return item(f"zfs.status.{key}", name, description, component, path, HEARTBEAT, master=STATUS, **kw)

    def s(key: str) -> str:
        return r(f"zfs.status.{key}")

    detail = ": {?last(//zfs.status.devices)}"

    def named(t: dict) -> dict:
        """Put the names of the devices in the event name, hence in the notification."""
        out = {}
        for k, v in t.items():
            out[k] = v
            if k == "name":
                out["event_name"] = v + detail
        return out

    items.append(status("devices", "devices", "ZFS pool: Devices with problems",
                        "Name, state and error counters of every device that is not healthy, or \"no problem\".", kind="TEXT"))
    failed = named(x.trigger(
        "ZFS pool: A device failed or is missing", f"last({s('bad')})>0", "AVERAGE",
        "At least one disk, log, cache or spare device is absent, removed or faulted. If redundancy is lost, \"ZFS pool is not ONLINE\" is open too; a failed spare or cache leaves the pool ONLINE and only shows here. Check the cable and 'zpool status', then replace the device with 'zpool replace'.",
        opdata="Failed devices: {ITEM.LASTVALUE1}"))
    items.append(status("bad", "bad", "ZFS pool: Failed or missing devices",
                        "Number of disks, log, cache and spare devices that are neither online nor available.", triggers=[failed]))
    io, ck = "zfs.status.io_errors", "zfs.status.cksum_errors"
    both = f"{rise(io)}+{rise(ck)}"
    many = named(x.trigger(
        "ZFS pool: Repeated device errors (>={$LZFS.ERRORS.MAX.HIGH} in {$LZFS.EVENT.WINDOW})", f"{both}>={{$LZFS.ERRORS.MAX.HIGH}}", "HIGH",
        "A device returns errors one after the other and will probably be dropped from the pool. Make sure that the backup is recent, then check the cable, the controller ('journalctl -k') and SMART ('smartctl -a'), and prepare a replacement disk. Errors on several disks at once point to the controller, the cables or memory.",
        opdata="Read/write: {ITEM.LASTVALUE1}, checksum: {ITEM.LASTVALUE2}", manual_close=True))
    # A dependency is not enough here: when many errors come at once, both levels would be raised together.
    # A failed device hides none of these alerts: errors on another disk matter most when redundancy is already reduced.
    few = f"{both}<{{$LZFS.ERRORS.MAX.HIGH}}"
    multi += [many, named(x.trigger(
        "ZFS pool: New read or write errors on a device", f"{rise(io)}>0 and {few}", "AVERAGE",
        "A device did not answer correctly; ZFS used the redundancy of the pool. Check the cable and 'journalctl -k', then SMART with 'smartctl -a'. Replace the disk if errors continue; otherwise reset the counters with 'zpool clear'.",
        opdata="Errors since the last clear: {ITEM.LASTVALUE1}", manual_close=True, depends=(many,))), named(x.trigger(
        "ZFS pool: New checksum errors on a device", f"{rise(ck)}>0 and {few}", "AVERAGE",
        "A device returned wrong data without reporting an error. ZFS repaired it if the pool has redundancy. Suspect the disk, its cable, the controller or memory without ECC. Run 'zpool scrub', and replace the part if errors come back.",
        opdata="Errors since the last clear: {ITEM.LASTVALUE1}", manual_close=True, depends=(many,)))]
    items.append(status("io_errors", "io_errors", "ZFS pool: Read and write errors",
                        "Read and write errors of all devices since the last import or 'zpool clear'."))
    items.append(status("cksum_errors", "cksum_errors", "ZFS pool: Checksum errors",
                        "Checksum errors of all devices since the last import or 'zpool clear'."))
    items.append(status("slow_ios", "slow_ios", "ZFS pool: Slow requests",
                        "Disk requests that took more than 30 seconds (zio_slow_io_ms), since the last import or 'zpool clear'.", triggers=[x.trigger(
                            "ZFS pool: A device answers very slowly (>{$LZFS.SLOW.IO.MAX.WARN} slow requests in {$LZFS.EVENT.WINDOW})", f"{rise('zfs.status.slow_ios')}>{{$LZFS.SLOW.IO.MAX.WARN}}", "WARNING",
                            "Requests take more than 30 seconds, which often comes before a disk failure. Find the device with 'zpool status -s' and 'zpool iostat -vl', then check it with 'smartctl -a'.",
                            opdata="Slow requests: {ITEM.LASTVALUE1}", scope="performance", manual_close=True, depends=(many, failed))]))
    damaged = x.trigger(
        "ZFS pool: Files are damaged (permanent data errors)", f"last({s('data_errors')})>0", "HIGH",
        "ZFS could not repair some data. List the files with 'zpool status -v', restore them from a backup, then run 'zpool scrub': the list is cleared after a clean scrub. Find the cause (disk, cable, memory) before you trust the pool again.",
        opdata="Damaged objects: {ITEM.LASTVALUE1}")
    items.append(status("data_errors", "data_errors", "ZFS pool: Permanent data errors",
                        "Number of files or objects that ZFS could not repair.", triggers=[damaged]))

    # --- scrub and resilver
    state, end, since = s("scan"), s("scan_end"), s("running_since")
    items.append(status("scan", "scan", "ZFS pool: Scrub or resilver state", "State of the last scrub or resilver.", valuemap="LZFS scan state"))
    slow_scan = x.trigger(
        "ZFS pool: Scrub or resilver takes too long (>{$LZFS.SCAN.DURATION.MAX})", f"last({since})>0 and now()-last({since})>{{$LZFS.SCAN.DURATION.MAX}}", "WARNING",
        "A scrub that used to finish and no longer does often means a slow, failing disk or a pool that is too busy. Compare the disks with 'zpool iostat -vl 5' and read the progress in 'zpool status'. On a very large pool, raise {$LZFS.SCAN.DURATION.MAX}.",
        opdata="Started: {ITEM.LASTVALUE1}", scope="performance")
    items.append(status("running_since", "running_since", "ZFS pool: Scrub or resilver start time",
                        "Start of the scrub or resilver in progress, 0 when none runs or when it is paused.", unit="unixtime", triggers=[slow_scan]))
    on_scan = x.item("zfs.status.scan")
    on_scan["triggers"] = [
        x.trigger("ZFS pool: Resilver in progress, redundancy is reduced", f"last({state})=5", "WARNING",
                  "A disk is being rebuilt. Until it ends, another disk failure can lose the pool: avoid heavy work, do not unplug anything, and follow it with 'zpool status'.",
                  opdata="State: {ITEM.LASTVALUE1}", depends=(slow_scan,)),
        x.trigger("ZFS pool: Scrub paused or cancelled for {$LZFS.SCAN.PAUSED.MAX}",
                  f"min({state},{{$LZFS.SCAN.PAUSED.MAX}})>=2 and max({state},{{$LZFS.SCAN.PAUSED.MAX}})<=3 and count({state},1h:now-{{$LZFS.SCAN.PAUSED.MAX}})>0", "WARNING",
                  "The last scrub did not finish, so silent errors may remain on the disks. Resume or start it again with 'zpool scrub'.",
                  opdata="State: {ITEM.LASTVALUE1}", scope="notice", recovery=f"last({state})<2 or last({state})>3")]
    old = x.trigger(
        "ZFS pool: No complete scrub for more than {$LZFS.SCRUB.AGE.AVG}, or never", f"now()-last({end})>{{$LZFS.SCRUB.AGE.AVG}}", "AVERAGE",
        "Errors that nobody reads stay hidden until a disk fails, and then cannot be repaired. Run 'zpool scrub' now and restore the monthly job (/etc/cron.d/zfsutils-linux or the zfs-scrub timer).",
        opdata="Last end: {ITEM.LASTVALUE1}", scope="notice")
    items.append(status("scan_end", "scan_end", "ZFS pool: Last complete scrub",
                        "End of the last complete scrub, or of a complete resilver, which also reads the data in use. 0 when none ever ran. Keeps its value while a scrub is running.",
                        discard=True, unit="unixtime", triggers=[old, x.trigger(
                            "ZFS pool: Last complete scrub is old (>{$LZFS.SCRUB.AGE.WARN})", f"now()-last({end})>{{$LZFS.SCRUB.AGE.WARN}} and now()-last({end})<={{$LZFS.SCRUB.AGE.AVG}}", "WARNING",
                            "A scheduled scrub was missed. Check the monthly job (/etc/cron.d/zfsutils-linux or the zfs-scrub timer), or run 'zpool scrub' by hand. If you scrub less often on purpose, raise the two {$LZFS.SCRUB.AGE.*} macros.",
                            opdata="Last end: {ITEM.LASTVALUE1}", scope="notice", depends=(old,))]))
    items.append(status("scan_errors", "scan_errors", "ZFS pool: Errors of the last scrub",
                        "Errors that the last complete scrub or resilver could not repair.", discard=True))
    # 2m: both values come from one answer but are stored one after the other.
    multi.append(named(x.trigger(
        "ZFS pool: The last scrub found errors it could not repair", f"min({s('scan_errors')},2m)>0 and last({s('data_errors')})=0", "HIGH",
        "Data on the disks was damaged beyond what redundancy can repair, although no damaged file is listed now. Find the faulty part ('zpool status -v', 'journalctl -k', 'smartctl -a'), then run 'zpool scrub' again: a clean scrub closes this alert.",
        opdata="Errors: {ITEM.LASTVALUE1}", depends=(damaged,))))

    # --- space that datasets can really use
    usable, pct = s("usable"), s("usable_pct")
    items.append(status("usable_pct", "usable_pct", "ZFS pool: Usable space left, in percent",
                        "Space that datasets can still use, compared with what they use now.", "capacity", unit="%", kind="FLOAT", triggers=[x.trigger(
                            "ZFS pool: Usable space is almost exhausted (<{$LZFS.USABLE.MIN.HIGH}%)", f"last({pct})<{{$LZFS.USABLE.MIN.HIGH}}", "HIGH",
                            "Datasets are about to refuse writes, although 'zpool list' still shows free space (it ignores parity and reservations). Delete old snapshots ('zfs list -t snapshot -s used') or files, move data elsewhere, or add disks. ZFS also becomes slow when almost full.",
                            opdata="Usable: {ITEM.LASTVALUE1}", scope="capacity", recovery=f"last({pct})>{{$LZFS.USABLE.MIN.HIGH}}*1.25")]))

    def forecast(name_high, name_avg, key, guard="", release="", note=""):
        """Two levels of the estimated time before a value reaches zero; a day of data is needed first.

        The line fitted over 7 days keeps pointing down long after space was freed or the growth stopped. The line over
        2 days must agree: it follows within hours, and two days still smooth out a nightly backup (one day would not).
        """
        long, short, enough = f"timeleft({key},7d,0)", f"timeleft({key},2d,0)", f"count({key},1h:now-1d)>0"
        high = "{$LZFS.FULL.TIME.HIGH}"

        def one(name, level, prio, text, depends=()):
            m = f"{{$LZFS.FULL.TIME.{level}}}"
            # Both levels can be reached by the same value: a dependency is not enough, they exclude each other.
            above = f" and ({long}>={high} or {short}>={high})" if depends else ""
            return x.trigger(name, f"{enough}{guard} and {long}>=0 and {long}<{m} and {short}>=0 and {short}<{m}{above}", prio, text + note,
                             opdata="Space left: {ITEM.LASTVALUE1}", scope="capacity", recovery=f"{long}>{m}*1.3 or {short}>{m}*1.3{release}", depends=depends)

        top = one(name_high, "HIGH", "HIGH", "At the pace of the last 7 days, confirmed by the last 2 days, writes will soon fail. Find what grows ('zfs list -o space -s used', 'zfs get -r written'), stop it or free space now.")
        return [top, one(name_avg, "AVG", "AVERAGE", "At the pace of the last 7 days, confirmed by the last 2 days, the pool will be full within weeks. Delete old snapshots or data, or order disks now.", depends=(top,))]

    items.append(status("usable", "usable", "ZFS pool: Usable space left",
                        "Space that a dataset without quota can still use: the smallest \"available\" of the root dataset and its children ('zfs list'). Takes parity and reservations into account, unlike \"ZFS pool: Free space\".",
                        "capacity", unit="B", triggers=forecast(
                            "ZFS pool: Full in less than {$LZFS.FULL.TIME.HIGH} at the current pace",
                            "ZFS pool: Full in less than {$LZFS.FULL.TIME.AVG} at the current pace", usable)))
    blind = f"nodata({usable},{{$LZFS.NODATA.STATUS}})"
    multi += forecast(
        "ZFS pool: Raw free space exhausted in less than {$LZFS.FULL.TIME.HIGH} at the current pace",
        "ZFS pool: Raw free space exhausted in less than {$LZFS.FULL.TIME.AVG} at the current pace", r("zfs.pool.free"),
        guard=f" and {blind}=1", release=f" or {blind}=0",
        note=" This estimate uses raw free space, because nas.zpool.status is not available; datasets will be full earlier than estimated.")
    alloc = r("zfs.pool.alloc")
    multi.append(x.trigger(
        "ZFS pool: Unusual growth (>{$LZFS.POOL.GROWTH.MAX}% of the pool in 24h)", f"(last({alloc})-min({alloc},1d))*100>last({r('zfs.pool.size')})*{{$LZFS.POOL.GROWTH.MAX}}", "WARNING",
        "Far more data than usual was written within a day: a runaway log or backup, a copy, or files encrypted by malware (snapshots then grow as well). Find it with 'zfs get -r written' and 'zfs list -o space'. Expected during a large copy: close it by hand.",
        opdata="Allocated: {ITEM.LASTVALUE1}", scope="capacity", manual_close=True, depends=(no_slow,)))
    frag = r("zfs.pool.frag_pct")
    on("zfs.pool.frag_pct", x.trigger(
        "ZFS pool: Free space is fragmented (>={$LZFS.POOL.FRAG.MAX.WARN}% for 1h)", f"min({frag},1h)>={{$LZFS.POOL.FRAG.MAX.WARN}}", "WARNING",
        "Free space is cut into small pieces, so writes become slow, mostly when the pool is also nearly full. Free space: fragmentation goes down as data is deleted. Only sending the data to a new pool removes it completely.",
        opdata="Fragmentation: {ITEM.LASTVALUE1}", scope="performance", recovery=f"last({frag})<{{$LZFS.POOL.FRAG.MAX.WARN}}*0.9", depends=(no_slow,)))

    # --- is the detailed state there at all?
    bad = s("bad")
    x.item("zfs.status.bad")["triggers"] += [
        x.trigger("ZFS NAS telemetry: Detailed pool status stopped arriving", f"nodata({bad},{{$LZFS.NODATA.STATUS}})=1 and count({bad},7d)>0", "WARNING",
                  "nas.zpool.status worked and no longer does, so failed disks, errors and old scrubs are not seen. Read the error of the item \"ZFS pool: Get detailed status\"; \"a previous zpool command has not finished\" means that the pool may be hung: check 'journalctl -k' now.",
                  opdata="Last value: {ITEM.LASTVALUE1}", depends=(no_slow,)),
        x.trigger("ZFS NAS telemetry: Disks, scrub and usable space are not monitored (nas.zpool.status missing)",
                  f"nodata({bad},{{$LZFS.NODATA.STATUS}})=1 and count({bad},7d)=0", "INFO",
                  "The host does not answer nas.zpool.status. Install files/nas-zpool-status.sh and files/21-nas-zpool-status.conf (OpenZFS 2.3 or later), or close this alert by hand.",
                  opdata="Last value: {ITEM.LASTVALUE1}", scope="notice", manual_close=True, depends=(no_slow,))]

    # --- every imported pool, read from the kernel: works even when zpool commands hang
    ps = r(POOL_STATE)
    stopped = x.trigger(
        "ZFS pool {#POOL}: Suspended or faulted, data is unavailable", f"last({ps})>=2", "DISASTER",
        "ZFS stopped all access to this pool: too many devices are gone. Programs that use it hang. Do not reboot yet: check power, cables and the disk controller ('journalctl -k'), and once the disks are back run 'zpool clear {#POOL}'.",
        opdata="State: {ITEM.LASTVALUE1}")
    x.tpl.setdefault("discovery_rules", []).append({
        "uuid": x.uid(f"discovery/{POOLS_KEY}"), "name": "ZFS pools discovery", **x.agent_type(), "key": POOLS_KEY, "delay": "10m", "lifetime": "7d",
        # By default a lost object is disabled at once, and its "no longer imported" alert with it.
        "enabled_lifetime_type": "DISABLE_NEVER",
        "description": "Discovers every imported pool, not only the one of /etc/default/zabbix-telemetry.",
        "item_prototypes": [item(
            POOL_STATE, "ZFS pool {#POOL}: State",
            "State of the pool as seen by the kernel (/proc/spl/kstat/zfs/{#POOL}/state).",
            "storage", js(JS_STATE), HEARTBEAT, valuemap="LZFS pool state", proto=True, triggers=[
                stopped,
                x.trigger("ZFS pool {#POOL}: Degraded", f"last({ps})=1 and last({r('zfs.pool.healthy')})=1", "HIGH",
                          "This pool lost a device; another failure may lose its data. Find the device with 'zpool status {#POOL}' and replace it. Only raised for the other pools: \"ZFS pool is not ONLINE\" covers the main one, and hides this alert while it is open.",
                          opdata="State: {ITEM.LASTVALUE1}"),
                x.trigger("ZFS pool {#POOL}: No longer imported", f"nodata({ps},{{$LZFS.NODATA.POOL}})=1 and nodata({r(THROTTLE)},{{$LZFS.NODATA.POOL}})=0", "HIGH",
                          "This pool was imported and has disappeared, while ZFS itself still answers. If nobody exported it, check the disks and the controller ('journalctl -k', 'zpool import'). If it was exported on purpose, close the alert by hand; it is forgotten after 7 days.",
                          opdata="Last state: {ITEM.LASTVALUE1}", manual_close=True)])],
        "preprocessing": [js(JS_POOLS)]})

    x.export["triggers"] = x.export.get("triggers", []) + multi
    x.tpl["valuemaps"] += [{"uuid": x.uid(f"valuemap/{n}"), "name": n, "mappings": [{"value": str(i), "newvalue": v} for i, v in enumerate(values)]}
                           for n, values in VALUEMAPS.items()]
    x.tpl["macros"] += [{"macro": "{$LZFS." + n + "}", "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Added alerts: pool suspended or gone, failed or missing disk, read, write and checksum errors, damaged files, old, failed or stuck scrub, resilver, usable space, estimated date of a full pool, unusual growth, fragmentation, memory shortage, NFS or SMB server that no longer listens, clients gone, missing data.\n"
        "Disk, error, scrub and usable space alerts need files/nas-zpool-status.sh and files/21-nas-zpool-status.conf on the host (OpenZFS 2.3 or later, no root access). The others need nothing more than the standard version.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
