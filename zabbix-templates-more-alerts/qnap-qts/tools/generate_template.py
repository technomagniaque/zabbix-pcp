#!/usr/bin/env python3
"""Build the extended alerts version of the QNAP QTS template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_qnap_qts_snmp.yaml"]
FAST, SLOW, SMART = "qnap.fast.get", "qnap.slow.get", "qnap.smart.get"
UPTIME, PING, LOSS, CPU, DESCR = "qnap.system.uptime", "icmpping", "icmppingloss", "qnap.cpu.util", "qnap.system.descr"
ROWS, ATTRS = "qnap.storage.rows", "qnap.smart.rows"
ENC_RULE, FAN_RULE, PSU_RULE, DISK_RULE, PERF_RULE, SMART_RULE, RAID_RULE, POOL_RULE, VOL_RULE, IF_RULE = (
    f"qnap.{k}.discovery" for k in ("enclosure", "fan", "psu", "disk", "disk.perf", "smart.attr", "raid", "pool", "volume", "net.if"))
WEEK = "168h:now/h-24h"  # hourly trends of 7 days; the last 24 hours are left out, or a change would become its own reference
IDX = "{#SNMPINDEX}"

MACROS = [
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24 hours."),
    ("ICMP.LOSS.COUNT", "20", "Warning threshold for the number of readings with some lost packets within 1 hour (120 readings with the default interval). Readings without any answer are not counted."),
    ("CPU.UTIL.RISE", "40", "Warning threshold for the CPU utilization of the last 2 hours, in points above the average of the last 7 days."),
    ("ENC.TEMP.RISE", "8", "Warning threshold for the enclosure temperature of the last hour, in °C above the average of the last 7 days."),
    ("FAN.STOP.CONTROL", "1", "Set to 0, with the number of the fan as context, if QTS is allowed to stop this fan when the NAS is cool."),
    ("DISK.STATUS.BAD", "abnormal|error|fail|fault|warning|unplug|remov|missing|lost|not ", "Regex, without case, of the disk status texts that tell of a problem."),
    ("SMART.PENDING.IDS", "^197$", "Regex of the SMART attribute IDs that count unreadable sectors waiting for a decision."),
    ("SMART.GROWTH.IDS", "^(5|187)$", "Regex of the SMART attribute IDs that must never grow: reallocated sectors (5), errors that the disk could not correct (187)."),
    ("SMART.CABLE.IDS", "^199$", "Regex of the SMART attribute IDs that count transfer errors between the disk and the NAS."),
    ("SMART.LIFE.IDS", "^(177|202|231|233)$", "Regex of the SMART attribute IDs whose normalized value is the remaining life of an SSD, in %."),
    ("SMART.PENDING.MAX", "1", "Average threshold for the number of unreadable sectors."),
    ("SMART.REALLOC.MAX", "50", "Warning threshold for the total number of reallocated sectors (attribute 5)."),
    ("SMART.CABLE.MAX", "10", "Warning threshold for the number of new transfer errors within 24 hours."),
    ("SSD.LIFE.MIN", "10", "Threshold for the remaining life of an SSD, in %."),
    ("DISK.LATENCY.RATIO", "5", "Threshold for the latency of the last hour: this many times the average of the last 7 days."),
    ("DISK.LATENCY.MIN", "1000", "Below this latency, in the unit of the NAS (its MIB does not name it), a rise is ignored."),
    ("RAID.SYNC.MAX", "48h", "Warning threshold for the duration of a RAID rebuild or synchronization. In hours; at most the history of the item."),
    ("VOLUME.STATE.BAD", "^not |\\block|unmount|read|delet|fail|error|inactive|offline|corrupt", "Regex, without case, of the volume states in which the data cannot be used normally. \"^Ready\" is never matched."),
    ("VOLUME.STATE.OK", "^(Ready|Degraded|Rebuild|Synchroni[sz])", "Regex, without case, of the volume states without an alert of their own: normal, or already told by the RAID alerts."),
    ("FULL.TIME.WARN", "30d", "Warning threshold for the estimated time before a volume is full."),
    ("FULL.TIME.HIGH", "7d", "High threshold for the estimated time before a volume or a pool is full."),
    ("VOLUME.GROWTH.MAX", "10", "Warning threshold for the data written to a volume within 24 hours, in % of its size."),
    ("VOLUME.DELETED.MAX", "20", "Warning threshold for the data deleted from a volume within 24 hours, in % of its size."),
    ("IF.SPEEDCONTROL", "1", "Set to 0, with the interface name as context, if a port may become slower than before."),
    ("IF.CHANGES.HOUR", "6", "Warning threshold for the link changes of a port within 1 hour. A cut counts for two changes."),
    ("IF.ERRORS.MAX", "2", "Warning threshold for the damaged frames of a port, per second, on average over 15 minutes."),
]

JS_ROWS = """
// Number of rows of these tables: column 2 of each row of QTS-MIB %s
if (!/(^|\\n)\\.?1\\.3\\.\\d/.test(value)) {
    throw 'not an SNMP walk';
}
return (value.match(/(^|\\n)\\.?1\\.3\\.6\\.1\\.4\\.1\\.55062\\.1\\.10\\.(?:%s)\\.1\\.2\\.\\d+ = (?!No )/g) || []).length;
"""

JS_PERCENT = """
// Percentage from two values of the walk
function read(oid) {
    var m = new RegExp('(?:^|\\\\n)\\\\.?' + oid.replace(/\\./g, '\\\\.') + ' = (?:[A-Za-z0-9-]+: )?(\\\\d+)').exec(value);
    if (!m) {
        throw 'missing ' + oid;
    }
    return Number(m[1]);
}
var part = read('%s'), whole = read('%s');
if (whole <= 0) {
    throw 'the size is 0';
}
return %s;
"""


def m(name: str, context: str = "") -> str:
    return "{$QNAP." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("qnap-qts", filename)
    rules = {r["key"]: r for r in x.tpl["discovery_rules"]}
    r = x.ref

    def part(key: str) -> str:
        return r(f"qnap.{key}[{IDX}]")

    def standard(name: str) -> dict:
        pool = list(x.triggers())
        for rule in rules.values():
            for i in rule["item_prototypes"]:
                pool += i.get("trigger_prototypes", [])
        return next(t for t in pool if t["name"].startswith(name))

    def hide(by: dict, *names: str) -> None:
        """A standard alert that says less than a new one waits for it."""
        for name in names:
            t = standard(name)
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    def alert(rule: str | None, name: str, detail: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        t = x.trigger(name, expression, priority, text, opdata=last, **kw)
        out: dict = {}
        for k, v in t.items():
            out[k] = v
            if k == "name" and detail:
                out["event_name"] = name + detail
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home, kind = (rules[rule], "trigger_prototypes") if rule else (x.export, "triggers")
        if len(keys) == 1:
            home = next(i for i in (rules[rule]["item_prototypes"] if rule else x.tpl["items"]) if i["key"] in keys)
        home.setdefault(kind, []).append(out)
        return out

    def node(key: str) -> dict:
        return next(i for i in x.tpl["items"] + [i for rule in rules.values() for i in rule["item_prototypes"]] if i["key"] == key)

    def no(item: str) -> str:
        """No value yet. The recovery expression is evaluated even while the alert is closed: without this guard it would be unknown."""
        return f"count({item},#1)=0"

    # --- Values that a small model, an empty bay or a locked volume returns, and that made an item unsupported
    skip = {"type": "NOT_MATCHES_REGEX", "error_handler": "DISCARD_VALUE"}
    for key in ("fan.speed", "psu.fan", "psu.temp", "enc.temp", "disk.temp", "disk.iops", "disk.latency"):
        node(f"qnap.{key}[{IDX}]")["preprocessing"].insert(1, skip | {"parameters": ["^\\s*-"]})  # -1: not measured
    next(s for s in node(CPU)["preprocessing"] if s["type"] == "REGEX")["error_handler"] = "DISCARD_VALUE"
    # Percentages: calculated items are in error until the first walk arrives, and when a size is 0. Here they come from the walk itself.
    memory, vol_oid, pool_oid = "1.3.6.1.2.1.25.2.3.1.5", "1.3.6.1.4.1.55062.1.10.9.1", "1.3.6.1.4.1.55062.1.10.7.1"
    for key, master, part_of, whole, result in (
            ("qnap.memory.util", FAST, f"{memory}.11", f"{memory}.1", "100 - 100 * part / whole"),
            (f"qnap.pool.freepct[{IDX}]", SLOW, f"{pool_oid}.4.{IDX}", f"{pool_oid}.3.{IDX}", "100 * part / whole"),
            (f"qnap.volume.freepct[{IDX}]", SLOW, f"{vol_oid}.4.{IDX}", f"{vol_oid}.3.{IDX}", "100 * part / whole")):
        i = node(key)
        del i["params"]
        i |= {"type": "DEPENDENT", "delay": "0", "master_item": {"key": master}, "preprocessing": extend.script(JS_PERCENT % (part_of, whole, result))}
    status = node(f"qnap.disk.status.str[{IDX}]")["preprocessing"]
    status.insert(1, skip | {"parameters": ["^\\W*$"]})  # "--": empty bay
    status[-1]["parameters"] = ["5m"]
    node(f"qnap.pool.status[{IDX}]")["tags"] = [{"tag": "component", "value": "pool"}]
    # A lost part keeps its items for 7 days (default lifetime), otherwise the loss would switch off its own alert
    for key in (ENC_RULE, FAN_RULE, PSU_RULE, DISK_RULE, RAID_RULE, POOL_RULE, VOL_RULE):
        rules[key]["enabled_lifetime_type"] = "DISABLE_NEVER"

    # --- Added items: computed from the walks of the standard version, no request to the NAS
    def counter(key: str, master: str, name: str, tables: str, what: str, component: str) -> str:
        x.tpl["items"].append({
            "uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0", "history": m("HISTORY.SLOW"), "trends": m("TRENDS"),
            "description": f"Number of rows of {what} in the last SNMP walk. 0 when the NAS answers without them.", "master_item": {"key": master},
            "preprocessing": extend.script(JS_ROWS % (what, tables)), "tags": [{"tag": "component", "value": component}]})
        return r(key)

    rows = counter(ROWS, SLOW, "Storage: Disks, RAID groups, pools and volumes reported", "2|5|7|9", "diskTable, raidTable, storagepoolTable and volumeTable", "storage")
    attrs = counter(ATTRS, SMART, "SMART: Attributes reported", "3", "diskSMARTInfoTable", "smart")

    last1 = "{ITEM.LASTVALUE1}"
    uptime, ping, loss, cpu, descr = r(UPTIME), r(PING), r(LOSS), r(CPU), r(DESCR)

    # --- The NAS
    n = m("RESTART.COUNT.MAX")
    loop = alert(None, "NAS keeps restarting", f" (>={n} times in 24h)", f'count({uptime},24h)>=2 and changecount({uptime},24h,"dec")>={n} and changecount({uptime},6h,"dec")>0', "HIGH",
                 "Each restart cuts the files and the backups, and a restart during a write can damage a volume. Usual causes: failing power adapter, overheating, memory, firmware bug, "
                 "or a UPS that tells the NAS to stop. Read QuLog Center, feel the case, try another socket, then update QTS. Check the volumes afterwards. "
                 "The uptime is the one of the SNMP service: restarting only this service counts too. Closes after 6 hours without a restart.",
                 f"Uptime: {last1}", recovery=f'count({uptime},6h)>=2 and changecount({uptime},6h,"dec")=0')
    hide(loop, "{HOST.NAME} has been restarted")
    silent = alert(None, "No SNMP data although the NAS answers to ping", " (15m)", f'count({ping},15m,"eq","1")>=10 and count({uptime},15m)=0', "AVERAGE",
                   "The NAS is alive but this template is blind: no alert about its disks can open. Usual causes: SNMP switched off (Control Panel > Network & File Services > SNMP), "
                   "community or user changed, SNMP timeout too short for a busy NAS, address blocked by QuFirewall, or a NAS that hangs: then its shares do not answer either.",
                   f"Ping: {last1}")
    hide(silent, "No SNMP data collection")
    empty = alert(None, "Disks, RAID and volumes are no longer reported", " although the NAS answers SNMP (10m)",
                  f'count({rows},10m)>=5 and max({rows},10m)=0 and count({rows},1d,"gt","0")>0', "HIGH",
                  "The NAS answers, but its list of disks, RAID groups, pools and volumes is empty: the storage has stopped, or the QTS service that reads it hangs. "
                  "No alert about the storage can open. Open a share, then Storage & Snapshots. Check your backups before you restart the NAS.",
                  f"Rows: {last1}", recovery=f"{no(rows)} or last({rows})>0")
    alert(None, "Processor, memory and network are no longer read", " although the NAS answers SNMP (15m)",
          f"count({cpu},15m)=0 and count({cpu},#1:now-15m)>0 and count({uptime},15m)>=10", "WARNING",
          "The fast SNMP walk fails while the slow one works: no alert about the processor, the memory or a link can open. "
          "Usual cause: the NAS needs more time than the SNMP timeout. Raise {$QNAP.INTERVAL.FAST} to 30s, or the SNMP timeout.", f"CPU: {last1}")
    alert(None, "SMART data is no longer read", " although the NAS answers SNMP (1h)",
          f'count({attrs},1h,"gt","0")=0 and count({attrs},7d,"gt","0")>0 and count({uptime},1h)>=40', "WARNING",
          "The health details of the disks were readable within the last 7 days and no longer are, so a disk that wears out would not be seen. "
          "Open Storage & Snapshots > Disks and start a SMART test. A NAS whose disks sleep, or a disk that answers slowly, can cause it.", f"Attributes: {last1}")
    rise, usual = m("CPU.UTIL.RISE"), f"trendavg({cpu},{WEEK})"
    alert(None, "CPU utilization is far above the last 7 days", f" (>{rise} points above, for 2h)",
          f"trendcount({cpu},{WEEK})>=24 and count({cpu},2h)>=60 and avg({cpu},2h)>{usual}+{rise}", "WARNING",
          "Something new keeps the NAS busy. Malware for QNAP does it: files being encrypted, or a coin miner. Look at Resource Monitor > Processes, and check that your files still open. "
          "A RAID synchronization, a first backup or the indexing of new photos does it too.", f"CPU: {last1}", scope="performance",
          recovery=f"trendcount({cpu},{WEEK})=0 or count({cpu},2h)=0 or avg({cpu},2h)<{usual}+{rise}/2", depends=(standard("High CPU utilization"),))
    n = m("ICMP.LOSS.COUNT")
    alert(None, "Packets are lost again and again", f" ({n} readings or more within 1h)", f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")>={n}', "WARNING",
          "The NAS answers, but some packets are lost all the time: copies are slow and backups can fail. Change the network cable, then try another port of the switch.",
          f"Loss: {last1}", scope="performance", recovery=f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")<{n}/3',
          depends=(standard("High ICMP ping loss"), standard("Unavailable by ICMP ping")))
    alert(None, "QTS version has changed", "", f"count({descr},#2)=2 and change({descr})=1", "INFO",
          "QTS was updated, or another NAS answers at this address. If nobody did it on purpose, look at the automatic update settings and at QuLog Center. "
          "After an update, check that the backup jobs still run. Closes within a day.", f"System: {last1}", scope="notice", manual_close=True)

    # --- A part that leaves its table, while the same walk still brings storage tables. The uptime is not a proof: when the tables come back after a silence,
    #     it can be evaluated just before the disks, and the alert opened and closed within the same second.
    def gone(rule: str, what: str, item: str, priority: str, text: str, last: str) -> dict:
        return alert(rule, f"{what}: Has disappeared", " (15m)", f"count({item},15m)=0 and count({item},#1:now-15m)>0 and count({rows},15m,\"gt\",\"0\")>=10", priority,
                     text + " If it was removed on purpose, close the alert by hand; it is forgotten after 7 days.", f"{last}: {last1}", manual_close=True, depends=(empty,))

    enc, fan, psu, disk, raid, pool, vol, port = (
        f"Enclosure #{IDX} ({{#ENC.MODEL}})", "FAN #{#FAN.IDX}", "PSU #{#PSU.IDX}", "Disk #{#DISK.ID} ({#DISK.MODEL})", "RAID #{#RAID.ID} ({#RAID.DEV})",
        "Pool #{#POOL.ID}", "Volume {#VOL.NAME}", "Interface {#IFNAME}")

    temp = part("enc.temp")
    gone(ENC_RULE, enc, temp, "HIGH", "The NAS no longer sees this enclosure. The disks of an expansion unit are gone with it, and the pools that use them stop. "
         "Check its power and its cable. Do not replace a disk or start a rebuild before it is back.", "Last temperature")
    rise, usual = m("ENC.TEMP.RISE"), f"trendavg({temp},{WEEK})"
    alert(ENC_RULE, f"{enc}: Hotter than the last 7 days", f" (>{rise}°C above, for 1h)", f"trendcount({temp},{WEEK})>=24 and count({temp},1h)>=30 and avg({temp},1h)>{usual}+{rise}", "WARNING",
          "The NAS is much hotter than usual, although it is still below its limits. Usual causes: blocked air inlet, dust, slow fan, hot room, or much more work than usual. "
          "Heat shortens the life of all its disks at once.", f"Current: {last1}", scope="performance",
          recovery=f"trendcount({temp},{WEEK})=0 or count({temp},1h)=0 or avg({temp},1h)<{usual}+{rise}/2",
          depends=(standard(f"{enc}: High temperature"), standard(f"{enc}: Critical temperature")))

    state, speed = part("fan.status"), part("fan.speed")
    gone(FAN_RULE, fan, state, "AVERAGE", "The NAS no longer sees this fan: unplugged or dead. The disks heat up. Check that air comes out of the NAS, then replace the fan.", "Last state")
    alert(FAN_RULE, f"{fan}: Has stopped", " although its state is normal (10m)",
          f'{m("FAN.STOP.CONTROL", "{#FAN.IDX}")}=1 and count({speed},10m)>=5 and max({speed},10m)=0 and trendcount({speed},168h:now/h)>0 and trendmax({speed},168h:now/h)>0'
          f" and count({state},10m)>0 and last({state})=0", "WARNING",
          "This fan was turning within the last 7 days and now stands still, while the NAS says that it is fine. Check that it turns freely and that the temperatures do not rise. "
          "QTS can stop a fan when the NAS is cool (Control Panel > Hardware > Smart Fan): if this is your setting, set {$QNAP.FAN.STOP.CONTROL} to 0 for this fan.",
          f"Speed: {last1}", recovery=f'{no(speed)} or last({speed})>0 or {m("FAN.STOP.CONTROL", "{#FAN.IDX}")}=0')

    state = part("psu.status")
    gone(PSU_RULE, psu, state, "AVERAGE", "The NAS no longer sees this power supply: removed, unplugged or dead. It now depends on the other one alone. Check its cable, its socket and its light.", "Last state")
    alert(PSU_RULE, f"{psu}: State changes again and again", " (>=4 times in 24h)", f"count({state},1d)>=2 and changecount({state},1d)>=4", "AVERAGE",
          "The power comes and goes: loose cable, failing power supply, unstable mains or UPS. Each cut closes on its own, so it is easy to miss. Swap the cables, then the power supply.",
          f"State: {last1}")

    # --- Disks
    text, smart, serial = part("disk.status.str"), part("disk.smart"), part("disk.serial")
    gone(DISK_RULE, disk, text, "HIGH", "The NAS no longer sees this disk: dead, disconnected or pulled out. A RAID group with this disk has lost its redundancy, and a volume without RAID has lost its data. "
         "Check your backups first. Then take the disk out, put it back once, and replace it if it does not come back.", "Last status")
    bad = m("DISK.STATUS.BAD")
    alert(DISK_RULE, f"{disk}: Status tells of a problem", f" ({last1})",
          f'count({text},15m)>0 and find({text},,"iregexp","{bad}")=1 and (count({smart},15m)=0 or last({smart})=0)', "AVERAGE",
          "QTS says that this disk has a problem, although its SMART state is still good. Open Storage & Snapshots > Disks, check your backups, and run a complete SMART test.",
          f"Status: {last1}", recovery=f'{no(text)} or find({text},,"iregexp","{bad}")=0', depends=(standard(f"{disk}: Faulty SMART state"),))
    alert(DISK_RULE, f"{disk}: Has been replaced", " (new serial number)", f"count({serial},#2)=2 and change({serial})=1 and length(last({serial}))>3", "INFO",
          "Another disk is in this bay. Check that the RAID rebuild has started and ends, and update your inventory. If nobody replaced it, the bays may have been mixed up. Closes within a day.",
          f"Serial number: {last1}", scope="notice", manual_close=True)

    # --- SMART attributes. The overrides keep each alert for the attributes that it is about.
    attr = "SMART [{#SMART.DISK}] {#SMART.NAME}"
    raw, value, good = part("smart.raw"), part("smart.val"), part("smart.status")
    abnormal = standard(f"{attr}: Abnormal status")
    calm = f'(count({good},2h)=0 or last({good})="Good")'
    n = m("SMART.PENDING.MAX")
    alert(SMART_RULE, f"{attr}: Sectors cannot be read", f" (>={n})", f"count({raw},30m)>0 and last({raw})>={n} and {calm}", "AVERAGE",
          "The disk cannot read these sectors, so what they hold is lost unless the RAID has a copy. Such a disk often fails within months, and a rebuild that meets such a sector can fail. "
          "Check your backups, start a RAID scrub, and order a disk. Closes when the disk has rewritten or replaced the sectors.", f"Sectors: {last1}",
          recovery=f"{no(raw)} or last({raw})<{n}", depends=(abnormal,))
    grow = alert(SMART_RULE, f"{attr}: Disk is wearing out", " (count has grown within 7 days)", f"count({raw},7d)>=2 and last({raw})>min({raw},7d) and {calm}", "AVERAGE",
                 "The disk gives up more and more sectors, or returns errors to the NAS. One new sector can be harmless; a number that keeps growing means a disk that is dying. "
                 "Check your backups and order a disk. After a disk was replaced or moved, this alert can open without a fault: close it by hand. Closes after 7 days without a new error.",
                 f"Count: {last1}", manual_close=True, depends=(abnormal,), recovery=f"{no(raw)} or last({raw})<=min({raw},7d)")
    n = m("SMART.REALLOC.MAX")
    alert(SMART_RULE, f"{attr}: Many sectors were already replaced", f" (>={n})", f"count({raw},30m)>0 and last({raw})>={n} and {calm}", "WARNING",
          "The disk works on its spare sectors. It can live for years like this, but it is the first one to replace. The number never goes down: raise {$QNAP.SMART.REALLOC.MAX} once you know this disk.",
          f"Sectors: {last1}", scope="capacity", recovery=f"{no(raw)} or last({raw})<{n}", depends=(abnormal, grow))
    n = m("SMART.CABLE.MAX")
    alert(SMART_RULE, f"{attr}: Transfer errors between the disk and the NAS", f" (>={n} new within 24h)", f"count({raw},1d)>=2 and last({raw})-min({raw},1d)>={n} and {calm}", "WARNING",
          "The data is damaged on its way and sent again: bad contact, dirty connector, or failing backplane, rarely the disk itself. Stop the NAS, take the disk out and put it back. "
          "If the errors follow the disk into another bay, replace the disk; if they stay with the bay, the NAS is at fault.", f"Errors: {last1}", scope="performance",
          recovery=f"{no(raw)} or last({raw})-min({raw},1d)<{n}/2", depends=(abnormal,))
    n = m("SSD.LIFE.MIN")
    alert(SMART_RULE, f"{attr}: SSD is near the end of its life", f" (<={n}%)", f"count({value},30m)>0 and last({value})>0 and last({value})<={n} and {calm}", "INFO",
          "By its own count, this SSD has almost used up the writes it was made for. Order another one, and never let two SSDs of one RAID 1 reach the end together. "
          "Information only: these attributes were not checked on a real QNAP with an SSD yet, and some makers count the other way. Compare with Storage & Snapshots > Disks.", f"Life left: {last1}%", scope="capacity",
          recovery=f"{no(value)} or last({value})>{n}", depends=(abnormal,))
    rules[SMART_RULE]["overrides"] = [
        {"name": f"Only {ids}", "step": str(step), "filter": {"conditions": [{"macro": "{#SMART.ID}", "value": ids, "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]},
         "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": words, "discover": "NO_DISCOVER"}]}
        for step, (ids, words) in enumerate((
            (m("SMART.PENDING.IDS"), "Sectors cannot be read"), (m("SMART.GROWTH.IDS"), "Disk is wearing out"), ("^5$", "Many sectors were already replaced"),
            (m("SMART.CABLE.IDS"), "Transfer errors between"), (m("SMART.LIFE.IDS"), "SSD is near the end")), 1)]

    latency = r(f"qnap.disk.latency[{IDX}]")
    usual, ratio, floor = f"trendavg({latency},{WEEK})", m("DISK.LATENCY.RATIO"), m("DISK.LATENCY.MIN")
    alert(PERF_RULE, "Disk perf #{#PERF.BLV}: Much slower than the last 7 days", f" (latency over {ratio} times the average, for 1h)",
          f"trendcount({latency},{WEEK})>=24 and count({latency},1h)>=30 and min({latency},1h)>{ratio}*{usual} and min({latency},1h)>{floor}", "INFO",
          "Each request takes much longer than usual. A dying disk does it before SMART says a word; a rebuild, a scrub or a large copy does it too. Compare the disks in Resource Monitor > Storage. "
          "Information only: the MIB file does not name the unit of this value.", f"Latency: {last1}", scope="performance",
          recovery=f"trendcount({latency},{WEEK})=0 or count({latency},30m)=0 or avg({latency},30m)<0.6*{ratio}*{usual} or max({latency},30m)<{floor}")

    # --- RAID groups and pools
    state = part("raid.status")
    gone(RAID_RULE, raid, state, "HIGH", "The NAS no longer sees this RAID group, so its volumes are gone too. Do NOT create a new RAID group or volume: that would erase the disks. "
         "Check the disks and the expansion unit, then contact QNAP support before anything else.", "Last status")
    long = m("RAID.SYNC.MAX")
    alert(RAID_RULE, f"{raid}: Rebuild or synchronization takes too long", f" (>{long})",
          f'count({state},1h)>0 and count({state},1h:now-{long})>0 and count({state},{long},"iregexp","^Ready")=0 and find({state},,"iregexp","rebuild|sync|recover")=1', "WARNING",
          "Until it ends, a rebuild leaves the data without protection. It may be stuck on a disk with unreadable sectors, or slowed down by users and backups. Look at its progress and at the SMART data of the disks, "
          "and raise its priority in Storage & Snapshots. Very large disks need more than two days: then raise {$QNAP.RAID.SYNC.MAX}.", f"Status: {last1}", scope="performance",
          recovery=f'{no(state)} or find({state},,"iregexp","rebuild|sync|recover")=0')

    def forecast(rule: str, what: str, kind: str, name: str, level: str, priority: str, text: str, depends: tuple, above: str = "") -> dict:
        """The line over 7 days keeps pointing down long after space was freed; the one over 2 days must agree. A day of data is needed first.
        A volume whose size was 0 (locked, not mounted) or changed within 7 days has no usable line."""
        free, size, top = part(f"{kind}.free"), part(f"{kind}.capacity"), m(f"FULL.TIME.{level}")
        week, days = f"timeleft({free},7d,0)", f"timeleft({free},2d,0)"
        # Both levels can be reached by the same value: a dependency is not enough, they exclude each other.
        critical = f"100*last({free})>{m(f'{kind.upper()}.FREE.CRIT')}*last({size})"  # below, the standard alert is enough; a pool without free space by design stays silent
        higher = f" and ({week}>={above} or {days}>={above})" if above else ""
        return alert(rule, f"{what}: {name}", f" (less than {top} at the current pace)",
                     f"count({free},1h:now-1d)>0 and count({size},1h)>0 and min({size},7d)>0 and min({size},7d)=max({size},7d)"
                     f" and {week}>=0 and {week}<{top} and {days}>=0 and {days}<{top} and {critical}{higher}", priority, text, f"Free: {last1}", scope="capacity",
                     recovery=f"{no(free)} or {no(size)} or last({size})=0 or not ({critical}) or {week}>{top}*1.3 or {days}>{top}*1.3", depends=depends)

    state = part("pool.status")
    gone(POOL_RULE, pool, state, "HIGH", "The NAS no longer sees this storage pool, so its volumes are gone too. Do NOT create a new pool: that would erase the disks. "
         "Check the disks and the expansion unit, then contact QNAP support before anything else.", "Last status")
    soon = forecast(POOL_RULE, pool, "pool", "Will soon be full", "HIGH", "HIGH",
                    "When a pool is full, its thin volumes and its snapshots stop: writes fail although the volumes still show free space. "
                    "Delete old snapshots, reduce the snapshot schedule, or add disks.", ())
    hide(soon, f"{pool}: Low free space")

    # --- Volumes
    state, free, size = part("volume.state"), part("volume.free"), part("volume.capacity")
    gone(VOL_RULE, vol, state, "HIGH", "The NAS no longer reports this volume, so its shares are gone. Do NOT create a new volume in its place: that would erase the data. "
         "Look at the RAID group and the pool that hold it, then at Storage & Snapshots.", "Last state")
    bad = m("VOLUME.STATE.BAD")
    unusable = f'find({state},,"iregexp","^Ready")=0 and find({state},,"iregexp","{bad}")=1'
    dead = alert(VOL_RULE, f"{vol}: Data cannot be used normally", f" ({last1})", f"count({state},5m)>=2 and count({state},5m,\"iregexp\",\"^Ready\")=0 and {unusable}", "HIGH",
                 "The volume is locked, not mounted, read-only or faulty: users cannot work and backups fail. An encrypted volume stays locked after a restart until someone unlocks it. "
                 "Look at Storage & Snapshots. If the file system is damaged, copy what can be read before you start a repair.", f"State: {last1}",
                 recovery=f'{no(state)} or find({state},,"iregexp","^Ready")=1 or find({state},,"iregexp","{bad}")=0')
    fine = m("VOLUME.STATE.OK")
    low, crit = standard(f"{vol}: Low free space"), standard(f"{vol}: Critical free space")
    alert(VOL_RULE, f"{vol}: Unusual state", f" ({last1}, for 1h)",
          f'count({state},1h)>=30 and count({state},1h,"iregexp","{fine}")=0 and find({state},,"iregexp","{bad}")=0', "WARNING",
          "The volume has been in this state for an hour: checking, formatting, resizing, or a warning of QTS. Open Storage & Snapshots to see whether it advances. "
          "If this state is normal for you, add it to {$QNAP.VOLUME.STATE.OK}.", f"State: {last1}",
          recovery=f'{no(state)} or find({state},,"iregexp","{fine}")=1', depends=(dead, low, crit))
    soon = forecast(VOL_RULE, vol, "volume", "Will soon be full", "HIGH", "HIGH",
                    "At the pace of the last 7 days, confirmed by the last 2 days, backups and copies will fail within days. "
                    "Find what grows (Storage & Snapshots, or File Station > Properties), empty the recycle bins, delete old versions of backups, or extend the volume.", ())
    later = forecast(VOL_RULE, vol, "volume", "Will be full within weeks", "WARN", "WARNING",
                     "At the pace of the last 7 days, confirmed by the last 2 days, the volume will be full within weeks. There is still time to clean up, to keep fewer backup versions, or to order disks.",
                     (soon,), above=m("FULL.TIME.HIGH"))
    hide(soon, f"{vol}: Low free space")
    hide(later, f"{vol}: Low free space")
    same = f"count({size},1h)>0 and last({size})>0 and min({size},1d)=max({size},1d) and count({free},1d)>=2"
    grown, removed = f"100*(max({free},1d)-last({free}))", f"100*(last({free})-min({free},1d))"
    n = m("VOLUME.GROWTH.MAX", "{#VOL.NAME}")
    alert(VOL_RULE, f"{vol}: Unusual growth", f" (more than {n}% of its size within 24h)", f"{same} and {grown}>{n}*last({size})", "WARNING",
          "Much more was written than on a normal day: a backup that starts again from zero, a runaway log or camera, a large copy, or files encrypted by malware. Check that your files still open. "
          "Expected after a large copy: close it by hand.", f"Free: {last1}", scope="capacity", manual_close=True,
          recovery=f"{no(free)} or {no(size)} or {grown}<0.5*{n}*last({size}) or last({size})=0", depends=(crit, soon))
    n = m("VOLUME.DELETED.MAX", "{#VOL.NAME}")
    alert(VOL_RULE, f"{vol}: Much data was deleted", f" (more than {n}% of its size within 24h)", f"{same} and {removed}>{n}*last({size})", "WARNING",
          "A large part of the volume was emptied: a cleanup, old snapshots or backups removed, or a mistake or an attack that deletes the files or the backups. "
          "If nobody did it on purpose, act now: stop the backup jobs that would copy the loss, then restore from the recycle bin or a snapshot.", f"Free: {last1}", scope="notice", manual_close=True,
          recovery=f"{no(free)} or {no(size)} or {removed}<0.5*{n}*last({size}) or last({size})=0")

    # --- Network
    state, speed, bad_in, bad_out = (part(f"net.if.{k}") for k in ("status", "speed", "in.err", "out.err"))
    down, watched = standard(f"{port}: Link down"), m("IFCONTROL", "{#IFNAME}")
    n = m("IF.CHANGES.HOUR", "{#IFNAME}")
    alert(IF_RULE, f"{port}: Link keeps going down and up", f" (>={n} changes in 1h)", f"{watched}=1 and count({state},1h)>=2 and changecount({state},1h)>={n}", "WARNING",
          "Copies and backups are cut each time. Change the cable, then try another port of the switch.", f"State: {last1}", depends=(down,))
    alert(IF_RULE, f"{port}: Link is slower than before", " (for 15m)",
          f'{m("IF.SPEEDCONTROL", "{#IFNAME}")}=1 and count({speed},#1:now-15m)>0 and last({speed})>0 and last({speed})<max({speed},7d) and last({speed},#1:now-15m)=last({speed})'
          f' and count({state},15m)>=5 and count({state},15m,"ne","1")=0', "WARNING",
          "The port works below its best speed of the last 7 days, for example 100 Mbit/s instead of 1 Gbit/s: a nightly backup may no longer end before the morning. "
          "Most often one damaged pair in the cable. Closes after 7 days.", f"Speed: {last1}", scope="performance")
    n = m("IF.ERRORS.MAX", "{#IFNAME}")
    total = f"avg({bad_in},15m)+avg({bad_out},15m)"
    alert(IF_RULE, f"{port}: Frames are damaged", f" (>{n} per second for 15m)", f"count({bad_in},15m)>=5 and count({bad_out},15m)>=5 and {total}>{n}", "WARNING",
          "Damaged frames are sent again, so copies are slow. Change the cable, then the port of the switch.", "In: {ITEM.LASTVALUE1}/s, out: {ITEM.LASTVALUE2}/s", scope="performance",
          recovery=f"count({bad_in},15m)=0 or count({bad_out},15m)=0 or {total}<{n}/2")

    x.tpl["macros"] += [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Added alerts: disk, RAID group, pool, volume, enclosure, fan or power supply that disappears; unreadable or replaced sectors, worn SSD; rebuild that never ends; "
        "locked or read-only volume; date at which a volume is full; unusual growth or deletion; repeated restarts; data that is no longer read.\n"
        "It cannot see whether a backup job succeeded: QTS does not tell it by SNMP.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
