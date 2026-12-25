#!/usr/bin/env python3
"""Build the extended alerts version of the TP-Link EAP225-Outdoor template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_tplink_eap225_outdoor_snmp.yaml"]
LABEL = "TP-Link EAP225: "
IF_RULE = "eap.net.if.discovery"
UPTIME, PING, LOSS, CLIENTS = "eap.system.uptime", "icmpping", "icmppingloss", "eap.wifi.clients.count"
CONFIG, STATS, PROTO = "eap.net.if.config.walk", "eap.net.if.stats.walk", "eap.net.proto.walk"
CHANGE_GET, CHANGED, RADIOS = "eap.net.if.change.get", "eap.net.wired.lastchange", "eap.wifi.if.up"
O_NAME, O_STATE, O_CHANGE = "1.3.6.1.2.1.2.2.1.2", "1.3.6.1.2.1.2.2.1.8", "1.3.6.1.2.1.2.2.1.9"
NAME = "{#IFNAME}"

MACROS = [
    ("WIFI.CONTROL", "1", "Set to 0 if the Wi-Fi is switched off on a schedule: the three alerts about stopped Wi-Fi interfaces are then off."),
    ("CLIENTS.LOST.MIN", "5", "Warning threshold for the number of clients that all leave within about 10 minutes."),
    ("CLIENTS.USUAL.MIN", "1", "Number of clients that were always connected at the same hour of the last 3 weeks, from which their absence is told."),
    ("CLIENTS.MAX", "50", "Warning threshold for the number of clients during 15 minutes."),
    ("WIFI.CHANGES.HOUR", "6", "Warning threshold for the changes of the number of Wi-Fi interfaces in service within 1 hour. A stop and its return count for two."),
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24 hours."),
    ("CUTS.DAY", "4", "Average threshold for the number of times the access point stops answering to ping within 24 hours, without its restarts."),
    ("ICMP.LOSS.READINGS", "20", "Warning threshold for the number of readings with some lost packets within 1 hour. Readings without any answer are not counted."),
    ("IF.WIRED.MATCHES", "^eth[0-9]+$", "Regex of the names of the wired interfaces."),
    ("IF.SPEED.MIN", "1000", "Lowest normal speed of the Ethernet link, in Mbit/s. Set it to 100 if the PoE injector or the switch cannot do more."),
    ("IF.WIRED.CHANGES.DAY", "6", "Information threshold for the changes of the Ethernet link within 24 hours, without those of a restart."),
    ("IF.ERRORS.HOUR", "100", "Warning threshold for the damaged frames received on the Ethernet link within 1 hour, when they are spread over the hour."),
    ("IF.BROADCAST.MAX", "1000", "Warning threshold for the broadcast and multicast frames received on the Ethernet link, per second, for 5 minutes."),
    ("IF.UTIL.MAX", "90", "Warning threshold for the usage of the Ethernet link, in % of its speed, on average for 15 minutes."),
    ("INTERVAL.CHANGE", "1m", "Polling interval of the time of the last link changes (two values per interface). At most 30m."),
]

JS_RADIOS = r"""
// Number of Wi-Fi interfaces (radios wifiN, networks athN) whose ifOperStatus is up, from the walk of the interface states.
var name = {}, state = {}, m, re = /^\.?1\.3\.6\.1\.2\.1\.2\.2\.1\.([28])\.(\d+) = (?:[A-Za-z0-9-]+: )?"?([^"\r]*)/;
value.split('\n').forEach(function (line) {
    if ((m = re.exec(line))) {
        (m[1] === '2' ? name : state)[m[2]] = m[3];
    }
});
if (!Object.keys(name).length || !Object.keys(state).length) {
    throw 'no interface states in the walk';
}
return Object.keys(name).filter(function (i) {
    return /^(wifi|ath)\d+$/.test(name[i]) && state[i] === '1';
}).length;
"""
# Both ways of writing a TimeTicks value: 1234 and Timeticks: (1234) 0:00:12.34
JS_CHANGED = r"""
// ifLastChange of the first wired interface (ethN), in seconds.
var wired, m = /\.2\.2\.1\.2\.(\d+) = (?:[A-Za-z0-9-]+: )?"?eth\d+"?\s*$/m.exec(value);
if (!m) {
    throw 'no wired interface in the walk';
}
wired = new RegExp('\\.2\\.2\\.1\\.9\\.' + m[1] + ' = (?:Timeticks: )?\\(?(\\d+)').exec(value);
if (!wired) {
    throw 'no ifLastChange for the wired interface';
}
return wired[1] / 100;
"""


def m(name: str, context: str = "") -> str:
    return "{$EAP225." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("tplink-eap225-outdoor", filename)
    rule = next(r for r in x.tpl["discovery_rules"] if r["key"] == IF_RULE)
    protos, r = rule["item_prototypes"], x.ref
    port = f"Interface {NAME}: "

    def standard(name: str) -> dict:
        pool = list(x.triggers()) + [t for i in protos for t in i.get("trigger_prototypes", [])] + rule.get("trigger_prototypes", [])
        return next(t for t in pool if t["name"] == LABEL + name)

    def hide(by: dict, *names: str) -> None:
        """A standard alert that says less than a new one waits for it."""
        for name in names:
            t = standard(name)
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    def alert(name: str, detail: str, expression: str, priority: str, text: str, last: str, *, discovered: bool = False, **kw) -> dict:
        t = x.trigger(LABEL + name, expression, priority, text, opdata=last, **kw)
        out: dict = {}
        for k, v in t.items():  # event_name comes right after name, as in the standard version
            out[k] = v
            if k == "name" and detail:
                out["event_name"] = LABEL + name + detail
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home, kind = (rule, "trigger_prototypes") if discovered else (x.export, "triggers")
        if len(keys) == 1:
            home = next(i for i in (protos if discovered else x.tpl["items"]) if i["key"] in keys)
        home.setdefault(kind, []).append(out)
        return out

    def add_item(key: str, name: str, text: str, component: str, **extra) -> str:
        x.tpl["items"].append({"uuid": x.uid(f"item/{key}"), "name": name, "key": key, "history": m("HISTORY.SLOW"), "description": text}
                              | extra | {"tags": [{"tag": "component", "value": component}]})
        return r(key)

    # --- A value that is missing from an answer is left out. In the standard version it makes the item unsupported, and Zabbix then
    #     evaluates none of the alerts that read it. An interface that leaves the table counts as notPresent(6).
    for node in x.tpl["items"] + protos:
        step = (node.get("preprocessing") or [{}])[0]
        if step.get("type") == "SNMP_WALK_VALUE" and "error_handler" not in step:
            gone = node["key"].startswith("eap.net.if.status")
            step |= {"error_handler": "CUSTOM_VALUE", "error_handler_params": "6"} if gone else {"error_handler": "DISCARD_VALUE"}
    rule["preprocessing"][0] |= {"error_handler": "DISCARD_VALUE"}
    rule.pop("enabled_lifetime", None)
    rule["enabled_lifetime_type"] = "DISABLE_NEVER"

    # --- Added items
    add_item(CHANGE_GET, "Get time of the last link changes", "Walk of IF-MIB::ifDescr and IF-MIB::ifLastChange, two values per interface.", "raw",
             type="SNMP_AGENT", snmp_oid=f"walk[{O_NAME},{O_CHANGE}]", delay=m("INTERVAL.CHANGE"), trends="0", value_type="TEXT")
    x.item(CHANGE_GET)["history"] = "0"
    changed = add_item(CHANGED, "Wired link: Uptime of the access point at the last link change",
                       "MIB: IF-MIB\nifLastChange of the first ethN interface. It also moves for a cut that is shorter than the polling interval.", "network",
                       type="DEPENDENT", trends="0", units="uptime", master_item={"key": CHANGE_GET},
                       preprocessing=[*extend.script(JS_CHANGED), {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["6h"]}])
    radios = add_item(RADIOS, "Wi-Fi interfaces in service",
                      "Number of radios (wifiN) and wireless networks (athN) whose IF-MIB::ifOperStatus is up, computed from the walk of the interface states.", "wireless",
                      type="DEPENDENT", trends="0", master_item={"key": CONFIG}, preprocessing=extend.script(JS_RADIOS))

    last1 = "{ITEM.LASTVALUE1}"
    uptime, ping, loss, clients = r(UPTIME), r(PING), r(LOSS), r(CLIENTS)
    # Values stored only when they change: with the uptime in the expression, Zabbix evaluates the alert at each reading. Always true, it decides nothing.
    clock = f"count({uptime},5m)>=0"

    def without_restarts(item: str, n: str, settled: str) -> str:
        """Number of falls of an item within 24 hours, without those of a restart. The new uptime arrives later than the fall: one fall more
        than the threshold is needed until things have settled. The last fall is recent, or the alert would stay open for 24 hours."""
        falls = f'changecount({item},24h,"dec")-changecount({uptime},24h,"dec")'
        return f'count({item},24h)>=2 and count({uptime},24h)>=2 and ({falls}>{n} or ({falls}>={n} and {settled})) and changecount({item},6h,"dec")>0'

    # --- The access point
    n = m("RESTART.COUNT.MAX")
    loop = alert("Device keeps restarting", f" (>={n} times in 24h)", f'count({uptime},24h)>=2 and changecount({uptime},24h,"dec")>={n} and changecount({uptime},6h,"dec")>0', "HIGH",
                 "Each restart cuts the Wi-Fi for a minute or two. Usual causes: PoE injector or switch port that is too weak or failing, outdoor cable or connector with water in it, overheating in the sun, "
                 "firmware bug. Try another PoE source first, then another cable, then update the firmware. A scheduled restart of the access point counts too. Closes after 6 hours without a restart.",
                 f"Uptime: {last1}", recovery=f'count({uptime},6h)>=2 and changecount({uptime},6h,"dec")=0')
    hide(loop, "Device has been restarted")
    silent = alert("No SNMP data although the device answers to ping", " (15m)", f'count({ping},15m,"eq","1")>=10 and count({uptime},15m)=0', "AVERAGE",
                   "The access point is alive but this template is blind: no other alert about its Wi-Fi can open. Usual causes: SNMP switched off or community changed, by hand, by an Omada controller that took over "
                   "the access point, or by a return to the factory settings. In that last case the Wi-Fi networks are lost too: check first that yours are still on the air.",
                   f"Ping: {last1}", recovery=f"count({uptime},5m)>0")
    hide(silent, "No SNMP data collection")
    n = m("CUTS.DAY")
    cuts = alert("Contact is lost and comes back again and again", f" (>={n} times in 24h, without a restart)",
                 without_restarts(ping, n, f'count({ping},5m,"eq","0")=0 and count({uptime},2m)>0'), "AVERAGE",
                 "The access point stays powered, but its network link comes and goes, often too briefly for the other alerts. Outdoors, the first cause is water in the cable, the connector or the PoE injector. "
                 "Open the connectors, look for rust or moisture, make a new end or change the cable, then try another switch port. If other devices have the same cuts, look at what they share. "
                 "Closes after 6 hours without a cut.", f"Ping: {last1}",
                 recovery=f'count({ping},6h)>=2 and count({ping},6h,"eq","0")=0', depends=(loop, standard("Unavailable by ICMP ping")))
    n = m("ICMP.LOSS.READINGS")
    alert("Packets are lost again and again", f" ({n} readings or more within 1h)", f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")>={n}', "WARNING",
          "The access point answers, but some packets are lost all the time: Wi-Fi calls and video suffer. Look for a damaged or wet cable, a loop, or a saturated link on the way to it. "
          "Readings without any answer are not counted: other alerts cover them.", f"Loss: {last1}", scope="performance",
          recovery=f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")<{n}/3', depends=(standard("High ICMP ping loss"), standard("Unavailable by ICMP ping"), cuts))
    alert("Interface states are no longer read", " although the device answers SNMP (15m)",
          f"count({radios},15m)=0 and count({radios},1d)>0 and count({uptime},15m)>=10", "AVERAGE",
          "The access point answers a simple SNMP question but not the walk of its interfaces: no alert about a radio or the Ethernet link can open any more. "
          "Usual causes: overloaded access point, SNMP timeout too short, firmware update that changed the table. Raise {$EAP225.INTERVAL.FAST} to lighten the load, then try snmpbulkwalk from the Zabbix server.",
          f"Wi-Fi interfaces in service: {last1}", recovery=f"count({radios},5m)>0")

    # --- Wi-Fi
    control = f'{m("WIFI.CONTROL")}=1'
    no_wifi = alert("Wi-Fi is off, no radio is in service", " (for 5m)", f"{control} and count({radios},5m)>=3 and max({radios},5m)=0 and max({radios},7d)>0", "HIGH",
                    "The access point answers on the cable, but neither its radios nor its wireless networks are up: nobody can connect. Open its web page and look at Wireless; if the radios are enabled there, "
                    "restart the access point. If the Wi-Fi is off on purpose, close this alert by hand; if it is switched off on a schedule, set {$EAP225.WIFI.CONTROL} to 0.",
                    f"Wi-Fi interfaces in service: {last1}", recovery=f'count({radios},5m,"gt","0")>0 or {m("WIFI.CONTROL")}<>1', manual_close=True)
    one_off = alert("A radio or a wireless network has stopped", " (for 15m)",
                    f"{control} and count({radios},15m)>=10 and max({radios},15m)>0 and max({radios},15m)<max({radios},7d)", "AVERAGE",
                    "Fewer Wi-Fi interfaces are in service than during the last 7 days: one band, or one network, is off. To know which one, look at the operational status of the interfaces in Latest data: "
                    "wifi0 and ath0 to ath9 are the 2.4 GHz band, wifi1 and ath10 to ath19 the 5 GHz band. After a restart or the detection of a radar, the 5 GHz band may legally stay silent for some minutes. "
                    "If you removed a network on purpose, close this alert by hand; it closes by itself after 7 days.",
                    f"Wi-Fi interfaces in service: {last1}", manual_close=True)
    n = m("WIFI.CHANGES.HOUR")
    alert("Radios stop and start again and again", f" (>={n} changes in 1h)", f"{control} and count({radios},1h)>=2 and changecount({radios},1h)>={n}", "WARNING",
          "The Wi-Fi of one band or more keeps disappearing for a moment, and each stop looks harmless. On 5 GHz, a radar nearby makes the access point change its channel: choose a channel from 36 to 48. "
          "On both bands: weak power supply, overheating or firmware bug.", f"Wi-Fi interfaces in service: {last1}",
          recovery=f"changecount({radios},1h)<{n}/3 or {m('WIFI.CONTROL')}<>1", depends=(loop, no_wifi, one_off))
    n = m("CLIENTS.LOST.MIN")
    # A radio that stops opens its own alert, and a restart too: both are left out here
    left = alert("All the clients left at the same time", f" ({n} or more, within about 10m)",
                 f"count({clients},5m)>=3 and max({clients},5m)=0 and count({clients},30m:now-15m)>=15 and min({clients},30m:now-15m)>={n} and last({uptime})>60m"
                 f" and (count({radios},10m)=0 or min({radios},10m)>=max({radios},1h))", "WARNING",
                 "The radios say that they are up, but nobody is connected any more. Try to connect with a phone. If it fails, restart the access point, then look at the password server (RADIUS), the VLAN and the DHCP server. "
                 "If everybody really left at the same time, there is nothing to do: the alert closes when a client comes back.", f"Clients: {last1}",
                 recovery=f'count({clients},5m,"gt","0")>0', manual_close=True)
    usual, weeks = m("CLIENTS.USUAL.MIN"), [f"2h:now/h-{168 * w - 1}h" for w in (1, 2, 3)]
    alert("No client, unlike the last 3 weeks at this hour", " (for 1h)",
          f"count({clients},1h)>=30 and max({clients},1h)=0 and " + " and ".join(f"trendcount({clients},{w})>=2" for w in weeks)
          + " and " + " and ".join(f"trendmin({clients},{w})>={usual}" for w in weeks), "WARNING",
          "On the same day and at the same hour, somebody was connected all the time during each of the last 3 weeks, and nobody is now. Holidays explain it; if not, try to connect with a phone, "
          "then restart the access point. An hour that is usually empty, such as the night, never opens this alert. Closes when a client comes back.", f"Clients: {last1}",
          recovery=f'count({clients},5m,"gt","0")>0', manual_close=True, depends=(no_wifi, one_off, left))
    top = m("CLIENTS.MAX")
    alert("Too many clients", f" (>{top} for 15m)", f"count({clients},15m)>=10 and min({clients},15m)>{top}", "WARNING",
          "All the clients of a band share its air time: with so many, everything becomes slow for everybody. Move the fixed devices to the cable, put the fast ones on 5 GHz, or add an access point.",
          f"Clients: {last1}", scope="capacity", recovery=f"max({clients},15m)<=0.8*{top}")

    # --- The Ethernet link. The override below removes these alerts from the other interfaces: no alert of theirs may depend on one of them
    speed, status = r(f"eap.net.if.speed[{NAME}]"), r(f"eap.net.if.status[{NAME}]")
    get = {k: r(f"eap.net.if.{k}[{NAME}]") for k in ("in", "out", "in.errors", "in.nucast")}
    slow = standard(port + "Ethernet speed degraded")
    for i in protos:
        if slow in i.get("trigger_prototypes", []):
            i["trigger_prototypes"].remove(slow)
            if not i["trigger_prototypes"]:
                del i["trigger_prototypes"]
    rule.setdefault("trigger_prototypes", []).append(slow)
    # In Mbit/s: Zabbix reads 1G as 1024^3, above the speed of a gigabit link
    slowest = m("IF.SPEED.MIN", NAME)
    slow["expression"] = (f"last({speed})>0 and last({speed})<1000000*{slowest} and count({speed},13h:now-5m)>0 and last({speed},#1:now-5m)=last({speed}) and last({status})=1 and {clock}")
    slow["description"] = (
        "The Ethernet link of the access point runs below {$EAP225.IF.SPEED.MIN} Mbit/s, usually at 100 Mbit/s instead of 1 Gbit/s: most often one damaged or wet pair in the outdoor cable. "
        "Check the connectors for moisture and rust, then the cable, the PoE injector and the switch port. If your PoE source cannot do more than 100 Mbit/s, set the macro to 100.")
    link = standard(port + "Link down")
    link["priority"] = "INFO"
    link["description"] += ("\nInformation only in this version: it tells which interface is down. The alerts about the radios say what it means for the Wi-Fi, "
                            "and without its Ethernet link the access point does not answer at all.")
    n = m("IF.WIRED.CHANGES.DAY")
    alert("Wired link goes down and up", f" (>={n} changes in 24h)",
          f'count({changed},1d)>=2 and count({uptime},1d)>=2 and changecount({changed},1d)-3*changecount({uptime},1d,"dec")>={n}', "INFO",
          "The access point itself saw its Ethernet link change several times, even for a cut of a second. Check the outdoor cable and its connectors for water, then the PoE source. "
          "Information only: this value was not checked on a real access point yet. Once you have seen it move when you unplug the cable, you can raise the severity.",
          f"Last change: {last1}", depends=(cuts,))
    wired = f"Wired link {NAME}: "
    n, bad = m("IF.ERRORS.HOUR"), get["in.errors"]
    alert(wired + "Frames are damaged all the time", f" (>={n} within 1h)",
          f'count({bad},20m,"gt","0")>0 and count({bad},20m:now-40m,"gt","0")>0 and 3600*avg({bad},1h)>={n}', "WARNING",
          "The cable damages some of the frames, too few for the standard alert, but all along the hour. Outdoors this is how water in a cable or a rusty connector starts, long before the link fails. "
          "Make a new end or change the cable, keep it away from power lines, then try another switch port.", f"Errors: {last1}/s", scope="error", discovered=True,
          recovery=f"count({bad},1h)=0 or 3600*avg({bad},1h)<{n}/2", depends=(standard(port + "High inbound error rate"),))
    n, flood = m("IF.BROADCAST.MAX"), get["in.nucast"]
    alert(wired + "Flood of broadcast frames", f" (>{n}/s for 5m)", f"count({flood},5m)>=3 and min({flood},5m)>{n}", "WARNING",
          "The cable brings far too many broadcast or multicast frames. The access point sends them again on the air at the lowest speed, which alone can stop the Wi-Fi. "
          "Look for a loop on the switches first, then for a video stream in multicast without IGMP snooping.", f"Broadcast and multicast: {last1}/s", scope="performance", discovered=True,
          recovery=f"count({flood},5m)=0 or max({flood},5m)<{n}/2")
    top = m("IF.UTIL.MAX")
    known = f"count({speed},13h)>0 and last({speed})>0"
    alert(wired + "Link is saturated", f" (>{top}% for 15m)",
          f"{known} and (" + " or ".join(f"(count({get[k]},15m)>=10 and 100*avg({get[k]},15m)>{top}*last({speed}))" for k in ("in", "out")) + ")", "WARNING",
          "The cable is the bottleneck: everybody on the Wi-Fi waits. If the link runs at 100 Mbit/s, repair or replace what slows it down; if not, look for the client that copies or streams so much.",
          "Speed: {ITEM.LASTVALUE1}", scope="capacity", discovered=True,
          recovery=f"count({speed},13h)=0 or last({speed})=0 or (" + " and ".join(f"(count({get[k]},5m)=0 or 100*avg({get[k]},5m)<({top}-10)*last({speed}))" for k in ("in", "out")) + ")",
          depends=(slow,))
    alert(wired + "Traffic counters are no longer read", " although the device answers SNMP (15m)",
          f"count({get['in']},15m)=0 and count({get['in']},1h:now-15m)>0 and count({uptime},15m)>=10 and count({radios},15m)>0", "WARNING",
          "The access point answers the other SNMP questions but not the walk of its counters, so traffic and errors are no longer watched. This walk is read every second: "
          "raise {$EAP225.INTERVAL.FAST} to 5s to lighten the load.", f"Received: {last1}", scope="notice", discovered=True, recovery=f"count({get['in']},5m)>0")
    rule["overrides"] = [{
        "name": "Alerts of the wired link only", "step": "1",
        "filter": {"conditions": [{"macro": NAME, "value": m("IF.WIRED.MATCHES"), "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]},
        "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": t, "discover": "NO_DISCOVER"} for t in ("Wired link", "Ethernet speed degraded")]}]

    x.tpl["macros"] += [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "If the Ethernet link cannot do 1 Gbit/s, set {$EAP225.IF.SPEED.MIN} to 100. If the Wi-Fi is switched off on a schedule, set {$EAP225.WIFI.CONTROL} to 0.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
