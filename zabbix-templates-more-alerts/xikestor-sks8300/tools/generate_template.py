#!/usr/bin/env python3
"""Build the extended alerts version of the XikeStor SKS8300 template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_xikestor_sks8300_snmp.yaml"]
LABEL = "XikeStor SKS8300: "
IF_RULE, CHASSIS_RULE = "sks8300.if.discovery", "sks8300.chassis.discovery"
UPTIME, PING, LOSS, SNMP = "sks8300.system.uptime", "icmpping", "icmppingloss", "zabbix[host,snmp,available]"
CPU, CPU_LONG, MEMORY = "sks8300.cpu.util[1m]", "sks8300.cpu.util[5m]", "sks8300.memory.util"
IF_WALK, UNIPOE_WALK, ENTITY_WALK = "sks8300.if.walk", "sks8300.unipoe.walk", "sks8300.entity.walk"
PORTS_UP, CONFIG_SIZE, IMAGE_SIZE = "sks8300.if.ports.up", "sks8300.flash.config.size", "sks8300.flash.image.size"
UNIPOE = "1.3.6.1.4.1.52208.100.1.11"
WEEK = "168h:now/h-24h"  # hourly trends of 7 days; the last 24 hours are left out, or a change would become its own reference
MONTH_AGO = "24h:now/h-672h"  # one day, 4 weeks ago
IDX, NAME = "{#SNMPINDEX}", "{#IFNAME}"

MACROS = [
    ("IF.CRITICAL", "0", "Set to 1, with the interface name as context, for each port that must never go down (uplink, server, storage, access point)."),
    ("IF.SPEEDCONTROL", "0", "Set to 1, with the interface name as context, to be told when this port is slower than before. Always on for the ports of {$SKS8300.IF.CRITICAL}. "
     "Off by default: a computer that is switched off often keeps a slow link."),
    ("IF.SPEED.MIN", "0", "Lowest normal speed of a port, in Mbit/s, with the interface name as context: 10000 for a 10G link. 0 = compare only with the last 7 days."),
    ("IF.CHANGES.HOUR", "8", "Warning threshold for the changes of state of a port within 1 hour. A cut and its return count for two."),
    ("IF.CHANGES.DAY", "6", "Average threshold for the changes of state of an important port within 24 hours, without those of a restart of the switch."),
    ("IF.LOST.MIN", "3", "Average threshold for the number of ports that lose their link within a few minutes. At least half of the active ports must also be lost."),
    ("CPU.UTIL.SATURATED", "97", "Average threshold for the 5-minute CPU average, in %, when it is reached all the time for 30 minutes."),
    ("CPU.UTIL.RISE", "25", "Warning threshold for the CPU utilization of the last hour, in points above the average of the last 7 days."),
    ("MEMORY.UTIL.EXHAUSTED", "97", "High threshold for the memory utilization, in %, when it is reached all the time for 10 minutes."),
    ("MEMORY.UTIL.RISE", "15", "Warning threshold for the memory utilization of the last hour, in points above the average of the last 7 days."),
    ("MEMORY.UTIL.GROWTH", "8", "Warning threshold for the memory utilization of the last 24 hours, in points above the same day 4 weeks ago."),
    ("ICMP.LOSS.MINUTES", "15", "Warning threshold for the number of minutes with some lost packets within 1 hour. Minutes without any answer are not counted."),
    ("CONTACT.LOST.DAY", "4", "Warning threshold for the number of times the switch stops answering to ping within 24 hours, without its restarts."),
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24 hours."),
]

JS_PORTS_UP = """
// Number of Ethernet ports (ifType 6) whose ifOperStatus is up, from the walk of the interface states.
var type = {}, state = {}, re = /^\\.?1\\.3\\.6\\.1\\.2\\.1\\.2\\.2\\.1\\.([38])\\.(\\d+) = (?:[A-Za-z0-9-]+: )?(\\d+)/, found = 0, up = 0;
value.split('\\n').forEach(function (line) {
    var m = re.exec(line);
    if (m) {
        (m[1] === '3' ? type : state)[m[2]] = m[3];
        found += m[1] === '8' ? 1 : 0;
    }
});
if (!found) {
    throw 'no ifOperStatus in the walk';
}
Object.keys(state).forEach(function (i) {
    up += type[i] === '6' && state[i] === '1' ? 1 : 0;
});
return up;
"""
JS_MEMORY = """
// Used memory in %, both values from the same walk.
function read(n) {
    var m = new RegExp('(?:^|\\\\n)\\\\.?1\\\\.3\\\\.6\\\\.1\\\\.4\\\\.1\\\\.52208\\\\.100\\\\.1\\\\.11\\\\.' + n + '\\\\.0 = (?:[A-Za-z0-9-]+: )?(\\\\d+)').exec(value);
    if (!m) {
        throw 'value ' + n + ' is missing';
    }
    return Number(m[1]);
}
var total = read(6);
if (total <= 0) {
    throw 'the size is 0';
}
return read(7) * 100 / total;
"""


def js_file(pattern: str) -> str:
    """Size of the largest file of the flash listing whose name matches ``pattern``, 0 without any."""
    return f"""
