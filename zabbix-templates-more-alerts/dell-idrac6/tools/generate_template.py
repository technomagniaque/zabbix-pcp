#!/usr/bin/env python3
"""Generate the "extended alerts" version of the Dell iDRAC6 template.

Starts from ../../zabbix-templates/dell-idrac6/ (never modified) and adds alerts, plus the items they need.
An iDRAC6 answers one health value for the whole server; the failed part is only named in the platform event
traps (PET) that it sends. Their numbers and severities come from Dell's DELL-ASF-MIB (DcAsfSrv.mib).

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_dell_idrac6_snmp.yaml"]
VERSION = "7.0-1"
STATUS = "dell.server.status[globalSystemStatus]"
UPTIME = "dell.server.net.uptime[snmpEngineTime]"
SYSUPTIME = "dell.server.hw.uptime[sysUpTime]"
SERIAL = "dell.server.hw.serialnumber[systemServiceTag]"
URL = "dell.server.hw.url[drsProductURL]"
SHORT = "dell.server.hw.short_name[drsProductShortName]"
TRAPS = "snmptrap.fallback"
EVENT = "dell.server.pet.event"
BADCOMM = "dell.server.snmp.bad_community[snmpInBadCommunityNames]"
P = "Dell iDRAC6: "

MACROS = [
    ("CRITICAL.TIME", "10m", "High threshold for the time spent in critical state."),
    ("STATUS.CHANGES.MAX", "4", "Warning threshold for the number of changes of the overall health status within 24h."),
    ("STATUS.NODATA", "13h", "Average threshold for the time without any health status while SNMP answers. Must be much more than {$IDRAC6.INTERVAL.SLOW}."),
    ("SILENT.TIME", "30m", "Average threshold for the time without any SNMP answer."),
    ("RESTART.COUNT.MAX", "3", "Average threshold for the number of restarts of the iDRAC6 within 24h."),
    ("INTERVAL.SNMPSTATS", "5m", "Polling interval of the counter of refused SNMP requests."),
    ("BADCOMMUNITY.MAX", "10", "Warning threshold for the number of SNMP requests refused within 1h because of a wrong community."),
    ("TRAP.KEEP", "1d", "An alert raised by a trap closes after this time without another trap of the same kind, if the overall health is OK."),
]

# number: (family, level, text). Levels follow the severity of the MIB: CRITICAL, WARNING/MINOR, INFORMATIONAL.
C, W, OK, INFO = "critical", "warning", "ok", "info"
PET = {
    1001: ("test", INFO, "Test trap"),
    262400: ("fan", W, "Fan is about to fail"), 262528: ("fan", OK, "Fan warning cleared"),
    262402: ("fan", C, "Fan failure"), 262530: ("fan", OK, "Fan failure cleared"),
    264962: ("fan_redundancy", W, "Fan redundancy degraded"), 264961: ("fan_redundancy", C, "Fan redundancy lost"),
    264960: ("fan_redundancy", OK, "Fan redundancy is back"),
    552705: ("psu", C, "Power supply failure"), 552833: ("psu", OK, "Power supply failure cleared"),
    552706: ("psu", W, "Power supply warning"), 552834: ("psu", OK, "Power supply warning cleared"),
    552707: ("psu", C, "Power supply AC lost"), 552835: ("psu", OK, "Power supply AC restored"),
    552832: ("psu", C, "Power supply removed"), 552704: ("psu", OK, "Power supply inserted"),
    552710: ("psu", C, "Power supply mismatch"), 552838: ("psu", OK, "Power supply mismatch cleared"),
    527106: ("psu_redundancy", W, "Power supply redundancy degraded"), 527105: ("psu_redundancy", C, "Power supply redundancy lost"),
    527104: ("psu_redundancy", OK, "Power supply redundancy is back"),
    65792: ("temperature", W, "Under-temperature warning"), 65920: ("temperature", OK, "Under-temperature warning cleared"),
    65794: ("temperature", C, "Under-temperature problem"), 65922: ("temperature", OK, "Under-temperature problem cleared"),
    65799: ("temperature", W, "Over-temperature warning"), 65927: ("temperature", OK, "Over-temperature warning cleared"),
    65801: ("temperature", C, "Over-temperature problem"), 65929: ("temperature", OK, "Over-temperature problem cleared"),
    131328: ("voltage", W, "Under-voltage warning"), 131456: ("voltage", OK, "Under-voltage warning cleared"),
    131330: ("voltage", C, "Under-voltage problem"), 131458: ("voltage", OK, "Under-voltage problem cleared"),
    131335: ("voltage", W, "Over-voltage warning"), 131463: ("voltage", OK, "Over-voltage warning cleared"),
    131337: ("voltage", C, "Over-voltage problem"), 131465: ("voltage", OK, "Over-voltage problem cleared"),
    131841: ("voltage", C, "Voltage problem"), 131840: ("voltage", OK, "Voltage problem cleared"),
    2715392: ("battery", W, "Battery low"), 2715520: ("battery", OK, "Battery low cleared"),
    2715393: ("battery", C, "Battery failure"), 2715521: ("battery", OK, "Battery failure cleared"),
    356096: ("intrusion", C, "Chassis opened"), 356224: ("intrusion", OK, "Chassis closed"),
    487168: ("processor", C, "CPU internal error"), 487296: ("processor", OK, "CPU internal error cleared"),
    487169: ("processor", C, "CPU thermal trip"), 487297: ("processor", OK, "CPU thermal trip cleared"),
    487170: ("processor", C, "CPU self-test failure"), 487298: ("processor", OK, "CPU self-test failure cleared"),
    487173: ("processor", C, "CPU configuration error"), 487301: ("processor", OK, "CPU configuration error cleared"),
    487176: ("processor", C, "CPU disabled"), 487304: ("processor", OK, "CPU enabled"),
    487303: ("processor", C, "CPU not present"), 487175: ("processor", OK, "CPU present"),
    487178: ("processor", W, "CPU slowed down"), 487306: ("processor", OK, "CPU speed is back to normal"),
    1076996: ("log", C, "System event log full"), 1076994: ("log", OK, "System event log cleared"),
    2322176: ("watchdog", C, "Watchdog expired"), 2322177: ("watchdog", C, "Watchdog has reset the server"),
    2322178: ("watchdog", C, "Watchdog has powered the server off"), 2322179: ("watchdog", C, "Watchdog has power cycled the server"),
    2322180: ("power", W, "System power use is high"), 2322181: ("power", OK, "System power warning cleared"),
    2322182: ("power", C, "System power use is critical"), 2322183: ("power", OK, "System power problem cleared"),
    552711: ("power", W, "System needs more power than the supplies give (warning)"), 552839: ("power", OK, "System power warning cleared"),
    12611334: ("power", C, "System needs more power than the supplies give"), 12611462: ("power", OK, "System power problem cleared"),
    1404932: ("sdcard", C, "SD card failure"), 1404935: ("sdcard", W, "SD card is write protected"),
    1405056: ("sdcard", OK, "SD card present"), 1404928: ("sdcard", INFO, "SD card not present"),
    1379074: ("sdcard", W, "SD card redundancy degraded"), 1379073: ("sdcard", C, "SD card redundancy lost"),
    1379072: ("sdcard", OK, "SD card redundancy is back"),
    13201152: ("sdcard", INFO, "Internal dual SD module present"), 13201280: ("sdcard", C, "Internal dual SD module absent"),
    13201153: ("sdcard", W, "Internal dual SD module offline"), 13201281: ("sdcard", OK, "Internal dual SD module online"),
    13201154: ("sdcard", C, "Internal dual SD module failure"), 13201282: ("sdcard", OK, "Internal dual SD module is normal"),
    13201155: ("sdcard", W, "Internal dual SD module is write protected"), 13201283: ("sdcard", OK, "Internal dual SD module is writable"),
    13175552: ("sdcard", OK, "Internal dual SD module is redundant"), 13175553: ("sdcard", C, "Internal dual SD module redundancy lost"),
    13175555: ("sdcard", INFO, "Internal dual SD module is not redundant"),
}

# family: (item name, {level: (alert, severity, what to do)}, families whose critical alert hides these ones)
FAMILIES = {
    "fan": ("Fan", {
        C: ("Fan has failed", "HIGH", "A fan is stopped or too slow: the others speed up, and another failure overheats the server. Find the fan in the iDRAC6 web page (System > Fans) and replace it; it can be done with the server running on most models."),
        W: ("Fan is about to fail", "WARNING", "A fan reports a predictive failure. Order a spare part and replace it before it stops.")}, ()),
    "fan_redundancy": ("Fan redundancy", {
        C: ("Fan redundancy is lost", "HIGH", "One more fan failure overheats the server. Look for a failed or missing fan in the iDRAC6 web page (System > Fans)."),
        W: ("Fan redundancy is degraded", "WARNING", "A fan is missing or weak. Look at System > Fans in the iDRAC6 web page.")}, ("fan",)),
    "psu": ("Power supply", {
        C: ("Power supply has failed, was removed or has lost its input", "HIGH", "The server runs on its other power supply, if it has one. \"AC lost\" means the cable, the outlet, the breaker or the UPS that feeds it; other texts mean the power supply itself. Fix it before you touch the other one."),
        W: ("Power supply reports a warning", "WARNING", "The power supply announces a failure. Plan its replacement.")}, ()),
    "psu_redundancy": ("Power supply redundancy", {
        C: ("Power supply redundancy is lost", "HIGH", "The server runs on one power supply: its failure stops everything. Check both supplies, their cables and what feeds them."),
        W: ("Power supply redundancy is degraded", "WARNING", "The power supplies no longer cover each other completely. Check both supplies and the power budget in the iDRAC6 web page.")}, ("psu",)),
    "temperature": ("Temperature", {
        C: ("Temperature is critical", "HIGH", "The server may slow down or power off to protect itself. Check the cooling of the room, blocked air inlets and the fans, and stop what can be stopped."),
        W: ("Temperature is out of its normal range", "AVERAGE", "The next level is critical. Check the cooling of the room, blocked air inlets and the fans.")}, ()),
    "voltage": ("Voltage", {
        C: ("Voltage is critical", "HIGH", "A voltage inside the server is outside its limits: unexpected stops and damage are possible. Read the name of the sensor in the system event log, then check the power supplies, the voltage regulators and the system board."),
        W: ("Voltage is out of its normal range", "AVERAGE", "A voltage inside the server drifts. Read the name of the sensor in the system event log.")}, ()),
    "battery": ("Battery", {
        C: ("Battery has failed", "AVERAGE", "CMOS battery: BIOS settings and the clock are lost at the next power cut. RAID controller battery: the write cache is turned off. The system event log says which one; replace it."),
        W: ("Battery is low", "WARNING", "CMOS or RAID controller battery. The system event log says which one; order a spare part.")}, ()),
    "intrusion": ("Chassis intrusion", {
        C: ("Chassis was opened", "AVERAGE", "The cover is open or was removed. If nobody works on this server, go and look: the air flow is wrong with an open cover, and somebody has access to the disks.")}, ()),
    "processor": ("Processor", {
        C: ("Processor has failed", "HIGH", "Internal error, thermal trip, failed self-test, disabled or missing processor. The server may have stopped or run with fewer cores and less memory. Read the system event log before restarting."),
        W: ("Processor is slowed down", "WARNING", "The processor reduces its speed because of heat or of a power limit. Check the temperatures, the fans and the power supplies.")}, ()),
    "log": ("System event log", {
        C: ("System event log is full, new hardware events are lost", "AVERAGE", "Save the log, read it, then clear it (iDRAC6 web page, System > Logs, or ipmitool sel). Until then nothing more is recorded. This alert only closes when the iDRAC6 announces that the log was cleared, or by hand.")}, ()),
    "watchdog": ("Watchdog", {
        C: ("Watchdog has expired, the operating system was hung", "HIGH", "The operating system no longer answered, and the iDRAC6 may have reset, stopped or power cycled the server. Check that it is running, then read its logs and the system event log.")}, ()),
    "power": ("Power consumption", {
        C: ("Power consumption is critical", "HIGH", "The server needs more power than its supplies or its limit allow: it may slow down or stop. Reduce the load and check that every supply works."),
        W: ("Power consumption is too high", "WARNING", "The server is near its power limit. Check the load, the power budget and that every supply works.")}, ()),
    "sdcard": ("SD card", {
        C: ("SD card has failed or its redundancy is lost", "AVERAGE", "A hypervisor that starts from this module may not start again. Do not restart the server; back up its configuration and replace the card."),
        W: ("SD card needs attention", "WARNING", "The card is write protected or offline, or its mirror is degraded. Look at the SD card page of the iDRAC6.")}, ()),
}

# Numeric form, or the form written by net-snmp when DELL-ASF-MIB is loaded.
JS_EVENT = ("var known = " + json.dumps({str(n): f"[{f}] {lv}: {t}" for n, (f, lv, t) in PET.items()}, indent=0) + ";\n"
            + r"""var m = String(value).match(/(?:\.3183\.1\.1|asfPetEvts)(?:\.0)?\.(\d{4,10})(?!\d)/);
