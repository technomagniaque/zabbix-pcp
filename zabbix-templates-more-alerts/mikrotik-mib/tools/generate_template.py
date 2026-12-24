#!/usr/bin/env python3
"""Build the extended alerts version of the MikroTik template from the standard one (see ../../tools/extend.py).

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
FILES = ["template_mikrotik_mib_snmp.yaml"]
FAST, SYSTEM, SERVICES = "mikrotik.fast.get", "mikrotik.system.get", "mikrotik.services.get"
WATCH = "mikrotik.ifwatch.get"
UPTIME, VERSION_KEY, SERIAL = "mikrotik.system.uptime", "mikrotik.sw.version", "mikrotik.hw.serial"
CT, LEASES, IPSEC, CPU = "mikrotik.ct.total", "mikrotik.dhcp.leases", "mikrotik.ipsec.tunnels", "mikrotik.cpu.util.avg"
I = "[{#SNMPINDEX}]"
IF, SFP = "mikrotik.net.if", "mikrotik.sfp"
WEEK = "7d:now/d"  # the 7 days before today, read from the trends
O_IF, O_IFX, O_CPU = "1.3.6.1.2.1.2.2.1", "1.3.6.1.2.1.31.1.1.1", "1.3.6.1.2.1.25.3.3.1.2"
O_SFP_PRESENT = "1.3.6.1.4.1.14988.1.1.19.1.1.13"

WAN_NAMES, TUNNEL_NAMES = '^(pppoe-out|lte)[0-9]*$', '^(wg|wireguard|back-to-home)'
MACROS = [
    ("INTERVAL.IFWATCH", "1m", "Polling interval of the walk used only by the added interface and CPU alerts."),
    ("IF.WAN", "0", "Set to 1, with the interface name as context, for each interface that gives access to the Internet."),
    (f'IF.WAN:regex:"{WAN_NAMES}"', "1", "PPPoE and LTE clients with their default names give access to the Internet."),
    ("IF.CRITICAL", "0", "Set to 1, with the interface name as context, for each port that must never go down (uplink, server, access point)."),
    ("IF.TUNNEL", "0", "Set to 1, with the interface name as context, for each VPN tunnel that always has traffic (site to site, keepalive)."),
    ("IF.ERRCONTROL", "1", "Set to 0, with the interface name as context, to ignore the errors and discards of an interface."),
    (f'IF.ERRCONTROL:regex:"{TUNNEL_NAMES}"', "0", "WireGuard counts each packet to an absent peer as an error: this is normal."),
    ("IF.SPEEDCONTROL", "1", "Set to 0, with the interface name as context, for a port whose speed changes normally (computer asleep)."),
    ("IF.BANDWIDTH", "0", "Real bandwidth in bps, with the interface name as context (for example 500M for an Internet access). 0: negotiated speed."),
    ("IF.DOWN.TIME", "2m", "High threshold for the time that an important or Internet interface may stay down. Must be more than twice {$MIKROTIK.INTERVAL.FAST}."),
    ("IF.MUTE.TIME", "10m", "Threshold for the time without any received data on an Internet interface or a declared tunnel."),
    ("IF.CHANGES.MAX", "20", "Warning threshold for the number of state changes of an interface within 1h (one cut is two changes)."),
    ("WAN.CHANGES.MAX", "6", "Average threshold for the number of state changes of an Internet interface within 24h (one cut is two changes)."),
    ("IF.ERRORS.MINUTES", "20", "Warning threshold for the number of minutes with at least one error within 1h."),
    ("IF.DISCARDS.WARN", "200", "Warning threshold for the discarded packets per second, over 10 minutes."),
    ("IF.BROADCAST.CRIT", "500", "High threshold for the broadcast packets received per second on an interface, over 3 minutes."),
    ("CPU.UTIL.CRIT", "90", "High threshold for the average utilization of all CPU cores over 15 minutes, in %."),
    ("CT.MAX", "1048576", "Size of the connection tracking table: max-entries in /ip firewall connection tracking print."),
    ("CT.UTIL.CRIT", "80", "High threshold for the utilization of the connection tracking table, in %."),
    ("CT.SURGE.RATIO", "5", "Warning threshold for the number of connections compared with the average of the last 7 days."),
    ("CT.SURGE.MIN", "5000", "Below this number of connections, a surge is ignored."),
    ("DHCP.LEASES.MAX", "0", "Number of addresses that the DHCP server can give, for a router that does not list its pools by SNMP. 0: no alert."),
    ("DHCP.LEASES.USUAL.MIN", "3", "The alert about leases that all disappeared needs at least this daily average."),
    ("STORAGE.FORECAST.DAYS", "7", "Warning threshold for the estimated number of days before a storage or the memory is full."),
    ("TEMP.RISE", "12", "Warning threshold for the temperature above the average of the last 7 days, in °C."),
    ("VOLTAGE.DEVIATION", "10", "Average threshold for a voltage under its average, or over its highest value, of the last 7 days, in %."),
    ("SFP.DROP", "3", "Warning threshold for the loss of optical power compared with the last 7 days, in dB (3 dB is half of the light)."),
    ("SFP.RX.HIGH", "2", "Warning threshold for a received optical power that is too strong, in dBm."),
    ("SFP.TEMP.CRIT", "80", "High threshold for the temperature of an SFP module, in °C."),
    ("RESTART.COUNT.MAX", "3", "High threshold for the number of restarts within 24h."),
    ("SILENT.TIME", "30m", "Average threshold for the time without SNMP data while the router answers to ping."),
    ("ICMP.LOSS.HOUR", "5", "Warning threshold for the average packet loss over 1h, in %."),
    ("NETWATCH.CHANGES.MAX", "6", "Warning threshold for the number of state changes of a Netwatch probe within 1h."),
    ("NETWATCH.RTT.WARN", "0.2", "Warning threshold for the average response time of a Netwatch probe over 15 minutes, in s."),
    ("VRRP.CHANGES.MAX", "4", "Average threshold for the number of state changes of a VRRP router within 1h."),
    ("LTE.RSRP.LOW", "-115", "Warning threshold for the LTE signal (RSRP) over 15 minutes, in dBm."),
]


def m(name: str, context: str = "") -> str:
    return "{$MIKROTIK." + name + (f':"{context}"' if context else "") + "}"


def walk(oid: str, *steps: dict) -> list[dict]:
    return [{"type": "SNMP_WALK_VALUE", "parameters": [oid, "0"], "error_handler": "DISCARD_VALUE"}, *steps]


def per_second() -> dict:
    return {"type": "CHANGE_PER_SECOND", "parameters": [""]}


def build(filename: str) -> dict:
    x = extend.Extended("mikrotik-mib", filename)
    rules = {r["key"]: r for r in x.tpl["discovery_rules"]}
    r = x.ref

    def standard(name: str) -> dict:
        pool = list(x.triggers())
        for rule in rules.values():
            pool += rule.get("trigger_prototypes", [])
            for i in rule["item_prototypes"]:
                pool += i.get("trigger_prototypes", [])
        return next(t for t in pool if t["name"] == name)

    def hide(name: str, *by: dict) -> None:
        """A standard alert that says less than a new one waits for it."""
        t = standard(name)
        t["dependencies"] = t.get("dependencies", []) + [extend.dependency(d) for d in by]

    def alert(rule: str, name: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        t = x.trigger(name, expression, priority, text, opdata=last, **kw)
        keys = set(re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + kw.get("recovery", "")))
        home = rules[rule] if rule else x.export
        kind = "trigger_prototypes" if rule else "triggers"
        if len(keys) == 1:
            pool = home["item_prototypes"] if rule else x.tpl["items"]
            home, kind = next(i for i in pool if i["key"] in keys), kind
        home.setdefault(kind, []).append(t)
        return t

    def item(rule: str, key: str, name: str, master: str, steps: list[dict], text: str, component: str, **extra) -> str:
        node = {"uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0", "history": "{$MIKROTIK.HISTORY.SLOW}",
                "description": text, "master_item": {"key": master}, "preprocessing": steps,
                "tags": [{"tag": "component", "value": component}], "trends": "{$MIKROTIK.TRENDS}"} | extra
        if rule == IF_RULE:
            node["tags"].append({"tag": "interface", "value": "{#IFNAME}"})
        (rules[rule]["item_prototypes"] if rule else x.tpl["items"]).append(node)
        return r(key)

    IF_RULE = "mikrotik.net.if.discovery"
    last1 = "{ITEM.LASTVALUE1}"
    uptime = r(UPTIME)

    # --- Host
    down, loss = standard("Unavailable by ICMP ping"), standard("High ICMP ping loss")
    alert("", f"No SNMP data for {m('SILENT.TIME')} although the router answers to ping",
          f"nodata({uptime},{m('SILENT.TIME')})=1 and min({r('icmpping')},5m)=1", "AVERAGE",
          "Nothing but the ping is watched any more: a port, a temperature or a full disk would go unseen. Look at /snmp print and at the firewall of the router, at the community of the host, and at the load of the router.",
          "Last uptime: {ITEM.LASTVALUE1}", depends=(down,))
    alert("", f"Packets to the router are lost again and again (>{m('ICMP.LOSS.HOUR')}% over 1h)",
          f"avg({r('icmppingloss')},1h)>{m('ICMP.LOSS.HOUR')} and count({r('icmppingloss')},1h)>=50", "WARNING",
          "Each cut is too short for the other alerts. Look at the cable and the port between the Zabbix server and the router, and at a loop or a storm on the network.",
          f"Loss now: {last1}", scope="performance", depends=(down, loss))
    loop = alert("", f"Router keeps restarting (>={m('RESTART.COUNT.MAX')} times in 24h)",
                 f'count({uptime},1d)>=2 and changecount({uptime},1d,"dec")>={m("RESTART.COUNT.MAX")}', "HIGH",
                 "Each restart cuts the whole network. Read /log print and look for an autosupout.rif file, then check the power adapter, the temperature, the watchdog and the last RouterOS update.",
                 f"Uptime: {last1}")
    hide("{HOST.NAME} has been restarted (uptime < 10m)", loop)
    alert("", "RouterOS version has changed", f"last({r(VERSION_KEY)},#1)<>last({r(VERSION_KEY)},#2)", "INFO",
          "Normal after an update that you started. Otherwise find out who did it, and compare with the behaviour of the router since then. Closes by itself within 1 hour.",
          f"Version: {last1}", scope="notice", manual_close=True)
    alert("", "Router has been replaced (new serial number)", f"last({r(SERIAL)},#1)<>last({r(SERIAL)},#2)", "INFO",
          "The address now answers from another device. Check that this is expected and that its configuration was restored. Closes by itself within 24 hours.",
          f"Serial number: {last1}", scope="notice", manual_close=True)

    # --- One more walk, slower than the fast one: its values are averages over the whole interval
    x.tpl["items"].append({
        "uuid": x.uid(f"item/{WATCH}"), "name": "MikroTik: Interface watch SNMP walk (errors, broadcast, state)", "type": "SNMP_AGENT",
        "snmp_oid": "walk[" + ",".join([f"{O_IFX}.{n}" for n in (6, 9, 10)] + [f"{O_IF}.{n}" for n in (7, 13, 14, 19, 20)] + [O_CPU]) + "]",
        "key": WATCH, "delay": m("INTERVAL.IFWATCH"), "history": "0", "value_type": "TEXT", "trends": "0",
        "description": "Counters of the added alerts. The fast walk reads the same ones every second, but its rates are whole numbers: one error per second is stored as 0.",
        "tags": [{"tag": "component", "value": "raw"}]})
    cpu = item("", CPU, "CPU: Average utilization of all cores", WATCH,
               [{"type": "SNMP_WALK_TO_JSON", "parameters": ["{#LOAD}", O_CPU, "0"]},
                {"type": "JSONPATH", "parameters": ["$..['{#LOAD}'].avg()"], "error_handler": "DISCARD_VALUE"}],
               "HOST-RESOURCES-MIB::hrProcessorLoad, average of the cores.", "cpu", value_type="FLOAT", units="%")
    busy = alert("", f"All CPU cores are saturated (>{m('CPU.UTIL.CRIT')}% for 15m)", f"avg({cpu},15m)>{m('CPU.UTIL.CRIT')} and count({cpu},15m)>=10", "HIGH",
                 "The router has no power left: slow network, lost packets, VPN and web page that stop answering. Look at /tool profile for the task, and at the connections for an attack or an infected device.",
                 f"Now: {last1}", scope="performance", recovery=f"avg({cpu},15m)<{m('CPU.UTIL.CRIT')}-10")
    hide("CPU core #{#SNMPINDEX}: High utilization (>{$MIKROTIK.CPU.UTIL.WARN}% for 5m)", busy)

    # --- Connections, addresses, IPsec
    ct = r(CT)
    full = alert("", f"Connection tracking table is almost full (>{m('CT.UTIL.CRIT')}%)", f"min({ct},5m)*100>{m('CT.UTIL.CRIT')}*{m('CT.MAX')}", "HIGH",
                 "Once it is full, the router refuses every new connection: the Internet looks down for everybody. Sort /ip firewall connection by source address to find the device, block it, then see whether the timeouts are too long.",
                 f"Connections: {last1}", scope="capacity")
    hide("High connection tracking table entries (>{$MIKROTIK.CT.WARN})", full)
    alert("", f"Connections are more than {m('CT.SURGE.RATIO')} times the usual number",
          f"trendcount({ct},{WEEK})>=24 and avg({ct},5m)>{m('CT.SURGE.MIN')} and avg({ct},5m)>{m('CT.SURGE.RATIO')}*trendavg({ct},{WEEK})", "WARNING",
          "Typical of a scan, an attack, an infected device, or a file sharing program. Sort /ip firewall connection by source address to find where they come from.",
          f"Connections: {last1}", scope="security", depends=(full,))
    leases = r(LEASES)
    alert("", "DHCP: Almost no free address left", f"{m('DHCP.LEASES.MAX')}>0 and min({leases},5m)*10>=9*{m('DHCP.LEASES.MAX')}", "AVERAGE",
          "More than 90% of the addresses are given. Soon a new device will get no network. Make the pool larger or the leases shorter, and look for unknown devices.",
          f"Leases: {last1}", scope="capacity")
    alert("", "DHCP: All leases have disappeared",
          f"trendcount({leases},1d:now/d)>0 and trendavg({leases},1d:now/d)>={m('DHCP.LEASES.USUAL.MIN')} and count({leases},10m)>0 and max({leases},10m)=0 and last({uptime})>15m", "AVERAGE",
          "The router had leases yesterday and has none now: DHCP server disabled, or its interface changed. Devices lose the network one after the other as their lease ends. See /ip dhcp-server print.",
          f"Leases: {last1}")
    ipsec = r(IPSEC)
    alert("", "IPsec: No tunnel is up any more",
          f'count({ipsec},1d,"ge","1")>=60 and count({ipsec},10m,"ge","1")=0 and last({uptime})>10m and count({uptime},5m)>0', "AVERAGE",
          "There was a tunnel within the last 24 hours. Look at /ip ipsec active-peers and at the log, then at the Internet access of both sides. Closes by itself after 24 hours if the tunnel was removed on purpose.",
          f"Tunnels: {last1}")

    # --- Interfaces
    name = "{#IFNAME}"
    wan, critical, tunnel = (m(n, name) for n in ("IF.WAN", "IF.CRITICAL", "IF.TUNNEL"))
    steps = {f"{O_IFX}.6": ("rx", "Received, 1 minute average", "bps"), f"{O_IFX}.10": ("tx", "Sent, 1 minute average", "bps"),
             f"{O_IF}.14": ("rx.errors", "Receive errors per second", ""), f"{O_IF}.20": ("tx.errors", "Send errors per second", ""),
             f"{O_IF}.13": ("rx.discards", "Received packets discarded per second", ""), f"{O_IF}.19": ("tx.discards", "Sent packets discarded per second", ""),
             f"{O_IFX}.9": ("broadcast", "Broadcast packets received per second", "")}
    w = {}
    for oid, (key, title, unit) in steps.items():
        extra = {"value_type": "FLOAT"} | ({"units": unit} if unit else {})
        times8 = [{"type": "MULTIPLIER", "parameters": ["8"]}] if unit else []
        w[key] = item(IF_RULE, f"{IF}.watch.{key}{I}", f"Interface {name}: {title}", WATCH, walk(f"{oid}.{{#SNMPINDEX}}", per_second(), *times8),
                      f"OID {oid}, read every {m('INTERVAL.IFWATCH')}.", "network", **extra)
    admin = item(IF_RULE, f"{IF}.admin{I}", f"Interface {name}: Administrative status", WATCH, walk(f"{O_IF}.7.{{#SNMPINDEX}}"),
                 "IF-MIB::ifAdminStatus: 2 when the interface is disabled in the configuration.", "network", valuemap={"name": "IF-MIB::ifOperStatus"})
    changes = item(IF_RULE, f"{IF}.status.changes{I}", f"Interface {name}: Operational status, changes only", FAST,
                   walk(f"{O_IF}.8.{{#SNMPINDEX}}", {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["5m"]}),
                   "Same value as the operational status, stored when it changes and every 5 minutes, so that the changes of a day are cheap to count.",
                   "network", valuemap={"name": "IF-MIB::ifOperStatus"})
    status, speed = r(f"{IF}.status{I}"), r(f"{IF}.speed{I}")

    def port(*args, **kw) -> dict:
        return alert(IF_RULE, f"Interface {name}: " + args[0], *args[1:], **kw)

    # min() of the state: 1 is up, anything else is not
    lasting = f"min({status},{m('IF.DOWN.TIME')})>1 and count({status},{m('IF.DOWN.TIME')})>=2 and last({admin})=1"
    # One missing reading must not close and open the alert again
    back = f"last({status})=1 or last({admin})<>1"
    wan_down = port("Internet access is down", f"{wan}=1 and {lasting}", "HIGH",
                    "The connection to the provider has been lost for {$MIKROTIK.IF.DOWN.TIME}. Look at the modem or the optical terminal and at its cable, then at the log of the router (user name refused, no answer), then call the provider. Disabling the interface closes the alert.",
                    f"State: {last1}", recovery=back)
    port_down = port("Important port is down", f"{critical}=1 and {wan}<>1 and {lasting}", "HIGH",
                     "This port is declared as important with {$MIKROTIK.IF.CRITICAL}. Look at the cable, the module and the power of the device at the other end. Disabling the interface closes the alert.",
                     f"State: {last1}", recovery=back)
    hide("Interface {#IFNAME}: Link down", wan_down, port_down)
    mute = f"max({w['rx']},{m('IF.MUTE.TIME')})=0 and count({w['rx']},{m('IF.MUTE.TIME')})>=5 and last({admin})=1"
    port("Internet access is up but receives nothing", f"{wan}=1 and {mute} and last({status})=1", "HIGH",
         "The link looks good, but not one byte came in for {$MIKROTIK.IF.MUTE.TIME}. Disable and enable the interface to open a new session, restart the modem, then call the provider.",
         f"Received: {last1}", depends=(wan_down,))
    port("Tunnel receives nothing", f"{tunnel}=1 and {wan}<>1 and {mute}", "AVERAGE",
         "A WireGuard interface always looks up, even with a dead peer. Look at the last handshake of the peer, at the Internet access and the address of the other site, and at persistent-keepalive.",
         f"Received: {last1}")
    unstable = port("Internet access is unstable", f"{wan}=1 and count({changes},1d)>=2 and changecount({changes},1d)>={m('WAN.CHANGES.MAX')}", "AVERAGE",
                    "The connection comes back each time, so each cut alone looks harmless. Write down the times from the log and give them to the provider; check the cable of the modem first.",
                    f"State: {last1}")
    port("Link keeps going down and up", f"{m('IFCONTROL', name)}=1 and count({changes},1h)>=2 and changecount({changes},1h)>={m('IF.CHANGES.MAX')}", "WARNING",
         "Loose or damaged cable, failing module, or a device that restarts again and again. Change the cable, then try another port. If this port is normally unstable, set {$MIKROTIK.IFCONTROL} to 0 for it.",
         f"State: {last1}", depends=(unstable,))
    port("Link is slower than before", f"{m('IF.SPEEDCONTROL', name)}=1 and last({speed})>0 and last({speed})<max({speed},7d) and last({speed},#1:now-15m)=last({speed}) and last({status})=1", "WARNING",
         "The port negotiated less than its best speed of the last 7 days, for example 100 Mb/s instead of 1 Gb/s: most often one damaged pair in the cable. A computer that sleeps does it too: then set {$MIKROTIK.IF.SPEEDCONTROL} to 0 for this port.",
         f"Speed: {last1}", scope="performance")
    band = m("IF.BANDWIDTH", name)
    port(f"Link is saturated (>{m('IF.UTIL.WARN', name)}% for 15m)",
         f"max(avg({w['rx']},15m),avg({w['tx']},15m))*100>{m('IF.UTIL.WARN', name)}*({band}+({band}=0)*last({speed})) and {band}+last({speed})>0 and count({w['rx']},15m)>=10", "WARNING",
         "Everything that crosses this link is slow. Use /tool torch to see who uses it: backup, download, infected device. If this is normal use, add a queue or a faster link.",
         "Received: {ITEM.LASTVALUE1}, sent: {ITEM.LASTVALUE2}", scope="performance")
    err, rx, tx = m("IF.ERRCONTROL", name), w["rx.errors"], w["tx.errors"]
    many = port(f"Many errors (>{m('IF.ERRORS.WARN', name)}/s for 5m)", f"{err}=1 and avg({rx},5m)+avg({tx},5m)>{m('IF.ERRORS.WARN', name)}", "AVERAGE",
                "Frames arrive damaged, so the traffic is slow and connections drop. Change the cable or the module, clean the optical connectors, then try another port.",
                "Received: {ITEM.LASTVALUE1}/s, sent: {ITEM.LASTVALUE2}/s", scope="performance", recovery=f"{err}<>1 or avg({rx},5m)+avg({tx},5m)<{m('IF.ERRORS.WARN', name)}/2")
    port(f"Errors come back all the time (>={m('IF.ERRORS.MINUTES', name)} minutes in 1h)", f'{err}=1 and count({rx},1h,"gt","0")+count({tx},1h,"gt","0")>={m("IF.ERRORS.MINUTES", name)}', "WARNING",
         "Few errors, but without end: a healthy cable has none. This is often the first sign of a cable, a connector or a module that is about to fail.",
         "Received: {ITEM.LASTVALUE1}/s, sent: {ITEM.LASTVALUE2}/s", scope="performance", depends=(many,))
    rxd, txd, limit = w["rx.discards"], w["tx.discards"], m("IF.DISCARDS.WARN", name)
    port(f"Packets are discarded (>{limit}/s for 10m)", f"{err}=1 and avg({rxd},10m)+avg({txd},10m)>{limit}", "WARNING",
         "The router throws good packets away because a queue is full: link too slow for the traffic, or router overloaded. Look at the traffic of this interface, at its queue and at the CPU.",
         "Received: {ITEM.LASTVALUE1}/s, sent: {ITEM.LASTVALUE2}/s", scope="performance", recovery=f"{err}<>1 or avg({rxd},10m)+avg({txd},10m)<{limit}/2")
    storm = m("IF.BROADCAST.CRIT", name)
    port(f"Broadcast storm (>{storm}/s for 3m)", f"min({w['broadcast']},3m)>{storm} and count({w['broadcast']},3m)>=2", "HIGH",
         "Almost always a loop: two ports of the same switch joined by a cable, or a switch without spanning tree. Everything on the network slows down, then stops. Unplug the last cable that was added, or the cables of this port one by one.",
         f"Broadcast: {last1}/s")

    # --- Storage and memory
    st = "mikrotik.storage.discovery"
    rules[st]["enabled_lifetime_type"] = "DISABLE_NEVER"
    util, used = r(f"mikrotik.storage.util{I}"), r(f"mikrotik.storage.used{I}")
    a, before, week = f"trendavg({util},1d:now/d)", f"trendavg({util},1d:now/d-1d)", f"trendavg({util},1d:now/d-6d)"
    counts = " and ".join(f"trendcount({util},1d:now/d{s})>0" for s in ("", "-1d", "-6d"))
    days = m("STORAGE.FORECAST.DAYS")
    alert(st, f"{{#STORAGE.DESCR}}: Will be full within {days} days", f"{counts} and last({util})>50 and last({util})+{days}*({a}-{week})/6>100 and last({util})+{days}*({a}-{before})>100", "WARNING",
          "Estimated from the growth of the last day and of the last week, both going the same way. On a disk, look for logs, backups and shared files; for the memory, something keeps growing: plan a restart, then an update of RouterOS.",
          f"Used now: {last1}", scope="capacity",
          depends=tuple(standard(f"{{#STORAGE.DESCR}}: {n}") for n in ("High utilization (>{$MIKROTIK.STORAGE.UTIL.WARN}%)", "Critical utilization (>{$MIKROTIK.STORAGE.UTIL.CRIT}%)")))
    alert(st, "{#STORAGE.DESCR}: Storage has disappeared", f"count({used},10m)=0 and count({used},1d)>0 and count({uptime},5m)>0 and last({uptime})>10m", "HIGH",
          "The router no longer sees this disk, so its shares, logs and backups are gone too: disk unplugged, dead, or without enough power. Look at /disk print. If you removed it on purpose, close the problem by hand; it also closes after 24 hours.",
          f"Used before: {last1}", manual_close=True)

    # --- Temperatures and sensors
    tr, temp = "mikrotik.health.temp.discovery", r(f"mikrotik.health.temp{I}")
    alert(tr, f"{{#GAUGE.NAME}}: Hotter than usual (>{m('TEMP.RISE')}°C above the last 7 days)", f"trendcount({temp},{WEEK})>=24 and avg({temp},30m)>trendavg({temp},{WEEK})+{m('TEMP.RISE')}", "WARNING",
          "The absolute limit is not reached, but something changed: air conditioning stopped, air inlet blocked, fan stopped, or a much higher load.",
          f"Now: {last1}", scope="performance", depends=tuple(standard(f"{{#GAUGE.NAME}}: {n}") for n in ("High temperature (>{$MIKROTIK.TEMP.WARN}°C)", "Critical temperature (>{$MIKROTIK.TEMP.CRIT}°C)")))
    ga, g = "mikrotik.health.gauge.discovery", r(f"mikrotik.health.gauge{I}")
    known, s = f"trendcount({g},{WEEK})>=24", "Sensor {#GAUGE.NAME}: "
    stop = alert(ga, s + "Fan has stopped", f"{known} and trendmin({g},{WEEK})>0 and max({g},5m)=0", "HIGH",
                 "This fan did not stop once in the last 7 days. The device will overheat: replace the fan, and open the cabinet in the meantime.", f"Speed: {last1}")
    slow = alert(ga, s + "Fan is slower than ever", f"{known} and trendmin({g},{WEEK})>0 and max({g},15m)<0.7*trendmin({g},{WEEK})", "WARNING",
                 "The speed is 30% below its lowest value of the last 7 days: dust or worn bearing. Clean it, and order a spare one.", f"Speed: {last1}", depends=(stop,))
    lost = alert(ga, s + "Voltage has disappeared", f"{known} and trendmin({g},{WEEK})>5 and max({g},5m)<1", "HIGH",
                 "This input was powered during the last 7 days and is not any more: dead power supply, unplugged cable, tripped breaker. The router runs on its other input, without any reserve.", f"Voltage: {last1}")
    volt = alert(ga, s + f"Voltage is unusual (>{m('VOLTAGE.DEVIATION')}% away from the last 7 days)", f"{known} and trendavg({g},{WEEK})>5 and (avg({g},10m)*100<(100-{m('VOLTAGE.DEVIATION')})*trendavg({g},{WEEK}) or avg({g},10m)*100>(100+{m('VOLTAGE.DEVIATION')})*trendmax({g},{WEEK}))", "AVERAGE",
                 "A power adapter that drops under load is about to fail, and causes restarts. Measure it, or try another one. After a change of adapter, the alert closes within some days.", f"Voltage: {last1}", depends=(lost,))
    state = alert(ga, s + "State has changed", f"{known} and min({g},#2)=max({g},#2) and last({g})<>round(trendavg({g},{WEEK}),0)", "HIGH",
                  "The value of this state (power supply, fan or board) is not its usual one of the last 7 days: most often, a power supply lost its input or failed. Look at /system health print. If the change is wanted, the alert closes after about 4 days.", f"State: {last1}", manual_close=True)
    by_unit = {"2": (stop, slow), "3": (lost, volt), "6": (state,)}
    rules[ga]["overrides"] = [{
        "name": f"Alerts for unit {unit} only", "step": str(n), "filter": {"conditions": [{"macro": "{#GAUGE.UNIT.ID}", "value": f"^{unit}$", "operator": "NOT_MATCHES_REGEX", "formulaid": "A"}]},
        "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": t["name"].split(": ")[1].split(" (")[0], "discover": "NO_DISCOVER"} for t in ts]}
        for n, (unit, ts) in enumerate(by_unit.items(), 1)]

    # --- PoE and modules
    poe = r(f"mikrotik.poe.status{I}")
    alert("mikrotik.poe.discovery", "PoE [{#POE.NAME}]: Power fault", f'count({poe},#2,"regexp","^(6|9|10|13|15)$")=2', "HIGH",
          "The port no longer powers its device (camera, access point): wrong voltage, controller error, or no power supply able to feed it. Look at /interface ethernet poe monitor and at the power adapter.", f"State: {last1}")
    op = "mikrotik.optical.discovery"
    rules[op]["enabled_lifetime_type"] = "DISABLE_NEVER"
    sfp = lambda k: r(f"{SFP}.{k}{I}")  # noqa: E731
    present = item(op, f"{SFP}.present{I}", "SFP [{#SFP.NAME}]: Module present", SYSTEM, walk(f"{O_SFP_PRESENT}.{{#SNMPINDEX}}", {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["1h"]}),
                   "MIKROTIK-MIB, module detected in the cage.", "sfp", valuemap={"name": "BoolValue"})
    p = "SFP [{#SFP.NAME}]: "
    alert(op, p + "Module has been removed or is dead", f'last({present})=0 and count({present},1d,"eq","1")>0', "AVERAGE",
          "The router no longer detects the module. Push it in again, then try it in another port. If it was removed on purpose, close the problem by hand; it also closes after 24 hours.", f"Present: {last1}", manual_close=True)
    hot = alert(op, p + f"Critical temperature (>{m('SFP.TEMP.CRIT')}°C)", f"min({sfp('temp')},5m)>{m('SFP.TEMP.CRIT')}", "HIGH",
                "Above the limit of most modules: the link will drop and the module will age fast. Copper 10G modules are the hottest: leave the next cage empty, add air, or use a DAC cable or fibre.", f"Now: {last1}", scope="performance")
    hide("SFP [{#SFP.NAME}]: High temperature (>{$MIKROTIK.SFP.TEMP.WARN}°C)", hot)
    los, low = standard(p + "RX Loss of Signal (LOS)"), standard(p + "Low RX optical power (<{$MIKROTIK.SFP.RX.LOW} dBm)")
    for k, word, text, deps in (("rxpower", "Received", "Dirty or bent fibre, or laser at the other end that is failing. Clean both connectors first.", (los, low)),
                                ("txpower", "Sent", "The laser of this module is wearing out. Order a spare one before the link goes down.", (los,))):
        k = sfp(k)
        alert(op, p + f"{word} light is fading (>{m('SFP.DROP')} dB below the last 7 days)", f"trendcount({k},{WEEK})>=24 and avg({k},30m)<trendavg({k},{WEEK})-{m('SFP.DROP')}", "WARNING",
              text + " The link still works, but the margin is melting.", f"Now: {last1}", scope="performance", depends=deps)
    alert(op, p + f"Received light is too strong (>{m('SFP.RX.HIGH')} dBm)", f"min({sfp('rxpower')},5m)>{m('SFP.RX.HIGH')}", "WARNING",
          "A long distance module on a short fibre can blind or damage the receiver. Add an attenuator, or use short distance modules.", f"Now: {last1}", scope="performance")
    v = sfp("voltage")
    alert(op, p + "Supply voltage is out of range (3.0 to 3.6 V)", f"min({v},10m)>0 and (max({v},10m)<3 or min({v},10m)>3.6)", "WARNING",
          "The module gets a wrong voltage from the router, or measures it badly. Try it in another port: if the problem follows the module, replace the module.", f"Now: {last1}")

    # --- Services
    pool = "mikrotik.ippool.discovery"
    none = alert(pool, "IP pool [{#POOL.NAME}]: No free address left", f"max({r('mikrotik.ippool.avail' + I)},5m)=0 and last({r('mikrotik.ippool.total' + I)})>0", "HIGH",
                 "New devices get no address, so no network. Make the pool larger or the leases shorter, and look for unknown devices in the leases.", f"Free: {last1}", scope="capacity")
    hide("IP pool [{#POOL.NAME}]: High utilization (>{$MIKROTIK.IPPOOL.UTIL.WARN}%)", none)
    nw, ns, nt = "mikrotik.netwatch.discovery", r(f"mikrotik.netwatch.status{I}"), r(f"mikrotik.netwatch.rtt{I}")
    n = "Netwatch [{#NW.NAME} / {#NW.HOST}]: "
    alert(nw, n + "Probe goes down again and again", f"count({ns},1h)>=2 and changecount({ns},1h)>={m('NETWATCH.CHANGES.MAX')}", "WARNING",
          "The host answers, then does not, several times within an hour: unstable link or overloaded host. If the probe is on the Internet, the access itself is unstable.", f"State: {last1}")
    alert(nw, n + f"Slow answers (>{m('NETWATCH.RTT.WARN')}s for 15m)", f"avg({nt},15m)>{m('NETWATCH.RTT.WARN')}", "WARNING",
          "The path to this host is overloaded or takes a detour. Look at the saturation of the Internet access first, then at the host.", f"Now: {last1}", scope="performance")
    vr = r(f"mikrotik.vrrp.state{I}")
    alert("mikrotik.vrrp.discovery", "VRRP [{#VRRP.NAME}]: Master changes again and again", f"count({vr},1h)>=2 and changecount({vr},1h)>={m('VRRP.CHANGES.MAX')}", "AVERAGE",
          "Both routers fight for the address, and each change cuts the connections. Look at the link between them, at equal priorities, and at packets filtered by a switch or a firewall.", f"State: {last1}")
    rsrp = r(f"mikrotik.lte.rsrp{I}")
    alert("mikrotik.lte.discovery", f"LTE [ifIndex {{#SNMPINDEX}}]: Signal is too weak (<{m('LTE.RSRP.LOW')} dBm for 15m)", f"max({rsrp},15m)<{m('LTE.RSRP.LOW')}", "WARNING",
          "The access will be slow and will drop. Move or turn the antenna, look for damaged antenna cables, or lock another band.", f"Now: {last1}", scope="performance")

    x.tpl["macros"] += [{"macro": "{$MIKROTIK." + n + "}", "value": v, "description": t} for n, v, t in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Tell it which ports matter: {$MIKROTIK.IF.WAN}, {$MIKROTIK.IF.CRITICAL} and {$MIKROTIK.IF.TUNNEL}, set to 1 with the interface name as context. PPPoE and LTE clients are already known as Internet access.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
