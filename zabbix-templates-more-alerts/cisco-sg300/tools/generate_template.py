#!/usr/bin/env python3
"""Build the extended alerts version of the Cisco SG300 template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_cisco_sg300_snmp.yaml"]
LABEL = "Cisco SG300: "
IF_RULE, POE_RULE, PSE_RULE, FAN_RULE, PSU_RULE, CHASSIS_RULE = (
    f"sg300.{k}.discovery" for k in ("if", "poe.port", "poe.pse", "fan", "psu", "chassis"))
UPTIME, PING, LOSS, CPU = "sg300.system.uptime", "icmpping", "icmppingloss", "sg300.cpu.util[rlCpuUtilDuringLast5Minutes]"
IF_WALK, IF_CHANGE, POE, POE_PORT, POE_COUNTERS, ENV, ENTITY = (
    "sg300.if.walk", "sg300.if.change.get", "sg300.poe.get", "sg300.poe.port.get", "sg300.poe.counters.get", "sg300.env.get", "sg300.entity.walk")
PORTS_UP, SAVED = "sg300.if.ports.up", "sg300.config.saved[rlRunningCDBequalToStartupCDB]"
O_LASTCHANGE, O_PSE_PORT, O_SAVED = "1.3.6.1.2.1.2.2.1.9", "1.3.6.1.2.1.105.1.1.1", "1.3.6.1.4.1.9.6.1.101.1.13"
COUNTERS = {  # RFC 3621, columns of pethPsePortTable
    "lost": (8, "PoE power losses", "pethPsePortMPSAbsentCounter", "Times the port cut the power because the device no longer drew any: unplugged, dead or restarted."),
    "denied": (12, "PoE power refusals", "pethPsePortPowerDeniedCounter", "Times the port refused the power to a device."),
    "overload": (13, "PoE overloads", "pethPsePortOverLoadCounter", "Times the port was cut because the device drew too much."),
    "short": (14, "PoE short circuits", "pethPsePortShortCounter", "Times the port was cut because of a short circuit."),
}
WEEK = "168h:now/h-24h"  # hourly trends of 7 days; the last 24 hours are left out, or a change would become its own reference
IDX, NAME = "{#SNMPINDEX}", "{#IFNAME}"

MACROS = [
    ("IF.CRITICAL", "0", "Set to 1, with the interface name as context, for each port that must never go down (uplink, server, access point)."),
    ("IF.SPEEDCONTROL", "0", "Set to 1, with the interface name as context, to be told when this port is slower than before. Always on for the ports of {$SG300.IF.CRITICAL}. "
     "Off by default: a computer that is switched off often keeps a slow link."),
    ("IF.CHANGES.HOUR", "10", "Warning threshold for the link changes of a port within 1 hour. A cut counts for one or two changes."),
    ("IF.CHANGES.DAY", "6", "Average threshold for the link changes of an important port within 24 hours, without those of a restart of the switch."),
    ("IF.LOST.MIN", "4", "Average threshold for the number of ports that lose their link within a few minutes. At least half of the active ports must also be lost."),
    ("POE.CRITICAL", "0", "Set to 1, with the interface name as context, for each port that powers a device that must never stop (access point, camera, phone of the reception)."),
    ("POE.UTIL.CRIT", "97", "Average threshold for the PoE budget usage, in %. It must stay at least 5 above the usual level, or the alert does not close."),
    ("POE.LOSSES.HOUR", "3", "Warning threshold for the number of times a powered device lost its power within 1 hour."),
    ("POE.USUAL.PCT", "20", "Warning threshold for the power of a device, in % of its average of the last 7 days."),
    ("POE.WATTS.MIN", "2", "Below this average power, in W, a drop is ignored."),
    ("POE.VOLT.MIN", "44", "Lowest voltage of a powered port, in V (IEEE 802.3af)."),
    ("POE.VOLT.MAX", "57", "Highest voltage of a powered port, in V (IEEE 802.3af and 802.3at)."),
    ("CPU.UTIL.SATURATED", "99", "Average threshold for the 5-minute CPU average, in %, when it is reached all the time for 30 minutes."),
    ("CPU.UTIL.RISE", "25", "Warning threshold for the CPU utilization of the last hour, in points above the average of the last 7 days."),
    ("ICMP.LOSS.MINUTES", "15", "Warning threshold for the number of minutes with some lost packets within 1 hour. Minutes without any answer are not counted."),
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24 hours."),
    ("CONFIG.UNSAVED", "2", "Value of rlRunningCDBequalToStartupCDB when the running configuration is not saved: 2 = false. Set it to 1 if your firmware answers the opposite, or to 0 to switch the alert off."),
    ("INTERVAL.CONFIG", "10m", "Polling interval of the state of the configuration (one value). At most 30m."),
    ("INTERVAL.POE.COUNTERS", "5m", "Polling interval of the PoE event counters (four values per port). At most 15m."),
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


def m(name: str, context: str = "") -> str:
    return "{$SG300." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("cisco-sg300", filename)
    rules = {r["key"]: r for r in x.tpl["discovery_rules"]}
    r = x.ref
    port_if, port_poe = f"Interface {NAME}({{#IFALIAS}}): ", f"Interface {NAME}: "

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

    def add_item(rule: str | None, key: str, name: str, text: str, component: str, **extra) -> str:
        home = rules[rule]["item_prototypes"] if rule else x.tpl["items"]
        home.append({"uuid": x.uid(f"item/{key}"), "name": name, "key": key, "history": m("HISTORY"), "description": text}
                    | extra | {"tags": [{"tag": "component", "value": component}]})
        return r(key)

    def dependent(master: str) -> dict:
        return {"type": "DEPENDENT", "delay": "0", "trends": "0", "master_item": {"key": master}}

    def walk(oids: str, delay: str) -> dict:
        return {"type": "SNMP_AGENT", "snmp_oid": f"walk[{oids}]", "delay": delay, "history": "0", "trends": "0", "value_type": "TEXT"}

    heartbeat = "DISCARD_UNCHANGED_HEARTBEAT"

    # --- A value that is missing from an answer is left out. In the standard version it makes the item unsupported, and Zabbix then
    #     evaluates none of the alerts that read it. A fan or power supply that leaves the table counts as notPresent(5).
    for node in x.tpl["items"] + [i for rule in rules.values() for i in rule["item_prototypes"]]:
        step = (node.get("preprocessing") or [{}])[0]
        if step.get("type") == "SNMP_WALK_VALUE" and "error_handler" not in step:
            gone = node["key"].startswith(("sg300.fan.status", "sg300.psu.status"))
            step |= {"error_handler": "CUSTOM_VALUE", "error_handler_params": "5"} if gone else {"error_handler": "DISCARD_VALUE"}
        elif node["key"].startswith("sg300.poe.pse.util"):
            node["preprocessing"][:1] = extend.script(step["parameters"][0])
    for key in (POE_RULE, PSE_RULE, CHASSIS_RULE):  # models without PoE
        rules[key]["preprocessing"][0] |= {"error_handler": "CUSTOM_VALUE", "error_handler_params": "[]"}
    for key in (FAN_RULE, PSU_RULE, PSE_RULE):
        rules[key].pop("enabled_lifetime", None)
        rules[key]["enabled_lifetime_type"] = "DISABLE_NEVER"
    # --- One value can close two alerts, one of which waits for the other. Zabbix then forgets the end of the one that waits, and closes it at
    #     the next stored value: with a value stored when it changes, up to 6 hours later. These states are stored at each reading.
    for node in (i for rule in rules.values() for i in rule["item_prototypes"]):
        if node["key"].startswith(("sg300.if.status[", "sg300.poe.port.status[", "sg300.poe.pse.status[")):
            node["preprocessing"] = [s for s in node["preprocessing"] if s["type"] != heartbeat]
    states = next(v for v in x.tpl["valuemaps"] if v["name"].endswith("RlEnvMonState"))
    states["mappings"] += [{"value": v, "newvalue": n} for v, n in (("7", "notAvailable"), ("8", "backingUp"), ("9", "readingFailed"))]

    # --- Added items
    add_item(None, IF_CHANGE, "Get time of the last link changes", "Walk of IF-MIB::ifLastChange, one value per interface.", "raw", **walk(O_LASTCHANGE, m("INTERVAL.SLOW")))
    add_item(None, POE_COUNTERS, "Get PoE event counters", "Walk of four counters of POWER-ETHERNET-MIB::pethPsePortTable.", "raw",
             **walk(",".join(f"{O_PSE_PORT}.{c[0]}" for c in COUNTERS.values()), m("INTERVAL.POE.COUNTERS")))
    ports = add_item(None, PORTS_UP, "Ports with a link", "Number of Ethernet ports whose IF-MIB::ifOperStatus is up, computed from the walk of the interface states.", "network",
                     **dependent(IF_WALK), preprocessing=extend.script(JS_PORTS_UP))
    saved = add_item(None, SAVED, "Running configuration is saved",
                     "MIB: CISCOSB-rndMng\nrlRunningCDBequalToStartupCDB: false when the running configuration has changes that a restart would lose.", "system",
                     type="SNMP_AGENT", snmp_oid=f"walk[{O_SAVED}]", delay=m("INTERVAL.CONFIG"), trends="0", valuemap={"name": "SNMPv2-TC::TruthValue"},
                     preprocessing=[{"type": "SNMP_WALK_VALUE", "parameters": [f"{O_SAVED}.0", "0"], "error_handler": "DISCARD_VALUE"}])
    # The regular expression accepts both ways of writing a TimeTicks value: 1234 and Timeticks: (1234) 0:00:12.34
    changed = add_item(IF_RULE, f"sg300.if.lastchange[{NAME}]", port_if + "Uptime of the switch at the last link change",
                       "MIB: IF-MIB\nifLastChange. It also moves for a cut that is shorter than the polling interval.", "network", **dependent(IF_CHANGE), units="uptime",
                       preprocessing=[{"type": "REGEX", "parameters": [r"1\.3\.6\.1\.2\.1\.2\.2\.1\.9\.{#SNMPINDEX} = (?:Timeticks: )?\(?(\d+)", "\\1"], "error_handler": "DISCARD_VALUE"},
                                      {"type": "MULTIPLIER", "parameters": ["0.01"]}, {"type": heartbeat, "parameters": ["6h"]}])
    count = {}
    for key, (column, title, oid, text) in COUNTERS.items():
        count[key] = add_item(POE_RULE, f"sg300.poe.port.{key}[{NAME}]", port_poe + title, f"MIB: POWER-ETHERNET-MIB\n{oid}. {text}", "power", **dependent(POE_COUNTERS),
                              preprocessing=[{"type": "SNMP_WALK_VALUE", "parameters": [f"{O_PSE_PORT}.{column}.{IDX}", "0"], "error_handler": "DISCARD_VALUE"},
                                             {"type": heartbeat, "parameters": ["30m"]}])
    x.tpl["items"].sort(key=lambda i: i["key"])

    last1 = "{ITEM.LASTVALUE1}"
    uptime, ping, loss, cpu = r(UPTIME), r(PING), r(LOSS), r(CPU)
    # Some states are stored when they change and every 6 hours. The uptime comes every minute: with it in the expression, Zabbix evaluates the alert every minute.
    # Always true: with ">0", an open alert closed and opened again when the switch came back after a silence.
    clock = f"count({uptime},5m)>=0"

    def since(item: str, bad: str, good: str, time: str) -> str:
        """The state matches ``bad`` now, matched it ``time`` ago, and no reading in between was ``good``."""
        return f'last({item}){bad} and count({item},7h:now-{time})>0 and last({item},#1:now-{time}){bad} and count({item},{time},{good})=0 and {clock}'

    # --- The switch
    n = m("RESTART.COUNT.MAX")
    loop = alert(None, "Device keeps restarting", f" (>={n} times in 24h)", f'count({uptime},24h)>=2 and changecount({uptime},24h,"dec")>={n} and changecount({uptime},6h,"dec")>0', "HIGH",
                 "Each restart cuts the network and every device powered by PoE. Usual causes: failing power adapter or socket, overheating, firmware bug, overload on a PoE port. "
                 "Read the log (Status and Statistics > View Log > Flash Memory), feel the case, plug it into another socket, then update the firmware. Closes after 6 hours without a restart.",
                 f"Uptime: {last1}", recovery=f'count({uptime},6h)>=2 and changecount({uptime},6h,"dec")=0')
    hide(loop, "Device has been restarted")
    silent = alert(None, "No SNMP data although the device answers to ping", " (15m)", f'count({ping},15m,"eq","1")>=10 and count({uptime},15m)=0', "AVERAGE",
                   "The switch is alive but this template is blind: no other alert about it can open. Usual causes: SNMP service switched off, or lost after a restart without a saved configuration, "
                   "community or user changed, address of the Zabbix server no longer allowed. Check Security > TCP/UDP Services and the SNMP pages of the switch.",
                   f"Ping: {last1}")
    hide(silent, "No SNMP data collection")
    n = m("ICMP.LOSS.MINUTES")
    alert(None, "Packets are lost again and again", f" ({n} minutes or more within 1h)", f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")>={n}', "WARNING",
          "The switch answers, but some packets are lost all the time. Look for a bad cable or a loop on the way to the switch, then at its CPU utilization. "
          "Minutes without any answer are not counted: another alert covers them.", f"Loss: {last1}", scope="performance",
          recovery=f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")<{n}/3', depends=(standard("High ICMP ping loss"), standard("Unavailable by ICMP ping")))
    top = m("CPU.UTIL.SATURATED")
    busy = alert(None, "CPU is saturated", f" (>={top}% for 30m)", f"count({cpu},30m)>=20 and min({cpu},30m)>={top}", "AVERAGE",
                 "The processor has nothing left. It does not forward the traffic, but it handles spanning tree, link aggregation, the web page and SNMP: these can fail, and a loop can follow. "
                 "Look for a broadcast storm or a loop first, then for a tool that reads the switch too often; restart the switch if nothing explains it.",
                 f"CPU: {last1}", scope="performance", recovery=f"max({cpu},15m)<{top}")
    hide(busy, "High CPU utilization")
    rise, usual = m("CPU.UTIL.RISE"), f"trendavg({cpu},{WEEK})"
    alert(None, "CPU utilization is far above the last 7 days", f" (>{rise} points above, for 1h)",
          f"trendcount({cpu},{WEEK})>=24 and count({cpu},1h)>=30 and avg({cpu},1h)>{usual}+{rise}", "WARNING",
          "Something new keeps the processor busy: a loop, a scan of the network, many broadcasts, or a monitoring tool that was just added. Find what started at that time. "
          "If this is the new normal, the alert closes within some days.", f"CPU: {last1}", scope="performance",
          recovery=f"trendcount({cpu},{WEEK})=0 or avg({cpu},1h)<{usual}+{rise}/2", depends=(standard("High CPU utilization"), busy))
    value = m("CONFIG.UNSAVED")
    alert(None, "Running configuration is not saved", " (for 24h)", f'count({saved},6h:now-24h)>0 and count({saved},24h)>=12 and count({saved},24h,"ne","{value}")=0', "INFO",
          "Someone changed the switch and did not save: at the next restart or power cut, the changes are lost, and with them perhaps VLANs or the access to the switch. "
          "Save it: Administration > File Management > Copy/Save Configuration, or \"write memory\" on the command line. "
          "Information only: this value was not checked on a real switch yet, and its MIB file contradicts itself. If the switch says that everything is saved, your firmware answers the opposite: "
          "set {$SG300.CONFIG.UNSAVED} to 1. Once you have checked it on your switch, you can raise the severity.",
          f"Saved: {last1}", scope="notice", recovery=f"last({saved})<>{value}", manual_close=True)
    texts = [r(f"sg300.system.{k}") for k in ("name", "location", "contact")]
    new = " or ".join(f"(count({t},#2)=2 and change({t})=1)" for t in texts)
    same = " and ".join(f"(count({t},#2)<2 or change({t})=0)" for t in texts)
    shown = "Name: {ITEM.LASTVALUE1}, location: {ITEM.LASTVALUE2}, contact: {ITEM.LASTVALUE3}"
    reset = alert(None, "Configuration was lost at the restart", " (name, location or contact is different since the restart)", f"({new}) and last({uptime})<2h", "AVERAGE",
                  "The switch started with other settings than before: changes that were never saved, an older configuration file, or a return to the factory settings. "
                  "VLANs, PoE limits, passwords and access rules are probably lost too. Compare with your last backup of the configuration and restore it, then save. "
                  "Closes within 12 hours, or by hand if you changed these texts yourself just after a restart.", shown, scope="notice", recovery=same, manual_close=True)
    # Both can open in the same second, before the dependency applies: the uptime separates them too
    alert(None, "Name, location or contact has changed", "", f"({new}) and last({uptime})>=2h", "INFO",
          "Someone changed the settings of the switch, or another switch answers at this address. If nobody did it on purpose, look at the log of the switch and change its password. "
          "Closes within 12 hours.", shown, scope="notice", manual_close=True, depends=(reset,))
    n = m("IF.LOST.MIN")
    alert(None, "Several ports lost their link at the same time", f" (>={n} ports, and half of the active ones)",
          f"count({ports},2m)>0 and count({ports},10m)>=5 and max({ports},10m)-max({ports},2m)>={n} and 2*max({ports},2m)<=max({ports},10m) and last({uptime})>15m", "AVERAGE",
          "Several cables do not fail together. Look for what these devices share: a power cut in one room, a failing switch or patch panel, a shared power strip, a dead group of ports on this switch. "
          "The links that went down are in Latest data, sorted by last change. An office where everybody leaves at the same minute does it too: then raise {$SG300.IF.LOST.MIN}. "
          "Closes when the ports are back, or after about 1 hour.", f"Ports with a link: {last1}",
          recovery=f"count({ports},2m)>0 and 2*max({ports},2m)>max({ports},1h)")
    alert(None, "Port states are no longer read", " although the device answers SNMP (15m)",
          f"count({ports},15m)=0 and count({ports},1d)>0 and count({uptime},15m)>=10", "AVERAGE",
          "The switch answers a simple SNMP question but not the walk of its interfaces: no alert about a link can open any more. Usual causes: overloaded processor, SNMP timeout too short, "
          "SNMP view that hides 1.3.6.1.2.1.2 or 1.3.6.1.2.1.31. Try snmpbulkwalk from the Zabbix server.", f"Ports with a link: {last1}")
    serial = r(f"sg300.chassis.serial[{IDX}]")
    alert(CHASSIS_RULE, "Chassis {#ENT.NAME}: Device has been replaced", " (new serial number)", f"count({serial},#2)=2 and change({serial})=1 and length(last({serial}))>0", "INFO",
          "Another switch answers at this address. If you replaced it, check that its configuration, firmware and PoE settings were restored, and update your inventory. "
          "If not, two devices have the same address. Closes within 12 hours.", f"Serial number: {last1}", scope="notice", manual_close=True)

    # --- Fans and power supplies
    for rule, what, key, sev_unstable, lost_text, unstable_text in (
            (FAN_RULE, "Fan {#FAN.DESCR}: ", "fan", "WARNING",
             "The switch no longer sees this fan: removed, unplugged or dead. The others may not be enough. Check that air comes out of the switch, and replace the fan or the switch.",
             "A fan that stops and starts again is about to fail. Clean the air inlets, then plan its replacement."),
            (PSU_RULE, "Power supply {#PSU.DESCR}: ", "psu", "AVERAGE",
             "The switch no longer sees this power supply: removed, unplugged or dead. It now depends on the other one alone. Check the cable, the socket and the lights of the power supply.",
             "The power comes and goes: loose cable, failing power supply, unstable mains or UPS. The next cut may be the last one. Swap the cables, then the power supply.")):
        state = r(f"sg300.{key}.status[{IDX}]")
        alert(rule, what + "Has disappeared", "", f'{since(state, "=5", f"{chr(34)}ne{chr(34)},{chr(34)}5{chr(34)}", "5m")} and count({state},7d,"ne","5")>0', "AVERAGE",
              lost_text + " Closes after 7 days if it was removed on purpose, or by hand.", f"State: {last1}", manual_close=True)
        alert(rule, what + "State changes again and again", " (>=4 times in 24h)", f"count({state},1d)>=2 and changecount({state},1d)>=4 and {clock}", sev_unstable,
              unstable_text + " Each change closes on its own, so it is easy to miss.", f"State: {last1}")
        alert(rule, what + "State cannot be read", "", f"last({state})=7 or last({state})=9", "WARNING",
              "The switch cannot read the state of this part any more, so a failure would not be seen. Look at the lights of the switch. If the part works, a restart of the switch usually brings the reading back.",
              f"State: {last1}", scope="notice")
    state = r(f"sg300.psu.status[{IDX}]")
    alert(PSU_RULE, "Power supply {#PSU.DESCR}: Backup supply is in use", "", f"last({state})=8", "WARNING",
          "This supply is replacing the main one. The switch works, but the next power failure stops it. Repair the main power supply or its socket.", f"State: {last1}")

    # --- PoE of the whole switch
    pse = f"PoE PSE {IDX}: "
    status, power, used, util = (r(f"sg300.poe.pse.{k}[{IDX}]") for k in ("status", "power", "consumption", "util"))
    cut = alert(PSE_RULE, pse + "Power is cut on all the ports", "",
                f"last({status})<>1 and count({used},3m)>=2 and max({used},3m)=0 and max({used},1d)>0", "HIGH",
                "The PoE controller is off or faulty, and devices were powered within the last 24 hours: access points, cameras and phones are now dead. "
                "Check the power supply of the switch and the PoE page, then restart the switch. If the fault comes back, the PoE part is dead: use injectors while you replace the switch.",
                f"Status: {last1}", recovery=f"last({status})=1", manual_close=True)
    hide(cut, pse + "PSE is faulty", pse + "PSE is off")
    full = m("POE.UTIL.CRIT")
    budget = alert(PSE_RULE, pse + "Power budget is exhausted", f" (over {full}% for 5m)", f"count({util},5m)>=3 and min({util},5m)>{full}", "AVERAGE",
                   "Nothing is left for one more device, and when a device draws more, the switch cuts the ports of lowest priority. "
                   "Move a device to an injector or to another switch, limit the power of some ports, and give the highest priority to the ports that matter.",
                   f"Usage: {last1}", scope="capacity", recovery=f"count({util},5m)>=3 and max({util},5m)<{full}-5")
    hide(budget, pse + "High power budget usage")
    alert(PSE_RULE, pse + "Power budget is smaller than before", "", f"last({power})<max({power},7d) and last({status})=1", "AVERAGE",
          "The switch can give less PoE power than during the last 7 days: a power supply or a member of the stack is lost, or a limit was set. "
          "Devices will be cut when they need more. Check the power supplies and the PoE page. Closes after 7 days if this was wanted, or by hand.",
          f"Budget: {last1}", scope="capacity", manual_close=True)
    alert(PSE_RULE, pse + "PoE data is no longer read", " although the device answers SNMP (15m)",
          f"count({used},15m)=0 and count({used},1d)>0 and count({uptime},15m)>=10", "AVERAGE",
          "The switch answers a simple SNMP question but not the walk of its PoE table: no alert about PoE can open any more. Usual causes: overloaded processor, SNMP timeout too short, "
          "SNMP view that hides 1.3.6.1.2.1.105.", f"Consumption: {last1}")

    # --- PoE of one port
    detect, watts, volts = (r(f"sg300.poe.port.{k}[{NAME}]") for k in ("status", "power", "voltage"))
    control = m("POE.CONTROL", NAME)
    # An important device: disabling PoE on the port closes the alert
    dead = alert(POE_RULE, port_poe + "Important powered device has no power", " (for 3m)",
                 f'{m("POE.CRITICAL", NAME)}=1 and {since(detect, "<>3", f"{chr(34)}eq{chr(34)},{chr(34)}3{chr(34)}", "3m")} and last({detect})<>1', "HIGH",
                 "This port is declared as important with {$SG300.POE.CRITICAL}, and it gives no power: the device is unplugged, dead, or refused by the switch. "
                 "Try another cable, then another port, then the device on an injector. Disabling PoE on the port closes the alert.",
                 f"Detection status: {last1}", recovery=f'last({detect})=3 or last({detect})=1 or {m("POE.CRITICAL", NAME)}<>1')

    def rose(key: str, by: str = ">0") -> str:
        """Rise within one hour. min() and not the first value: a restart of the switch sets the counters to zero."""
        return f"(count({count[key]},1h)>0 and last({count[key]})-min({count[key]},1h){by})"

    hot = alert(POE_RULE, port_poe + "Power was cut by an overload or a short circuit", " (within the last hour)", f'{rose("overload")} or {rose("short")}', "AVERAGE",
                "The switch cut this port to protect itself. Damaged or wet cable, bad connector, failing device, or a device that needs more than the port can give. "
                "Change the cable first, then try the device on an injector.", "Overloads: {ITEM.LASTVALUE1}, short circuits: {ITEM.LASTVALUE3}")
    denied = alert(POE_RULE, port_poe + "Power was refused to a device", " (within the last hour)", rose("denied"), "AVERAGE",
                   "A device asked for power and the switch said no: the PoE budget is used up, or the limit of this port is too low for the device. "
                   "Look at the usage of the budget and at the power limit and priority of the port.", f"Refusals: {last1}", scope="capacity")
    hide(dead, port_poe + "PoE stopped delivering power", port_poe + "PoE fault")
    hide(hot, port_poe + "PoE stopped delivering power", port_poe + "PoE fault")
    n = m("POE.LOSSES.HOUR", NAME)
    alert(POE_RULE, port_poe + "Powered device keeps losing its power", f" (>={n} times in 1h)", f'{rose("lost", f">={n}")} and {control}=1', "WARNING",
          "Loose cable, or a device that restarts in a loop. The switch sees each cut, even those of a few seconds. Change the cable, then look at the log of the device.",
          f"Losses: {last1}", depends=(dead, hot, denied))
    pct, floor, usual = m("POE.USUAL.PCT", NAME), m("POE.WATTS.MIN", NAME), f"trendavg({watts},{WEEK})"
    alert(POE_RULE, port_poe + "Powered device draws almost nothing", f" (<{pct}% of its average of the last 7 days, for 30m)",
          f'trendcount({watts},{WEEK})>=24 and count({watts},30m)>=10 and {usual}>={floor} and 100*max({watts},30m)<{pct}*{usual} and last({detect})=3 and count({detect},30m,"ne","3")=0', "WARNING",
          "The port still gives power, but the device behind it no longer works as usual: it probably hangs, or one of its radios or lamps is off. "
          "Check that it does its job, then switch PoE off and on for this port to restart it. If this is normal for this device, lower {$SG300.POE.USUAL.PCT} for the port.",
          f"Power: {last1}", scope="performance",
          recovery=f"trendcount({watts},{WEEK})=0 or count({watts},15m)=0 or last({detect})<>3 or {usual}<0.5*{floor} or 50*avg({watts},15m)>{pct}*{usual}")
    low, high = m("POE.VOLT.MIN"), m("POE.VOLT.MAX")
    alert(POE_RULE, port_poe + "PoE voltage is out of range", f" ({low} to {high} V, for 10m)",
          f"count({volts},10m)>=5 and min({volts},10m)>0 and (max({volts},10m)<{low} or min({volts},10m)>{high})", "WARNING",
          "Powered devices restart or do not start at all with such a voltage. If several ports have the same alert, the power supply of the switch is failing or overloaded; if only one has it, the port is damaged.",
          f"Voltage: {last1}", recovery=f"count({volts},5m)=0 or last({volts})=0 or (min({volts},5m)>={low}+0.5 and max({volts},5m)<={high}-0.5)")

    # --- Links
    status, admin, speed = (r(f"sg300.if.{k}[{NAME}]") for k in ("status", "admin", "speed"))
    critical, watched = m("IF.CRITICAL", NAME), m("IFCONTROL", NAME)
    down = alert(IF_RULE, port_if + "Important port is down", " (for 2m)",
                 f'{critical}=1 and {since(status, "<>1", f"{chr(34)}eq{chr(34)},{chr(34)}1{chr(34)}", "2m")} and last({admin})=1', "HIGH",
                 "This port is declared as important with {$SG300.IF.CRITICAL}, and what is behind it is cut off. Look at the power of the device at the other end, then at the cable and the module. "
                 "If the light of the port is off with a good cable, look at the log: the switch may have suspended the port (loop, security). Disabling the port closes the alert.",
                 f"State: {last1}", recovery=f"last({status})=1 or last({admin})<>1 or {critical}<>1")
    disabled = alert(IF_RULE, port_if + "Important port has been disabled", "", f"{critical}=1 and last({admin})=2", "AVERAGE",
                     "This port is declared as important with {$SG300.IF.CRITICAL}, but it is switched off in the configuration. If it was a mistake, enable it again. "
                     "If it is no longer used, remove the macro.", f"Administrative status: {last1}")
    # A port without link answers half duplex. When the link comes back, its state is stored just before its duplex: with the last values
    # only, the alert opened and closed within the same second at each return of a link. The duplex is stored at each reading to be counted.
    duplex, half = r(f"sg300.if.duplex[{NAME}]"), standard(port_if + "In half-duplex mode")
    for i in rules[IF_RULE]["item_prototypes"]:
        if i["key"].startswith("sg300.if.duplex["):
            i["preprocessing"] = [s for s in i["preprocessing"] if s["type"] != "DISCARD_UNCHANGED_HEARTBEAT"]
    half["expression"] = (f'count({duplex},5m,"eq","2")>=3 and count({duplex},5m,"ne","2")=0 and last({status})=1 and count({status},13h:now-5m)>0'
                          f' and last({status},#1:now-5m)=1 and count({status},5m,"ne","1")=0')
    link = standard(port_if + "Link down")
    link["priority"] = "INFO"
    link["description"] += ("\nInformation only in this version: a computer that is switched off does it every evening. Declare the ports that must never go down with {$SG300.IF.CRITICAL}.")
    hide(down, port_if + "Link down")
    hide(disabled, port_if + "Link down")
    n = m("IF.CHANGES.DAY", NAME)
    unstable = alert(IF_RULE, port_if + "Important port is unstable", f" (>={n} link changes in 24h)",
                     f'{critical}=1 and count({changed},1d)>=2 and count({uptime},1d)>=2 and changecount({changed},1d)-3*changecount({uptime},1d,"dec")>={n}', "AVERAGE",
                     "The link comes back each time, so each cut alone looks harmless, and most of them are too short to be seen in the state of the port. "
                     "Change the cable or the module, then try another port. Look also at the log of the device at the other end.", f"Last change: {last1}")
    n = m("IF.CHANGES.HOUR", NAME)
    alert(IF_RULE, port_if + "Link keeps going down and up", f" (>={n} changes in 1h)",
          f"{watched}=1 and count({changed},1h)>=2 and changecount({changed},1h)>={n} and {clock}", "WARNING",
          "Loose or damaged cable, failing module, energy saving that does not work with this device, or a device that restarts again and again. Change the cable, then try another port. "
          "If this port is normally unstable, set {$SG300.IFCONTROL} to 0 for it.", f"Last change: {last1}", depends=(unstable,))
    alert(IF_RULE, port_if + "Link is slower than before", " (for 15m)",
          f'({critical}=1 or {m("IF.SPEEDCONTROL", NAME)}=1) and last({speed})>0 and last({speed})<max({speed},7d) and count({speed},7h:now-15m)>0 and last({speed},#1:now-15m)=last({speed})'
          f' and last({status})=1 and count({status},15m,"ne","1")=0 and {clock}', "WARNING",
          "The port negotiated less than its best speed of the last 7 days, for example 100 Mbit/s instead of 1 Gbit/s: most often one damaged pair in the cable. "
          "Change the cable, then check the speed setting of both sides. Closes after 7 days.", f"Speed: {last1}", scope="performance")
    # The same value opens and closes this alert and the one of an important port. With a dependency, the end of this one may be lost
    alert(IF_RULE, port_if + "Port has been disabled", "", f"{critical}<>1 and count({admin},#2)=2 and last({admin},#1)=2 and last({admin},#2)=1", "INFO",
          "Someone switched this port off in the configuration. Nothing to do if this was wanted. Closes within 6 hours.", f"Administrative status: {last1}", scope="notice",
          manual_close=True)

    x.tpl["macros"] += [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n"
        "Link \"RMON by SNMP\" too: traffic, errors and storms are left to it.\n\n"
        "Tell it which ports matter: {$SG300.IF.CRITICAL} and {$SG300.POE.CRITICAL}, set to 1 with the interface name as context.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