// Listing of the flash, one line per file: "-rw-  2149  startup.cfg". 0 when the listing is complete but the file is not there.
var size = 0, files = 0;
if (!/Size:\\s*[0-9]/.test(value)) {{
    throw 'not a flash listing';
}}
value.split('\\n').forEach(function (line) {{
    var m = /^\\s*-[rwx-]+\\s+(\\d+)\\s+(\\S+)\\s*$/.exec(line);
    if (m) {{
        files++;
        size = {pattern}.test(m[2]) ? Math.max(size, Number(m[1])) : size;
    }}
}});
if (!files) {{
    throw 'no file in the listing';
}}
return size;
"""


def m(name: str, context: str = "") -> str:
    return "{$SKS8300." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("xikestor-sks8300", filename)
    rules = {r["key"]: r for r in x.tpl["discovery_rules"]}
    r = x.ref
    port_if = f"Interface {NAME}({{#IFALIAS}}): "

    def standard(name: str) -> dict:
        pool = list(x.triggers())
        for rule in rules.values():
            pool += rule.get("trigger_prototypes", [])
            for i in rule["item_prototypes"]:
                pool += i.get("trigger_prototypes", [])
        return next(t for t in pool if t["name"] == LABEL + name)

    def hide(by: dict, *names: str) -> None:
        """A standard alert that says less than a new one waits for it."""
        for name in names:
            t = standard(name)
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    def alert(rule: str | None, name: str, detail: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        t = x.trigger(LABEL + name, expression, priority, text, opdata=last, **kw)
        out: dict = {}
        for k, v in t.items():  # event_name comes right after name, as in the standard version
            out[k] = v
            if k == "name" and detail:
                out["event_name"] = LABEL + name + detail
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home, kind = (rules[rule], "trigger_prototypes") if rule else (x.export, "triggers")
        if len(keys) == 1:
            home = next(i for i in (rules[rule]["item_prototypes"] if rule else x.tpl["items"]) if i["key"] in keys)
        home.setdefault(kind, []).append(out)
        return out

    def dependent(key: str, name: str, text: str, component: str, master: str, steps: list[dict], **extra) -> str:
        x.tpl["items"].append({"uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0", "history": m("HISTORY"), "trends": "0"}
                              | extra | {"description": text, "preprocessing": steps, "master_item": {"key": master}, "tags": [{"tag": "component", "value": component}]})
        return r(key)

    # --- A value that is missing from an answer is left out. In the standard version it makes the item unsupported, and Zabbix then
    #     evaluates none of the alerts that read it.
    for node in x.tpl["items"] + [i for rule in rules.values() for i in rule["item_prototypes"]]:
        for step in node.get("preprocessing", []):
            if step["type"] in ("SNMP_WALK_VALUE", "REGEX") and "error_handler" not in step:
                step["error_handler"] = "DISCARD_VALUE"
    # An unreadable answer leaves the discovered objects as they are: an empty list would switch off their items at once
    for key in (IF_RULE, CHASSIS_RULE):
        rules[key]["preprocessing"][0]["error_handler"] = "DISCARD_VALUE"
    # State, speed and duplex are stored at each reading: an alert can count several readings, and is evaluated every minute
    for i in rules[IF_RULE]["item_prototypes"]:
        if i["key"].startswith(("sks8300.if.status[", "sks8300.if.admin[", "sks8300.if.speed[", "sks8300.if.duplex[")):
            i["preprocessing"] = [s for s in i["preprocessing"] if s["type"] != "DISCARD_UNCHANGED_HEARTBEAT"]
    # A calculated item is unsupported until the first values, and goes on with the last ones when the walk stops
    i = x.item(MEMORY)
    i.pop("params")
    i |= {"type": "DEPENDENT", "delay": "0", "master_item": {"key": UNIPOE_WALK}, "preprocessing": extend.script(JS_MEMORY)}

    # --- Added items, all from the walks of the standard version
    listing = {"type": "SNMP_WALK_VALUE", "parameters": [f"{UNIPOE}.12.0", "0"], "error_handler": "DISCARD_VALUE"}
    ports = dependent(PORTS_UP, "Ports with a link", "Number of Ethernet ports whose IF-MIB::ifOperStatus is up, computed from the walk of the interface states.", "network",
                      IF_WALK, extend.script(JS_PORTS_UP))
    config = dependent(CONFIG_SIZE, "Saved configuration size", "Size of the file startup.cfg in the listing of the flash, 0 when the file is not there. "
                       f"Private UNIPOE OID {UNIPOE}.12.0.", "storage", UNIPOE_WALK, [listing, *extend.script(js_file("/^startup\\.cfg$/i"))], units="B")
    image = dependent(IMAGE_SIZE, "Firmware image size", "Size of the largest .img file in the listing of the flash, 0 without any. "
                      f"Private UNIPOE OID {UNIPOE}.12.0.", "storage", UNIPOE_WALK, [listing, *extend.script(js_file("/\\.img$/i"))], units="B")
    x.tpl["items"].sort(key=lambda i: i["key"])

    last1 = "{ITEM.LASTVALUE1}"
    uptime, ping, loss, cpu, cpu_long, memory = r(UPTIME), r(PING), r(LOSS), r(CPU), r(CPU_LONG), r(MEMORY)

    # --- Availability
    n = m("RESTART.COUNT.MAX")
    loop = alert(None, "Device keeps restarting", f" (>={n} times in 24h)",
                 f'count({uptime},24h)>=2 and changecount({uptime},24h,"dec")>={n} and changecount({uptime},6h,"dec")>0', "HIGH",
                 "Each restart cuts everything that is plugged into the switch. Usual causes: failing power adapter or socket, overheating, firmware bug. "
                 "This model gives no temperature: feel the case, and mind that copper 10G modules (10GBASE-T) heat a lot. Plug it into another socket, try another power adapter, "
                 "then update the firmware. Closes after 6 hours without a restart.",
                 f"Uptime: {last1}", recovery=f'count({uptime},6h)>=2 and changecount({uptime},6h,"dec")=0')
    hide(loop, "Device has been restarted")
    silent = alert(None, "No SNMP data although the device answers to ping", " (15m)", f'count({ping},15m,"eq","1")>=10 and count({uptime},15m)=0', "AVERAGE",
                   "The switch is alive but this template is blind: no other alert about it can open. Usual causes: SNMP switched off, or lost after a restart without a saved configuration, "
                   "community or user changed, address of the Zabbix server no longer allowed, management processor that hangs. Check the SNMP settings of the switch.",
                   f"Ping: {last1}")
    hide(silent, "No SNMP data collection")
    unreachable, lossy = standard("Unavailable by ICMP ping"), standard("High ICMP ping loss")
    n = m("CONTACT.LOST.DAY")
    # The ping must be back for 10 minutes: a restart is seen in the ping first, and in the uptime later
    lost = alert(None, "Contact is lost and comes back again and again", f" (>={n} times in 24h)",
                 f'count({ping},10m)>=5 and count({ping},10m,"eq","0")=0 and count({uptime},10m)>0 and changecount({ping},24h,"dec")-changecount({uptime},24h,"dec")>={n}'
                 f' and changecount({ping},6h,"dec")>0', "WARNING",
                 "The switch stops answering for a moment, without restarting, then comes back: each cut alone is short and closes on its own. Look for a bad cable or module between the Zabbix server "
                 "and the switch, for a loop, for two devices with the same address, then at the CPU utilization. Closes after 6 hours without a cut.",
                 f"Ping: {last1}", recovery=f'count({ping},6h)>=2 and changecount({ping},6h,"dec")=0', depends=(loop,))
    n = m("ICMP.LOSS.MINUTES")
    alert(None, "Packets are lost again and again", f" ({n} minutes or more within 1h)", f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")>={n}', "WARNING",
          "The switch answers, but some packets are lost all the time. Look for a bad cable, a dirty fiber, a failing module or a loop on the way to the switch, then at its CPU utilization. "
          "Minutes without any answer are not counted: another alert covers them.", f"Loss: {last1}", scope="performance",
          recovery=f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")<{n}/3', depends=(lossy, unreachable))

    # --- Processor and memory
    top = m("CPU.UTIL.SATURATED")
    busy = alert(None, "CPU is saturated", f" (>={top}% for 30m)", f"count({cpu_long},30m)>=20 and min({cpu_long},30m)>={top}", "AVERAGE",
                 "The management processor has nothing left. It does not forward the traffic, but it handles spanning tree, link aggregation, the web page and SNMP: these can fail, and a loop can follow. "
                 "Look for a broadcast storm or a loop first, then for a tool that reads the switch too often; restart the switch if nothing explains it.",
                 f"CPU: {last1}", scope="performance", recovery=f"count({cpu_long},15m)>0 and max({cpu_long},15m)<{top}")
    hide(busy, "High CPU utilization")
    rise, usual = m("CPU.UTIL.RISE"), f"trendavg({cpu},{WEEK})"
    alert(None, "CPU utilization is far above the last 7 days", f" (>{rise} points above, for 1h)",
          f"trendcount({cpu},{WEEK})>=24 and count({cpu},1h)>=30 and avg({cpu},1h)>{usual}+{rise} and last({cpu})>{usual}+{rise}", "WARNING",
          "Something new keeps the processor busy: a loop, a scan of the network, many broadcasts, or a monitoring tool that was just added. Find what started at that time. "
          "If this is the new normal, the alert closes within some days.", f"CPU: {last1}", scope="performance",
          recovery=f"trendcount({cpu},{WEEK})=0 or count({cpu},1h)>0 and avg({cpu},1h)<{usual}+{rise}/2", depends=(standard("High CPU utilization"), busy))
    top = m("MEMORY.UTIL.EXHAUSTED")
    full = alert(None, "Memory is exhausted", f" (>={top}% for 10m)", f"count({memory},10m)>=5 and min({memory},10m)>={top}", "HIGH",
                 "Almost no memory is left: the switch can hang or restart at any time. Save its configuration, then restart it at a time that suits you, before it does so by itself. "
                 "If the memory fills up again, update the firmware and switch off the functions that you do not use.",
                 f"Used: {last1}", scope="capacity", recovery=f"count({memory},5m)>0 and max({memory},5m)<{top}-2")
    hide(full, "High memory utilization")
    high = standard("High memory utilization")
    rise, usual = m("MEMORY.UTIL.RISE"), f"trendavg({memory},{WEEK})"
    jump = alert(None, "Memory utilization is far above the last 7 days", f" (>{rise} points above, for 1h)",
                 f"trendcount({memory},{WEEK})>=24 and count({memory},1h)>=30 and avg({memory},1h)>{usual}+{rise} and last({memory})>{usual}+{rise}", "WARNING",
                 "The memory of a switch hardly moves. Something new uses it: a function that was just enabled, a new firmware, a flood of addresses, or a leak. Look at what changed at that time. "
                 "If this is the new normal, the alert closes within some days.", f"Used: {last1}", scope="capacity",
                 recovery=f"trendcount({memory},{WEEK})=0 or count({memory},1h)>0 and avg({memory},1h)<{usual}+{rise}/2", depends=(high, full))
    rise, day, before = m("MEMORY.UTIL.GROWTH"), f"trendavg({memory},24h:now/h)", f"trendavg({memory},{MONTH_AGO})"
    known = f"trendcount({memory},24h:now/h)>=12 and trendcount({memory},{MONTH_AGO})>=12"
    alert(None, "Memory utilization grows week after week", f" (>{rise} points in 4 weeks)", f"count({memory},10m)>0 and {known} and {day}>{before}+{rise}", "WARNING",
          "The switch uses more memory than 4 weeks ago, little by little: probably a leak in its firmware. Nothing is urgent yet: plan a restart, or a firmware update, before the memory is full. "
          "If something new explains it, nothing to do: the alert closes after 4 weeks at most.", f"Used: {last1}", scope="capacity",
          recovery=f"trendcount({memory},24h:now/h)=0 or trendcount({memory},{MONTH_AGO})=0 or {day}<{before}+{rise}/2", depends=(high, full, jump))
    alert(None, "CPU, memory and flash are no longer read", " although the device answers SNMP (15m)",
          f"count({cpu},15m)=0 and count({cpu},1d)>0 and count({uptime},15m)>=10", "AVERAGE",
          f"The switch answers a simple SNMP question but not the walk of its private data ({UNIPOE}): no alert about processor, memory or flash can open any more. "
          "Usual causes: new firmware that moved these values, SNMP view that hides them, SNMP timeout too short. Try snmpbulkwalk from the Zabbix server.", f"CPU: {last1}")

    # --- Files of the flash
    alert(None, "Saved configuration has disappeared", " (startup.cfg, for 15m)", f"count({config},15m)>=10 and max({config},15m)=0 and max({config},7d)>0", "AVERAGE",
          "The file startup.cfg was in the flash within the last 7 days and is no longer there: the switch still works, but the next restart or power cut brings back the factory settings. "
          "Save the running configuration now, then check that the file is back. Closes after 7 days, or by hand if you reset the switch on purpose.",
          f"Size: {last1}", scope="notice", recovery=f"count({config},7d)=0 or last({config})>0 or max({config},7d)=0", manual_close=True)
    alert(None, "Firmware image has disappeared", " (no .img file in the flash, for 15m)", f"count({image},15m)>=10 and max({image},15m)=0 and max({image},7d)>0", "AVERAGE",
          "The flash held a firmware image within the last 7 days and has none any more: the switch works until its next restart, and may not start again. Do not restart it. "
          "Upload the firmware again, check that the file is in the flash, then restart when it suits you. Closes after 7 days, or by hand.",
          f"Size: {last1}", scope="notice", recovery=f"count({image},7d)=0 or last({image})>0 or max({image},7d)=0", manual_close=True)
    alert(None, "Saved configuration has changed", "", f"count({config},1h)>=2 and min({config},1h)>0 and max({config},1h)<>min({config},1h)", "INFO",
          "Someone saved another configuration: the size of the file startup.cfg is different. If nobody did it on purpose, compare it with your last backup and change the password of the switch. "
          "If you did it, make a new backup. A change that keeps the same size is not seen. Closes after 1 hour.", f"Size: {last1}", scope="notice", manual_close=True)

    # --- Identity
    texts = [r(f"sks8300.system.{k}") for k in ("name", "location", "contact")]
    new = " or ".join(f"(count({t},#2)=2 and change({t})=1)" for t in texts)
    same = " and ".join(f"(count({t},#2)<2 or change({t})=0)" for t in texts)
    shown = "Name: {ITEM.LASTVALUE1}, location: {ITEM.LASTVALUE2}, contact: {ITEM.LASTVALUE3}"
    reset = alert(None, "Configuration was lost at the restart", " (name, location or contact is different since the restart)", f"({new}) and last({uptime})<2h", "AVERAGE",
                  "The switch started with other settings than before: changes that were never saved, an older configuration file, or a return to the factory settings (the name is then \"Switch\"). "
                  "VLANs, link aggregation, passwords and access rules are probably lost too. Restore your last backup of the configuration, then save it. "
                  "Closes within 12 hours, or by hand if you changed these texts yourself just after a restart.", shown, scope="notice", recovery=same, manual_close=True)
    # Both can open in the same second, before the dependency applies: the uptime separates them too
    alert(None, "Name, location or contact has changed", "", f"({new}) and last({uptime})>=2h", "INFO",
          "Someone changed the settings of the switch, or another switch answers at this address. If nobody did it on purpose, look at the log of the switch and change its password. "
          "Closes within 12 hours.", shown, scope="notice", manual_close=True, depends=(reset,))
    serial = r(f"sks8300.chassis.serial[{IDX}]")
    alert(CHASSIS_RULE, "Chassis {#ENT.NAME}: Device has been replaced", " (new serial number)", f"count({serial},#2)=2 and change({serial})=1 and length(last({serial}))>0", "INFO",
          "Another switch answers at this address. If you replaced it, check that its configuration and firmware were restored, and update your inventory. "
          "If not, two devices have the same address. Closes within 12 hours.", f"Serial number: {last1}", scope="notice", manual_close=True)

    # --- Links
    n = m("IF.LOST.MIN")
    alert(None, "Several ports lost their link at the same time", f" (>={n} ports, and half of the active ones)",
          f"count({ports},2m)>0 and count({ports},10m)>=5 and max({ports},10m)-max({ports},2m)>={n} and 2*max({ports},2m)<=max({ports},10m) and last({uptime})>15m", "AVERAGE",
          "Several links do not fail together. Look for what these devices share: a power cut in one rack or room, a server with several ports that stopped, a shared power strip, a dead group of ports on this switch. "
          "The links that went down are in Latest data, sorted by last change. Closes when the ports are back, or after about 1 hour.", f"Ports with a link: {last1}",
          recovery=f"count({ports},2m)>0 and 2*max({ports},2m)>max({ports},1h)")
    alert(None, "Port states are no longer read", " although the device answers SNMP (15m)",
          f"count({ports},15m)=0 and count({ports},1d)>0 and count({uptime},15m)>=10", "AVERAGE",
          "The switch answers a simple SNMP question but not the walk of its interfaces: no alert about a link can open any more. Usual causes: overloaded processor, SNMP timeout too short, "
          "SNMP view that hides 1.3.6.1.2.1.2 or 1.3.6.1.2.1.31. Try snmpbulkwalk from the Zabbix server.", f"Ports with a link: {last1}")

    status, admin, speed = (r(f"sks8300.if.{k}[{NAME}]") for k in ("status", "admin", "speed"))
    critical, watched = m("IF.CRITICAL", NAME), m("IFCONTROL", NAME)
    down = alert(IF_RULE, port_if + "Important port is down", " (for 2m)",
                 f'{critical}=1 and count({status},3m)>=2 and count({status},3m,"eq","1")=0 and count({admin},3m,"ne","1")=0', "HIGH",
                 "This port is declared as important with {$SKS8300.IF.CRITICAL}, and what is behind it is cut off. Look at the power of the device at the other end, then at the module and the fiber or cable: "
                 "clean the connectors, swap the module, try another port. The switch does not give the optical power of its modules by SNMP. Disabling the port closes the alert.",
                 f"State: {last1}", recovery=f'{critical}<>1 or count({status},7d)=0 or last({status})=1 or count({admin},3m,"ne","1")>0')
    disabled = alert(IF_RULE, port_if + "Important port has been disabled", "", f'{critical}=1 and count({admin},#1,"eq","2")=1', "AVERAGE",
                     "This port is declared as important with {$SKS8300.IF.CRITICAL}, but it is switched off in the configuration. If it was a mistake, enable it again. "
                     "If it is no longer used, remove the macro.", f"Administrative status: {last1}")
    link = standard(port_if + "Link down")
    link["priority"] = "INFO"
    link["description"] += "\nInformation only in this version: a computer that is switched off does it every evening. Declare the ports that must never go down with {$SKS8300.IF.CRITICAL}."
    hide(down, port_if + "Link down")
    hide(disabled, port_if + "Link down")
    # A port without link answers half duplex. When the link comes back, its state is stored just before its duplex: with the last values
    # only, the alert opened and closed within the same second at each return of a link.
    duplex = r(f"sks8300.if.duplex[{NAME}]")
    half = standard(port_if + "In half-duplex mode")
    half["expression"] = (f'count({duplex},5m,"eq","2")>=3 and count({duplex},5m,"ne","2")=0 and count({status},5m,"ne","1")=0')
    n = m("IF.CHANGES.DAY", NAME)
    unstable = alert(IF_RULE, port_if + "Important port is unstable", f" (>={n} link changes in 24h)",
                     f'{critical}=1 and count({status},10m)>=5 and count({status},10m,"ne","1")=0 and count({uptime},10m)>0'
                     f' and changecount({status},24h)-3*changecount({uptime},24h,"dec")>={n} and changecount({status},6h)>0', "AVERAGE",
                     "The link comes back each time, so each cut alone looks harmless. A module or a fiber that is about to fail does this first. Clean the connectors, change the module, then the fiber or cable, "
                     "then try another port. Look also at the log of the device at the other end. A cut that is shorter than one minute is often not seen. Closes after 6 hours without a cut.",
                     f"State: {last1}", recovery=f'{critical}<>1 or count({status},6h)>=2 and changecount({status},6h)=0', depends=(down,))
    n = m("IF.CHANGES.HOUR", NAME)
    alert(IF_RULE, port_if + "Link keeps going down and up", f" (>={n} changes in 1h)",
          f"{watched}=1 and count({status},1h)>=2 and changecount({status},1h)>={n}", "WARNING",
          "Failing or badly seated module, dirty fiber, damaged cable, module that the switch does not accept well, or a device that restarts again and again. Seat the module again, change it, then try another port. "
          "If this port is normally unstable, set {$SKS8300.IFCONTROL} to 0 for it. Closes when the last hour is calmer.",
          f"State: {last1}", recovery=f"{watched}<>1 or count({status},1h)<2 or changecount({status},1h)<{n}/2", depends=(unstable, down))
    compare, floor = f'({critical}=1 or {m("IF.SPEEDCONTROL", NAME)}=1)', f'1000000*{m("IF.SPEED.MIN", NAME)}'
    alert(IF_RULE, port_if + "Link is slower than expected", " (for 15m)",
          f"count({speed},15m)>=10 and min({speed},15m)>0 and (max({speed},15m)<{floor} or {compare} and max({speed},15m)<max({speed},7d))", "WARNING",
          "The link works, but below the speed set with {$SKS8300.IF.SPEED.MIN}, or below its best speed of the last 7 days: for example 1 Gbit/s instead of 10 Gbit/s. "
          "Usual causes: module of the wrong type, speed forced on one side, copper module (10GBASE-T) on a cable that is too long or damaged. Check the module and the speed setting at both ends. "
          "Without {$SKS8300.IF.SPEED.MIN}, the alert closes after 7 days.", f"Speed: {last1}", scope="performance",
          recovery=f"count({speed},7d)=0 or last({speed})>0 and last({speed})>={floor} and ({critical}<>1 and {m('IF.SPEEDCONTROL', NAME)}<>1 or last({speed})>=max({speed},7d))", depends=(down,))
    alert(IF_RULE, port_if + "Port has been disabled", "", f"{critical}<>1 and count({admin},1h)>=2 and last({admin})=2 and min({admin},1h)=1", "INFO",
          "Someone switched this port off in the configuration. Nothing to do if this was wanted. Closes within 1 hour.", f"Administrative status: {last1}", scope="notice",
          manual_close=True)

    x.tpl["macros"] = sorted(x.tpl["macros"] + [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS], key=lambda v: v["macro"])
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n"
        "Link \"RMON by SNMP\" too: traffic, damaged frames and storms are left to it.\n\n"
        "Tell it which ports matter: {$SKS8300.IF.CRITICAL}, set to 1 with the interface name as context.\n"
        "The firmware gives no temperature and no optical power by SNMP: no alert can read them.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