if (!m) return '';
return (known[m[1]] || '[other] unknown: Event') + ' (' + m[1] + ')';""")


def build(filename: str) -> dict:
    x = extend.Extended("dell-idrac6", filename)
    status, uptime = x.ref(STATUS), x.ref(UPTIME)
    top = x.export.setdefault("triggers", [])

    def single(key: str, *args, **kw) -> dict:
        t = x.trigger(*args, **kw)
        x.item(key).setdefault("triggers", []).append(t)
        return t

    # --- Restart
    loop = f'(count({uptime},1d)>=2 and changecount({uptime},1d,"dec")>={{$IDRAC6.RESTART.COUNT.MAX}})'
    restarted = x.trigger_named(P + "Controller has been restarted")
    restarted["expression"] = f"last({uptime})<10m and {loop}=0"
    single(UPTIME, P + "Controller keeps restarting (>={$IDRAC6.RESTART.COUNT.MAX} times in 24h)", loop, "AVERAGE",
           "The iDRAC6 restarts again and again, so hardware faults and remote control are lost in between. Check its network cable and its firmware, then unplug the server for a minute if nothing helps: the iDRAC6 keeps running on standby power.",
           opdata="Uptime: {ITEM.LASTVALUE1}")
    single(UPTIME, P + "No SNMP answer for {$IDRAC6.SILENT.TIME}, remote management is lost", f"nodata({uptime},{{$IDRAC6.SILENT.TIME}})=1", "AVERAGE",
           "Not a short network cut: a hardware fault would go unseen, and the console and remote power control are probably lost too. Try the web page, then restart the iDRAC6 from the operating system (racadm racreset or ipmitool mc reset cold); the server itself keeps running.",
           opdata="Last uptime: {ITEM.LASTVALUE1}")

    # --- Overall health
    critical = f"last({status})={{$DELL.SNMP.HEALTH.STATUS.CRIT}}"
    # One value can close "critical state" and "warning state", which waits for it. Zabbix then forgets the end of the second one and closes it at
    # the next stored value: with a value stored when it changes, up to 6 hours later. The status is stored at each reading.
    item = x.item(STATUS)
    item["preprocessing"] = [s for s in item["preprocessing"] if s["type"] != "DISCARD_UNCHANGED_HEARTBEAT"]
    if not item["preprocessing"]:
        del item["preprocessing"]
    # The uptime, read at each poll, makes the server evaluate these again even when the status is missing.
    tick = f"last({uptime})>0"
    top.append(x.trigger(
        P + "System has been in critical state for {$IDRAC6.CRITICAL.TIME}",
        f"{critical} and last({status},#1:now-{{$IDRAC6.CRITICAL.TIME}})={{$DELL.SNMP.HEALTH.STATUS.CRIT}} and count({status},{{$IDRAC6.CRITICAL.TIME}},\"ne\",{{$DELL.SNMP.HEALTH.STATUS.CRIT}})=0 and {tick}", "HIGH",
        "A part has failed and it is not a passing state. The iDRAC6 does not tell which one by SNMP: open its web page (System > Properties) or read the system event log. A trap alert, if traps are configured, names the part.",
        opdata="Current state: {ITEM.LASTVALUE1}"))
    top.append(x.trigger(
        P + "Health status changes again and again (>={$IDRAC6.STATUS.CHANGES.MAX} times in 24h)",
        f"count({status},1d)>=2 and changecount({status},1d)>={{$IDRAC6.STATUS.CHANGES.MAX}} and {tick}", "WARNING",
        "Each problem closes on its own, so nobody sees the series: loose power cable, failing fan, value at the edge of a limit. The system event log has one line for each change.",
        opdata="Current state: {ITEM.LASTVALUE1}"))
    # Two readings: after a restart, the status can be read just before the uptime, whose last value is then the one from before the restart.
    top.append(x.trigger(
        P + "Health status is unknown", f'count({status},#2,"lt","3")+count({status},#2,"gt","6")=2 and last({uptime})>=10m', "WARNING",
        "The iDRAC6 answers \"other\", \"unknown\" or a value outside its MIB, more than 10 minutes after its start: a hardware fault would not be seen. Open its web page, then restart the iDRAC6 if its sensors are empty.",
        opdata="Current state: {ITEM.LASTVALUE1}"))
    top.append(x.trigger(
        P + "Health status is no longer reported",
        f"nodata({status},{{$IDRAC6.STATUS.NODATA}})=1 and nodata({uptime},{{$IDRAC6.SILENT.TIME}})=0 and count({uptime},{{$IDRAC6.SILENT.TIME}}:now-{{$IDRAC6.SILENT.TIME}})>0", "AVERAGE",
        "SNMP answers, but not for the health of the server: the last known state stays displayed and a fault would not be seen. Look at the error of the item, then restart the iDRAC6.",
        opdata="Last state: {ITEM.LASTVALUE1}"))

    # --- Identity
    single(SERIAL, P + "Service Tag is empty", f"length(last({x.ref(SERIAL)}))=0", "WARNING",
           "The Service Tag is lost, usually after the replacement of the system board. Support and warranty need it: write it again with the Dell tool for that.",
           opdata="Service Tag: {ITEM.LASTVALUE1}", scope="notice")
    single(URL, P + "Management address has changed", f"last({x.ref(URL)},#1)<>last({x.ref(URL)},#2)", "WARNING",
           "The address or port of the web page changed. If nobody did it, the iDRAC6 was reset to its default settings, default password included, or somebody has access to it. Closes by itself within 12 hours.",
           opdata="Address: {ITEM.LASTVALUE1}", scope="security", manual_close=True)
    single(SHORT, P + "This controller is not an iDRAC6", f'find({x.ref(SHORT)},,"iregexp","idrac6")=0', "INFO",
           "This template only knows the iDRAC6 of the 11th generation of servers. For another controller, use the template made for it: some alerts would stay silent.",
           opdata="Product: {ITEM.LASTVALUE1}", scope="notice")

    # --- Refused SNMP requests
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{BADCOMM}"), "name": "SNMP requests with a wrong community", "type": "SNMP_AGENT", "snmp_oid": "get[1.3.6.1.2.1.11.4.0]",
        "key": BADCOMM, "delay": "{$IDRAC6.INTERVAL.SNMPSTATS}", "history": "{$IDRAC6.HISTORY.SLOW}", "trends": "{$IDRAC6.TRENDS}",
        "description": "MIB: SNMPv2-MIB::snmpInBadCommunityNames. Requests refused since the previous poll.",
        "preprocessing": [{"type": "SIMPLE_CHANGE", "parameters": [""]}],
        "tags": [{"tag": "component", "value": "security"}]})
    single(BADCOMM, P + "SNMP requests are refused (wrong community)", f"sum({x.ref(BADCOMM)},1h)>={{$IDRAC6.BADCOMMUNITY.MAX}}", "WARNING",
           "Somebody, or a monitoring tool with old settings, asks this iDRAC6 with a wrong community. The iDRAC6 does not say who: look for the source in the logs of the firewall or of the switch.",
           opdata="Refused since the last poll: {ITEM.LASTVALUE1}", scope="security")

    # --- Platform event traps
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{EVENT}"), "name": "Last platform event", "type": "DEPENDENT", "key": EVENT, "delay": "0", "history": "{$IDRAC6.HISTORY.SLOW}",
        "value_type": "CHAR", "trends": "0",
        "description": "Platform event trap (PET, enterprise 3183.1.1) sent by the iDRAC6, decoded with DELL-ASF-MIB: [family] level: text (number). Other traps are ignored.",
        # Zabbix drops error_handler from a JavaScript step without a word: the next step discards the other traps.
        "preprocessing": [{"type": "JAVASCRIPT", "parameters": [JS_EVENT]},
                          {"type": "REGEX", "parameters": [r"^(\[.+)$", r"\1"], "error_handler": "DISCARD_VALUE"}],
        "master_item": {"key": TRAPS}, "tags": [{"tag": "component", "value": "event"}],
        "triggers": [x.trigger(P + "Platform event is not known by this template", f'find({x.ref(EVENT)},#1,"like","[other]")=1', "INFO",
                               "The iDRAC6 sent an event whose number is not in DELL-ASF-MIB. Read the system event log, then close this problem by hand.",
                               opdata="{ITEM.LASTVALUE1}", scope="notice", manual_close=True)]})
    criticals: dict[str, dict] = {}
    for family, (label, alerts, hidden_by) in FAMILIES.items():
        key = f"dell.server.pet.state[{family}]"
        ref = x.ref(key)
        x.tpl["items"].append({
            "uuid": x.uid(f"item/{key}"), "name": f"Platform event: {label}", "type": "DEPENDENT", "key": key, "delay": "0", "history": "{$IDRAC6.HISTORY.SLOW}",
            "value_type": "CHAR", "trends": "0",
            "description": "Last event of this family. No value until the iDRAC6 sends one.",
            "preprocessing": [{"type": "REGEX", "parameters": [rf"^\[{family}\] ((?:critical|warning|ok): .+)$", r"\1"], "error_handler": "DISCARD_VALUE"}],
            "master_item": {"key": EVENT}, "tags": [{"tag": "component", "value": "event"}]})
        cleared = f'count({ref},#1,"regexp","^ok:")=1'
        recovery = cleared if family == "log" else f"last({status})=3 and ({cleared} or nodata({ref},{{$IDRAC6.TRAP.KEEP}})=1)"
        for level, (name, severity, todo) in alerts.items():
            depends = [criticals[f] for f in (*hidden_by, family) if f in criticals]
            problem = f'count({ref},#1,"regexp","^{level}:")=1'
            if family != "log":
                # Zabbix only closes a problem whose problem expression is false again, and opens it anew after a manual close
                # when it is still true: the event opens the alert when it comes, then only the recovery expression decides.
                problem += f" and nodata({ref},2m)=0"
            t = x.trigger(P + name, problem, severity, todo, opdata="{ITEM.LASTVALUE1}",
                          scope="security" if family == "intrusion" else "availability", recovery=recovery, manual_close=True, depends=tuple(depends))
            (x.item(key).setdefault("triggers", []) if family == "log" else top).append(t)
            if level == C:
                criticals[family] = t

    x.tpl["macros"] += [{"macro": "{$IDRAC6." + n + "}", "value": v, "description": t} for n, v, t in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "By polling: lasting critical state, unstable, unknown or missing health status, silent or restarting iDRAC6, changed address, refused SNMP requests.\n"
        "By platform event traps, to be configured on the iDRAC6 and on the Zabbix server: fan, power supply, redundancy, temperature, voltage, battery, chassis intrusion, processor, full event log, watchdog, power consumption, SD card.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
