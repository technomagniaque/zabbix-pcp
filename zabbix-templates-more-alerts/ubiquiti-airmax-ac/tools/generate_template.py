#!/usr/bin/env python3
"""Build the extended alerts version of the Ubiquiti airMAX AC template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_ubiquiti_airmax_ac_snmp.yaml"]
LABEL = "Ubiquiti airMAX: "
IF_RULE, STA_RULE = "airmax.net.if.discovery", "airmax.sta.discovery"
UPTIME, PING, LOSS, STATIONS = "airmax.system.uptime", "icmpping", "icmppingloss", "airmax.wl.sta_count"
FAST, SLOW, CONFIG, STATS = "airmax.radio.fast.walk", "airmax.radio.slow.walk", "airmax.net.if.config.walk", "airmax.net.if.stats.walk"
IF_ROWS = "airmax.net.if.rows"
NAME, STA = "{#IFNAME}", "Station {#STA.NAME} ({#STA.IP}): "
# What is usual: the week that ended yesterday, and the same length 4 weeks ago, which a slow drift has not reached yet
USUAL = ("168h:now/h-24h", "168h:now/h-672h")

MACROS = [
    ("LINK.CONTROL", "1", "Set to 0 on one end when both ends of the bridge are monitored: the alerts about the shared radio link then come from the other end only."),
    ("PING.WINDOW", "#3", "How long the ping must fail before the device counts as unavailable. Set it to 4m on the far end of a bridge."),
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24 hours."),
    ("CUTS.DAY", "4", "Average threshold for the number of times the device stops answering to ping within 24 hours, without its restarts."),
    ("ICMP.LOSS.READINGS", "20", "Warning threshold for the number of readings with some lost packets within 1 hour. Readings without any answer are not counted."),
    ("LINK.DROPS.DAY", "4", "Average threshold for the number of times a station connects again within 24 hours, without the restarts of this device."),
    ("SIGNAL.DROP", "6", "Warning threshold for the loss of signal, in dB below the usual level, during 6 hours. 6 dB is a quarter of the power."),
    ("NOISE.RISE", "6", "Warning threshold for the rise of the noise, in dB above the usual level, during 6 hours."),
    ("SNR.MIN", "15", "Average threshold for the distance between the signal and the noise, in dB, on average for 15 minutes."),
    ("CHAIN.DIFF.MAX", "6", "Warning threshold for the difference between the two chains (polarizations), in dB, on average for 30 minutes."),
    ("CAPACITY.MIN.PCT", "60", "Warning threshold for the capacity of the radio link, in % of its usual value, during 12 hours."),
    ("AIRTIME.MAX", "90", "Warning threshold for the air time used in both directions by one station, in %, on average for 15 minutes."),
    ("CHANNEL.CHANGES.DAY", "3", "Warning threshold for the changes of the radio frequency within 24 hours."),
    ("IF.WIRED.MATCHES", "^eth[0-9]+$", "Regex of the names of the wired interfaces."),
    ("IF.SPEED.MIN", "1000", "Lowest normal speed of the Ethernet link, in Mbit/s. Set it to 100 if the device, the PoE injector or the switch cannot do more."),
    ("IF.WIRED.CHANGES.DAY", "6", "Warning threshold for the changes of state of the Ethernet link within 24 hours. A cut and its return count for two."),
    ("IF.ERRORS.HOUR", "100", "Warning threshold for the damaged frames received on the Ethernet link within 1 hour, when they are spread over the hour."),
]

JS_IF_ROWS = r"""
// Number of interfaces whose ifOperStatus is in the walk
var rows = value.match(/(?:^|\n)\.?1\.3\.6\.1\.2\.1\.2\.2\.1\.8\.\d+ = (?:[A-Za-z0-9-]+: )?(?:[a-zA-Z]+\()?\d/g);
if (!rows) {
    throw 'no interface states in the walk';
}
return rows.length;
"""
JS_READ = r"""
function read(oid, missing) {
    var m = new RegExp('(?:^|\\n)\\.?' + oid.replace(/\./g, '\\.') + ' = (?:[A-Za-z0-9-]+: )?(-?\\d+)').exec(value);
    if (!m && missing === undefined) {
        throw 'missing ' + oid;
    }
    return m ? Number(m[1]) : missing;
}
"""
JS_SNR = "// Signal minus noise floor, both from the same walk" + JS_READ + r"""return read('1.3.6.1.4.1.41112.1.4.5.1.5.1') - read('1.3.6.1.4.1.41112.1.4.5.1.8.1');"""
JS_MEMORY = "// Used memory without buffers and cache, in %. A firmware may leave out the last two" + JS_READ + r"""var total = read('1.3.6.1.4.1.10002.1.1.1.1.1.0');
if (total <= 0) {
    throw 'the size is 0';
}
return 100 * (total - read('1.3.6.1.4.1.10002.1.1.1.1.2.0') - read('1.3.6.1.4.1.10002.1.1.1.1.3.0', 0) - read('1.3.6.1.4.1.10002.1.1.1.1.4.0', 0)) / total;"""


def m(name: str, context: str = "") -> str:
    return "{$AIRMAX." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("ubiquiti-airmax-ac", filename)
    rules, r = {d["key"]: d for d in x.tpl["discovery_rules"]}, x.ref
    ports, peers = rules[IF_RULE], rules[STA_RULE]

    def everything() -> list[dict]:
        return list(x.triggers()) + [t for d in rules.values() for n in [d, *d["item_prototypes"]] for t in n.get("trigger_prototypes", [])]

    def standard(name: str) -> dict:
        return next(t for t in everything() if t["name"] == LABEL + name)

    def hide(by: dict, *names: str) -> None:
        """A standard alert that says less than another one waits for it."""
        for name in names:
            t = standard(name)
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(by)]

    def alert(name: str, detail: str, expression: str, priority: str, text: str, last: str, *, rule: dict | None = None, **kw) -> dict:
        t = x.trigger(LABEL + name, expression, priority, text, opdata=last, **kw)
        out: dict = {}
        for k, v in t.items():  # event_name comes right after name, as in the standard version
            out[k] = v
            if k == "name" and detail:
                out["event_name"] = LABEL + name + detail
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or "")))
        home, kind = (rule, "trigger_prototypes") if rule else (x.export, "triggers")
        if len(keys) == 1:
            home = next(i for i in (rule["item_prototypes"] if rule else x.tpl["items"]) if i["key"] in keys)
        home.setdefault(kind, []).append(out)
        return out

    # --- A value that is missing from an answer is left out. In the standard version it makes the item unsupported, and Zabbix then
    #     evaluates none of the alerts that read it. An interface that leaves the table counts as notPresent(6), if the table is there.
    for node in x.tpl["items"] + ports["item_prototypes"] + peers["item_prototypes"]:
        step = (node.get("preprocessing") or [{}])[0]
        if step.get("type") != "SNMP_WALK_VALUE" or "error_handler" in step:
            continue
        if node["key"].startswith("airmax.net.if.status"):
            step |= {"error_handler": "CUSTOM_VALUE", "error_handler_params": "6"}
            node["preprocessing"].insert(0, {"type": "MATCHES_REGEX", "parameters": [r"\.2\.2\.1\.8\.\d+ = "], "error_handler": "DISCARD_VALUE"})
        else:
            step |= {"error_handler": "DISCARD_VALUE"}
    # The state and the speed of an interface are stored at each reading: an alert can then ask for several readings of the same item. Stored only when
    # they change, they need a second item to be evaluated, and an alert opens and closes at once when that one arrives first with news of the end
    for node in ports["item_prototypes"]:
        if node["key"].startswith(("airmax.net.if.status", "airmax.net.if.speed")):
            node["preprocessing"] = [s for s in node["preprocessing"] if s["type"] != "DISCARD_UNCHANGED_HEARTBEAT"]
    for d in (ports, peers):
        d["preprocessing"][0] |= {"error_handler": "DISCARD_VALUE"}
        d.pop("enabled_lifetime", None)
        d["enabled_lifetime_type"] = "DISABLE_NEVER"
    for key in ("airmax.radio.frequency", "airmax.wl.channel_width"):
        x.item(key)["units"] = "!MHz"  # without the mark, Zabbix writes 5.18 KMHz
    # Calculated items are unsupported until the first values, and go on with the last ones when the walk stops
    for key, master, code in (("airmax.wl.snr", FAST, JS_SNR), ("airmax.memory.util", SLOW, JS_MEMORY)):
        i = x.item(key)
        i.pop("params")
        i.pop("delay", None)
        i |= {"type": "DEPENDENT", "master_item": {"key": master}, "preprocessing": extend.script(code)}

    # --- Added item
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{IF_ROWS}"), "name": "Interfaces reported", "type": "DEPENDENT", "key": IF_ROWS, "history": m("HISTORY.SLOW"), "trends": "0",
        "description": "Number of interfaces in the last walk of IF-MIB::ifTable. This number shows that the states and speeds are still read, whatever the names of the interfaces.",
        "master_item": {"key": CONFIG}, "preprocessing": extend.script(JS_IF_ROWS), "tags": [{"tag": "component", "value": "network"}]})

    last1 = "{ITEM.LASTVALUE1}"
    uptime, ping, loss, stations, rows = r(UPTIME), r(PING), r(LOSS), r(STATIONS), r(IF_ROWS)
    cpu, load = r("airmax.cpu.util"), r("airmax.cpu.load.1m")
    signal, noise, chain0, chain1 = r("airmax.wl.signal"), r("airmax.wl.noise_floor"), r("airmax.radio.rssi.chain0"), r("airmax.radio.rssi.chain1")
    shared, not_shared = f'{m("LINK.CONTROL")}=1', f'{m("LINK.CONTROL")}<>1'
    # Values stored only when they change: with one that always comes, Zabbix evaluates the alert at each reading. Always true, it decides nothing.
    clock = f"count({uptime},5m)>=0"

    # Zabbix reads the recovery expression only once the problem expression is false. An alert that counts over 24 hours and closes after some quiet
    # hours therefore also asks for a recent event in its problem expression
    def without_restarts(item: str, n: str, settled: str) -> str:
        """Number of falls of an item within 24 hours, without those of a restart. The new uptime may arrive later than the fall: one fall more
        than the threshold is needed until things have settled."""
        falls = f'changecount({item},24h,"dec")-changecount({uptime},24h,"dec")'
        return f'count({item},24h)>=2 and count({uptime},24h)>=2 and ({falls}>{n} or ({falls}>={n} and {settled})) and changecount({item},6h,"dec")>0'

    # --- How long the ping must fail: longer on the far end of a bridge, so that the near end tells the cut first
    dead, window = standard("Unavailable by ICMP ping"), m("PING.WINDOW")
    dead["expression"] = f"count({ping},{window})>=3 and max({ping},{window})=0"
    for t in everything():
        for d in t.get("dependencies", []):
            if d["name"] == dead["name"]:
                d["expression"] = dead["expression"]
    down, weak = next(t for t in x.triggers() if t["name"].startswith(LABEL + "Wireless link down")), standard("Weak wireless signal")
    hide(down, "Weak wireless signal")

    # --- The device
    n = m("RESTART.COUNT.MAX")
    loop = alert("Device keeps restarting", f" (>={n} times in 24h)", f'count({uptime},24h)>=2 and changecount({uptime},24h,"dec")>={n} and changecount({uptime},6h,"dec")>0', "HIGH",
                 "Each restart cuts the bridge for a minute or two, and everything behind it. Usual causes: PoE injector that is too weak or failing, outdoor cable or connector with water in it, "
                 "unstable mains in the building, firmware bug. Try another PoE injector first, then another cable, then update airOS. The ping watchdog of airOS also restarts the device when the address "
                 "it watches stops answering: look at Services > Ping Watchdog. Closes after 6 hours without a restart.",
                 f"Uptime: {last1}", recovery=f'count({uptime},6h)>=2 and changecount({uptime},6h,"dec")=0')
    hide(loop, "Device has been restarted")
    silent = alert("No SNMP data although the device answers to ping", " (15m)", f'count({ping},15m,"eq","1")>=10 and count({uptime},15m)=0', "AVERAGE",
                   "The device is alive but this template is blind: no alert about the radio link can open. Usual causes: SNMP agent switched off or community changed (Services > SNMP Agent), "
                   "interface of the Zabbix host not set to SNMPv1, or a return to the factory settings. Check first that the bridge still carries the traffic.",
                   f"Ping: {last1}", recovery=f"count({uptime},5m)>0")
    hide(silent, "No SNMP data collection")
    n = m("CUTS.DAY")
    cuts = alert("Contact is lost and comes back again and again", f" (>={n} times in 24h, without a restart)",
                 f"{shared} and " + without_restarts(ping, n, f'count({ping},5m,"eq","0")=0 and count({uptime},2m)>0'), "AVERAGE",
                 "The device stays powered, but the way to it comes and goes, often too briefly for the other alerts. On the end that is near the Zabbix server, the first cause outdoors is water in the Ethernet "
                 "cable, the connector or the PoE injector: open the connectors, look for rust, make a new end or change the cable. On the far end, it is usually the radio link itself: look at the signal of both ends. "
                 "Closes after 6 hours without a cut.", f"Ping: {last1}",
                 recovery=f'(count({ping},6h)>=2 and count({ping},6h,"eq","0")=0) or {not_shared}', depends=(loop, dead))
    n = m("ICMP.LOSS.READINGS")
    alert("Packets are lost again and again", f" ({n} readings or more within 1h)", f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")>={n}', "WARNING",
          "The device answers, but some packets are lost all the time: calls, video and remote desktops suffer. On the far end, look at the radio link (signal, noise, air time); on the near end, "
          "at the cable, the switch port, or a loop. Readings without any answer are not counted: other alerts cover them.", f"Loss: {last1}", scope="performance",
          recovery=f'count({loss},1h,"gt","0")-count({loss},1h,"ge","100")<{n}/3', depends=(standard("High ICMP ping loss"), dead, cuts, down))
    alert("Radio values are no longer read", " although the device answers SNMP (15m)",
          f"count({uptime},15m)>=10 and ((count({cpu},15m)=0 and trendcount({cpu},24h:now/h)>0) or (count({load},15m)=0 and trendcount({load},24h:now/h)>0))", "AVERAGE",
          "The device answers a simple SNMP question but not one of the two walks of its radio tables: a signal that falls, or a bridge that is down, would not be told any more. "
          "Usual causes: device too busy, SNMP timeout too short for a slow or lossy link, airOS update that changed the tables. Raise {$AIRMAX.INTERVAL.FAST} to 5s to lighten the load, then try snmpwalk -v1 "
          "from the Zabbix server.", f"Uptime: {last1}", scope="notice", recovery=f"(count({cpu},5m)>0 or trendcount({cpu},24h:now/h)=0) and (count({load},5m)>0 or trendcount({load},24h:now/h)=0)")
    alert("Interface states are no longer read", " although the device answers SNMP (15m)", f"count({uptime},15m)>=10 and count({rows},15m)=0 and count({rows},1d)>0", "AVERAGE",
          "The device answers a simple SNMP question but not the walk of its interfaces: an Ethernet link that is down or slow would not be told any more. Usual causes: device too busy, SNMP timeout too short, "
          "airOS update that changed the table. Raise {$AIRMAX.INTERVAL.FAST} to 5s to lighten the load, then try snmpwalk -v1 from the Zabbix server.",
          f"Uptime: {last1}", scope="notice", recovery=f"count({rows},5m)>0")

    # --- The radio
    def unusual(item: str, hours: str, test, usual: tuple[str, ...] = USUAL) -> str:
        """The last hours and the last 15 minutes are both far from what is usual, now or 4 weeks ago."""
        return (f"count({item},15m)>0 and trendcount({item},{hours}:now/h)>0 and (" + " or ".join(
            f"(trendcount({item},{u})>0 and {test(f'trendavg({item},{hours}:now/h)', f'trendavg({item},{u})')} and {test(f'avg({item},15m)', f'trendavg({item},{u})')})" for u in usual) + ")")

    def normal(item: str, test, usual: tuple[str, ...] = USUAL) -> str:
        return f"(count({item},15m)>0 and " + " and ".join(f"(trendcount({item},{u})=0 or {test(f'avg({item},15m)', f'trendavg({item},{u})')})" for u in usual) + ")"

    lowest = m("SNR.MIN")
    drowned = alert("Noise almost covers the signal", f" (<{lowest} dB apart for 15m)", f"count({signal},15m)>=3 and count({noise},15m)>=3 and avg({signal},15m)-avg({noise},15m)<{lowest}", "AVERAGE",
                    "The signal is strong enough, but the noise around it is nearly as strong: the link slows down and may drop. Another transmitter uses the same frequency or one next to it. "
                    "Open airView on the device to see the spectrum, then choose a quieter channel on the access point end, or a narrower channel width.",
                    f"Signal: {last1}, noise: {{ITEM.LASTVALUE2}}", scope="performance", recovery=f"count({signal},15m)>0 and count({noise},15m)>0 and avg({signal},15m)-avg({noise},15m)>{lowest}+3",
                    depends=(down, weak))
    n = m("NOISE.RISE")
    noisy = alert("Noise is higher than usual", f" (+{n} dB or more for 6h)", unusual(noise, "6h", lambda a, b: f"{a}>={b}+{n}"), "WARNING",
                  "A new transmitter is close to the frequency of the bridge: a neighbour, another bridge, or an access point of yours. The link still holds but has less margin for bad weather. "
                  "Open airView to see the spectrum and choose a quieter channel. Compared with the previous week and with 4 weeks ago. If the new level is normal, raise the macro on this host; "
                  "the alert closes by itself after 5 weeks at most.", f"Noise: {last1}", scope="performance", recovery=normal(noise, lambda a, b: f"{a}<{b}+{n}/2"), depends=(down, drowned))
    n, mask = m("CHAIN.DIFF.MAX"), r("airmax.radio.chainmask")
    apart = f"abs(avg({chain0},30m)-avg({chain1},30m))"
    chains = alert("One polarization is much weaker than the other", f" (>{n} dB apart for 30m)",
                   f"count({chain0},30m)>=3 and count({chain1},30m)>=3 and {apart}>{n} and (count({mask},13h)=0 or bitand(last({mask}),3)=3)", "WARNING",
                   "The radio sends two streams, one vertical and one horizontal, and one of them arrives much weaker: the link loses up to half of its capacity. Usual causes: antenna that turned on its mast, "
                   "water in the feed, an obstacle such as a branch or a metal edge, or a failing radio. Check that both antennas are straight and point at each other. "
                   "If the two values never were close, turn one antenna slowly around its axis while you read them in airOS.",
                   f"Chain 0: {last1}, chain 1: {{ITEM.LASTVALUE2}}", scope="performance", recovery=f"count({chain0},30m)>0 and count({chain1},30m)>0 and {apart}<{n}-2", depends=(down,))
    frequency, n = r("airmax.radio.frequency"), m("CHANNEL.CHANGES.DAY")
    channel = alert("Radio channel keeps changing", f" (>={n} times in 24h)", f"count({frequency},24h)>=2 and changecount({frequency},24h)>={n} and changecount({frequency},12h)>0 and {clock}", "WARNING",
                    "Each change cuts the bridge, for a minute or more on the channels shared with radars (DFS), where the device must leave as soon as it hears one. "
                    "Choose a fixed channel outside the DFS range that your country allows, usually below 5250 MHz or above 5725 MHz. Closes after 12 hours without a change.",
                    f"Frequency: {last1}", recovery=f"count({frequency},12h)>=1 and changecount({frequency},12h)=0 and {clock}")
    least, usual_count = m("STA.MIN"), f"trendavg({stations},168h:now/h)"
    alert("A station is missing", " (for 15m)",
          f"count({stations},15m)>=3 and max({stations},15m)>={least} and trendcount({stations},168h:now/h)>0 and max({stations},15m)<{usual_count}-0.5", "AVERAGE",
          "This access point serves several stations and one of them is gone: its building has no network any more. The items of the missing station have stopped: look for its name in Latest data. "
          "Check its power first, then its antenna. For a bridge between two points, the alert \"Wireless link down\" tells the same. If you removed it on purpose, wait: the alert closes by itself within a few days.",
          f"Stations: {last1}", recovery=f"count({stations},15m)>0 and (trendcount({stations},168h:now/h)=0 or max({stations},15m)>={usual_count}-0.5)", depends=(down,))

    # --- Each station: on a bridge, both ends list the other one
    def peer(key: str) -> str:
        return r(f"airmax.sta.{key}[{{#SNMPINDEX}}]")

    n, connected = m("LINK.DROPS.DAY"), peer("conn_time")
    alert(STA + "Link keeps dropping", f" (>={n} times in 24h)",
          f"{shared} and " + without_restarts(connected, n, f"last({connected})>5m"), "AVERAGE",
          "The radio link was lost and made again several times, often too briefly for the other alerts. If the far end also says that it restarts, repair its power first. If not: weak signal, noise, antenna that moves "
          "in the wind, or radar on a DFS channel. Look at the signal and the noise at the time of the drops, then tighten the mast and the brackets. Closes after 6 hours without a drop.",
          f"Connected for: {last1}", rule=peers, recovery=f'(count({connected},6h)>=2 and changecount({connected},6h,"dec")=0) or {not_shared}', depends=(channel, loop))
    n, level = m("SIGNAL.DROP"), peer("signal")
    drift = alert(STA + "Signal is weaker than usual", f" (-{n} dB or more for 6h)", f"{shared} and " + unusual(level, "6h", lambda a, b: f"{a}<={b}-{n}"), "WARNING",
                  "The link still works, but it has lost much of its margin: the next storm may cut it. A shower passes in less time than this alert needs. Usual causes: antenna moved by the wind, "
                  "snow or ice on the dish, leaves or a branch that grew into the path, something new between the two buildings, or a lower output power. Look at both antennas, clear them, then align them again. "
                  "Compared with the previous week and with 4 weeks ago, to see a slow drift too. If the new level is normal, raise the macro on this host; the alert closes by itself after 5 weeks at most.",
                  f"Signal: {last1}", scope="performance", rule=peers, recovery=normal(level, lambda a, b: f"{a}>{b}-{n}/2") + f" or {not_shared}", depends=(down, weak))
    n, ways = m("CAPACITY.MIN.PCT"), [peer("tx_capacity"), peer("rx_capacity")]
    slow_air = alert(STA + "Capacity is lower than usual", f" (<{n}% for 12h)",
                     f"{shared} and count({ways[0]},15m)+count({ways[1]},15m)>0 and (" + " or ".join("(" + unusual(w, "12h", lambda a, b: f"{a}<{b}*{n}/100", USUAL[:1]) + ")" for w in ways) + ")", "WARNING",
                     "The radio link can carry much less than usual, in one direction at least, although no alert explains it by the signal, the noise or a polarization of this end. Look at the same values on the far end: "
                     "its own noise or a chain of its radio lowers the capacity seen here. A narrower channel width chosen on purpose does it too: the alert then closes by itself after 8 days at most.",
                     "To the station: {ITEM.LASTVALUE1}, from it: {ITEM.LASTVALUE2}", scope="performance", rule=peers,
                     recovery="(" + " and ".join(normal(w, lambda a, b: f"{a}>={b}*({n}+10)/100", USUAL[:1]) for w in ways) + f") or {not_shared}", depends=(down, weak, drowned, noisy, chains, drift))
    n, air = m("AIRTIME.MAX"), [peer("tx_airtime"), peer("rx_airtime")]
    alert(STA + "Radio link is saturated", f" (>{n}% of the air time for 15m)",
          f"{shared} and count({air[0]},15m)>=3 and count({air[1]},15m)>=3 and avg({air[0]},15m)+avg({air[1]},15m)>{n}", "WARNING",
          "The bridge is the bottleneck: everything that crosses it waits. Look for the copy, the backup or the video stream that fills it, and move it to the night. If the traffic is not higher than usual, "
          "the link itself has become slower: look at its capacity and its signal.", f"To the station: {last1}, from it: {{ITEM.LASTVALUE2}}", scope="capacity", rule=peers,
          recovery=f"(count({air[0]},15m)>0 and count({air[1]},15m)>0 and avg({air[0]},15m)+avg({air[1]},15m)<{n}-10) or {not_shared}", depends=(slow_air,))

    # --- The Ethernet link. The override below removes these alerts from the other interfaces: no alert of theirs may depend on one of them
    speed, status = r(f"airmax.net.if.speed[{NAME}]"), r(f"airmax.net.if.status[{NAME}]")
    received, bad = r(f"airmax.net.if.in[{NAME}]"), r(f"airmax.net.if.in.errors[{NAME}]")
    port, wired = f"Interface {NAME}: ", f"Wired link {NAME}: "
    slow, link = standard(port + "Ethernet speed degraded"), standard(port + "Link down")
    for i in ports["item_prototypes"]:  # both now read several items
        kept = [t for t in i.pop("trigger_prototypes", []) if t is not slow and t is not link]
        if kept:
            i["trigger_prototypes"] = kept
    ports.setdefault("trigger_prototypes", [])
    ports["trigger_prototypes"] = [t for t in ports["trigger_prototypes"] if t is not slow and t is not link] + [slow, link]

    def is_down(value: str) -> str:
        return f"({value}=2 or {value}=6 or {value}=7)"

    control = m("IFCONTROL", NAME)
    link["expression"] = f'{control}=1 and {is_down(f"last({status})")} and count({status},3m)>=3 and count({status},3m,"eq","1")=0'
    link["recovery_expression"] = f"not {is_down(f'last({status})')} or {control}=0"
    link["priority"] = "HIGH"
    link["description"] = (
        "The interface has been down, or gone from the table, for 3 minutes.\nOn an Ethernet port (High): the device still answers through the radio, but the building behind it is cut off. "
        "Check the switch and the PoE injector on that side, then the outdoor cable and its connectors.\n"
        "On the other interfaces it is an Information: the alert \"Wireless link down\" tells what matters. Set {$AIRMAX.IFCONTROL} to 0 with the name of the interface as context to ignore an unused port.")
    lowest = m("IF.SPEED.MIN", NAME)
    # In Mbit/s: Zabbix reads 1G as 1024^3, above the speed of a gigabit link
    slow["expression"] = f"count({speed},5m)>=3 and min({speed},5m)>0 and max({speed},5m)<1000000*{lowest} and last({status})=1"
    slow["description"] = (
        "The Ethernet link of the device runs below {$AIRMAX.IF.SPEED.MIN} Mbit/s, usually at 100 Mbit/s instead of 1 Gbit/s: most often one damaged or wet pair in the outdoor cable, and less than the radio can carry. "
        "Check the connectors for moisture and rust, then the cable, the PoE injector and the switch port. If your model or your PoE injector cannot do more than 100 Mbit/s, set the macro to 100.")
    n = m("IF.WIRED.CHANGES.DAY")
    alert(wired + "Goes down and up", f" (>={n} changes in 24h)", f"count({status},24h)>=2 and changecount({status},24h)>={n} and changecount({status},12h)>0", "WARNING",
          "The Ethernet link behind the device is lost and comes back, each time for too short to be told. Outdoors, look for water in the cable and its connectors, then try another PoE injector and another switch port. "
          "A switch that is restarted counts too. Closes after 12 hours without a change.", f"State: {last1}", rule=ports,
          recovery=f"count({status},12h)>=1 and changecount({status},12h)=0", depends=(link, loop))
    n = m("IF.ERRORS.HOUR")
    alert(wired + "Frames are damaged all the time", f" (>={n} within 1h)",
          f'count({bad},20m,"gt","0")>0 and count({bad},20m:now-40m,"gt","0")>0 and 3600*avg({bad},1h)>={n}', "WARNING",
          "The cable damages some of the frames, too few for the standard alert, but all along the hour. Outdoors this is how water in a cable or a rusty connector starts, long before the link fails. "
          "Make a new end or change the cable, keep it away from power lines, then try another switch port.", f"Errors: {last1}", scope="error", rule=ports,
          recovery=f"count({bad},1h)=0 or 3600*avg({bad},1h)<{n}/2", depends=(standard(port + "High inbound error rate"),))
    alert(wired + "Traffic counters are no longer read", " although the device answers SNMP (15m)",
          f"count({received},15m)=0 and trendcount({received},24h:now/h)>0 and count({uptime},15m)>=10 and count({rows},15m)>=10", "WARNING",
          "The device answers the other SNMP questions but not the walk of its counters, so traffic and errors are no longer watched. This walk is read every second: "
          "raise {$AIRMAX.INTERVAL.FAST} to 5s to lighten the load.", f"Received: {last1}", scope="notice", rule=ports, recovery=f"count({received},5m)>0")
    remove = [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": t, "discover": "NO_DISCOVER"} for t in ("Wired link", "Ethernet speed degraded")]
    ports["overrides"] = [{
        "name": "Alerts of the wired link only", "step": "1",
        "filter": {"conditions": [{"macro": NAME, "value": m("IF.WIRED.MATCHES"), "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]},
        "operations": [*remove, {"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": "Link down", "severity": "INFO"}]}]

    x.tpl["macros"] += [{"macro": m(n), "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "When both ends of a bridge are monitored, set {$AIRMAX.LINK.CONTROL} to 0 and {$AIRMAX.PING.WINDOW} to 4m on the far end, and make its ping alert depend on the near end (see the README).\n"
        "If the Ethernet link cannot do 1 Gbit/s, set {$AIRMAX.IF.SPEED.MIN} to 100.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
