#!/usr/bin/env python3
"""Generate the "extended alerts" version of the NUT UPS template.

Starts from ../../zabbix-templates/nut/ (never modified) and adds alerts, plus the items they need.
Every threshold and window is a {$NUT.*} macro.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_nut_ups_zabbix_agent.yaml"]
VERSION = "7.0-1"
MASTER = 'vfs.file.contents["{$NUT.EXPORTER.FILE}"]'
DEV = "NUT [{#NUT.ID}]"
PSU = "NUT [{#NUT.ID}] PSU {#NUT.PSU}"
SRV = "NUT server [{#NUT.SERVER}]"

MACROS = [
    ("ONBATTERY.HEARTBEAT", "10s", "The on battery flag is stored when it changes, and at least once per this period. Keep it well below {$NUT.ONBATTERY.TIME.HIGH}."),
    ("ONBATTERY.TIME.HIGH", "1m", "High threshold for the time spent on battery. Must be shorter than the delay after which your hosts shut down: 10s to 20s if they stop after 30s, 5m if they ride through long outages. Device context allowed."),
    ("ONBATTERY.COUNT.MAX.WARN", "3", "Warning threshold for the number of power failures within 24h."),
    ("BATTERY.DRAIN.FACTOR", "3", "High threshold: how many times faster than the clock the announced runtime decreases on battery."),
    ("BATTERY.DRAIN.LEFT", "15m", "The fast drain is reported only when the runtime left at the observed pace is under this value."),
    ("BATTERY.RECHARGE.TIME", "24h", "Average threshold for the time spent on mains without reaching {$NUT.BATTERY.RECHARGE.MIN}."),
    ("BATTERY.RECHARGE.MIN", "90", "Charge (%) that a healthy battery must reach within {$NUT.BATTERY.RECHARGE.TIME}. Device context allowed."),
    ("BATTERY.VOLTAGE.PCT.MIN", "100", "Average threshold for the battery voltage on mains, in % of the nominal voltage. A lead-acid battery on charge stays near 108-115%. Device context allowed."),
    ("BATTERY.VOLTAGE.PCT.MAX", "125", "High threshold for the battery voltage on mains, in % of the nominal voltage. Device context allowed."),
    ("BATTERY.RUNTIME.LOSS.MAX", "30", "Warning threshold for the loss (%) of the average runtime of the previous day, compared with the 30 days that ended one month before."),
    ("BATTERY.TEMP.RISE.MAX", "10", "High threshold for the rise of the battery temperature (°C) within 1h."),
    ("BATTERY.AGE.MAX", "1460d", "Warning threshold for the age of the battery (4 years). Lead-acid batteries last 3 to 5 years. Device context allowed."),
    ("SELFTEST.NEVER.MATCHES", "^no test initiated", "Case-insensitive regular expression: a ups.test.result that matches means that no self-test was run. Use CHANGE_IF_NEEDED to turn the alert off."),
    ("SELFTEST.NEVER.TIME", "7d", "Warning threshold for the time without any self-test. Must be shorter than the history storage period (31d)."),
    ("UPSMON.MIN", "1", "Lowest number of upsmon clients that must be logged in to a UPS. 0 turns the alert off. Device context allowed."),
    ("AVR.TIME.MAX.WARN", "1h", "Warning threshold for the time during which the UPS corrects the voltage without interruption."),
    ("AVR.COUNT.MAX.WARN", "10", "Warning threshold for the number of voltage corrections within 24h."),
    ("INPUT.VOLTAGE.SPREAD.MAX", "10", "Warning threshold for the difference between the highest and the lowest input voltage within 1h, in % of the highest. Device context allowed."),
    ("INPUT.VOLTAGE.LOST", "30", "Input voltage (V) under which the source is considered lost."),
    ("OUTPUT.VOLTAGE.DEVIATION.MAX", "15", "High threshold for the deviation (%) of the output voltage from the nominal voltage. Device context allowed."),
    ("LOAD.DROP.MAX", "50", "Warning threshold for the drop (%) of the load, compared with the previous hour. Device context allowed."),
    ("LOAD.DROP.MIN", "10", "The drop of the load is reported only when the load was above this value (%)."),
    ("FROZEN.TIME", "2h", "Average threshold for the time during which no measurement of a UPS changes at all. Do not go under 2h."),
    ("SEEN.TIME", "7d", "A device or an input voltage is expected if it was seen within this period."),
    ("FLAP.COUNT.MAX", "3", "Average threshold for the number of losses of a device, a server or the exporter within 1h."),
    ("PSU.FAIL.MATCHES", "fail|ac lost|input lost|out.of.range|mismatch", "Case-insensitive regular expression: a power supply status that matches is reported as a failure."),
    ("SEL.EVENT.TIME", "1h", "How long the alert on a new hardware event stays open."),
]

JS_VARS = "var d = JSON.parse(value), v = d.vars || {};\nif (d.available !== 1) throw 'device not available';\n"
JS_STATUS = "var v = JSON.parse(value).vars || {}, s = ' ' + (v['ups.status'] || '') + ' ';\nif (v['ups.status'] === undefined) throw 'ups.status not available';\n"
JS_ON_BATTERY = JS_STATUS + "return s.indexOf(' OB ') >= 0 ? 1 : 0;"
JS_AVR = JS_STATUS + "return s.indexOf(' BOOST ') >= 0 ? 2 : s.indexOf(' TRIM ') >= 0 ? 1 : 0;"
# One value that changes as soon as one measurement changes. '-' when there are too few of them to judge.
JS_FINGERPRINT = JS_VARS + """var names = ['input.voltage', 'input.frequency', 'output.voltage', 'ups.load', 'ups.realpower', 'ups.power',
    'battery.voltage', 'battery.charge', 'battery.runtime', 'ups.temperature', 'battery.temperature'], out = [], n = 0;
names.forEach(function (k) {
    var x = v[k] === undefined ? '' : String(v[k]);
    out.push(x);
    if (x !== '') n++;
});
return n < 3 ? '-' : out.join(' ').substring(0, 255);"""
JS_OUTPUT = JS_VARS + """var out = parseFloat(v['output.voltage']), nom = parseFloat(v['output.voltage.nominal']) || parseFloat(v['input.voltage.nominal']);
if (isNaN(out) || !nom) throw 'no output or nominal voltage';
// Nothing is wrong with an output that is off: the device says so and has its own alert.
if ((' ' + (v['ups.status'] || '') + ' ').indexOf(' OFF ') >= 0) return 0;
return Math.round(1000 * (out - nom) / nom) / 10;"""
# The forced shutdown (FSD) has its own alert, and starts this timer in most installations.
JS_TIMER = JS_VARS + """var left = parseFloat(v['ups.timer.shutdown']);
if (isNaN(left)) throw 'no shutdown timer';
return left > 0 && (' ' + (v['ups.status'] || '') + ' ').indexOf(' FSD ') < 0 ? left : 0;"""
# battery.date is the date of the installation; battery.mfr.date is only a substitute.
JS_DATE = JS_VARS + """function parse(s) {
    var m = String(s || '').trim().match(/^(\\d{4})[-\\/.](\\d{1,2})[-\\/.](\\d{1,2})/), y, t;
    if (m) {
        y = +m[1];
        t = Date.UTC(y, m[2] - 1, +m[3]);
    } else {
        m = String(s || '').trim().match(/^(\\d{1,2})[-\\/.](\\d{1,2})[-\\/.](\\d{4}|\\d{2})$/);
        if (!m) return 0;
        y = +m[3] < 100 ? 2000 + +m[3] : +m[3];
        t = Date.UTC(y, m[1] - 1, +m[2]);
    }
    // Many devices ship with a dummy date, often in 2001.
    return y < 2010 || isNaN(t) || t > Date.now() ? 0 : Math.floor(t / 1000);
}
return parse(v['battery.date']) || parse(v['battery.mfr.date']);"""
JS_UPTIME = "var e = JSON.parse(value);\nreturn Math.floor(e.seq * e.interval / 10) * 10;"

VALUEMAPS = {"NUT voltage regulation": ["None", "Reducing (TRIM)", "Raising (BOOST)"], "NUT on battery": ["No", "Yes"]}


def js(code: str) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code], "error_handler": "DISCARD_VALUE"}


def path(p: str) -> dict:
    return {"type": "JSONPATH", "parameters": [p], "error_handler": "DISCARD_VALUE"}


def heartbeat(macro: str = "HEARTBEAT") -> dict:
    return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$NUT." + macro + "}"]}


def m(name: str) -> str:
    """Macro that accepts the device as context."""
    return "{$NUT." + name + ':"{#NUT.ID}"}'


def build(filename: str) -> dict:
    x = extend.Extended(ROOT.name, filename)
    rules = {r["key"]: r for r in x.tpl["discovery_rules"]}
    dev, srv, psu = rules["nut.device.discovery"], rules["nut.server.discovery"], rules["nut.exp.psu.discovery"]
    existing = {t["name"]: t for r in (dev, srv, psu) for t in r.get("trigger_prototypes", []) +
                [t for i in r["item_prototypes"] for t in i.get("trigger_prototypes", [])]}

    def item(key, name, description, component, *steps, master, unit="", kind="", valuemap="", device=True, history=""):
        i = {"uuid": x.uid(f"item/{key}"), "name": name, "type": "DEPENDENT", "key": key, "delay": "0"}
        if history:
            i["history"] = history
        if kind == "CHAR" or valuemap:
            i["trends"] = "0"
        if kind:
            i["value_type"] = kind
        if unit:
            i["units"] = unit
        i["description"] = description
        if valuemap:
            i["valuemap"] = {"name": valuemap}
        i |= {"preprocessing": list(steps), "master_item": {"key": master}, "tags": [{"tag": "component", "value": component}]}
        if device:
            i["tags"].append({"tag": "nut-device", "value": "{#NUT.ID}"})
        return i

    def d(key: str) -> str:
        return x.ref(f'nut.{key}["{{#NUT.ID}}"]')

    def p(key: str) -> str:
        return x.ref(f'nut.exp.psu.{key}["{{#NUT.ID}}","{{#NUT.PSU}}"]')

    def flag(name: str) -> str:
        return f'find({d("ups.status")},,"regexp","(^| ){name}( |$)")'

    silent = (x.trigger_named("NUT: Exporter is not updating its data"), x.trigger_named("NUT: No data from the exporter file"))
    lost = existing[f"{DEV}: Communication with the device lost"]
    bad_range = existing[f"{DEV}: Input voltage is out of range"]
    bad_absolute = existing[f"{DEV}: Input voltage is out of the acceptable range"]

    def device(name, expression, priority, description, *, depends=(), **kw):
        t = x.trigger(f"{DEV}: {name}", expression, priority, description, depends=(*depends, lost, *silent), **kw)
        dev["trigger_prototypes"].append(t)
        return t

    # --- items of a device. Overrides keep them away from devices that do not publish the variable.
    get = 'nut.device.get["{#NUT.ID}"]'

    def device_item(key, name, needs, description, component, *steps, only_ups=False, **kw):
        dev["item_prototypes"].append(item(f'nut.{key}["{{#NUT.ID}}"]', f"{DEV}: {name}", description, component, *steps, master=get, **kw))
        skip("ITEM", name, f"Without the variables of: {name}", "{#NUT.VARS}", needs, "NOT_MATCHES_REGEX")
        if only_ups:
            skip("ITEM", name, f"Not a UPS: {name}", "{#NUT.TYPE}", "^ups$", "NOT_MATCHES_REGEX")

    def skip(kind, name, title, macro, value, operator=None):
        escaped = "".join("\\" + c if c in "()[].|" else c for c in name)
        condition = {"macro": macro, "value": value} | ({"operator": operator} if operator else {}) | {"formulaid": "A"}
        dev["overrides"].append({
            "name": title, "step": str(len(dev["overrides"]) + 1), "filter": {"conditions": [condition]},
            "operations": [{"operationobject": f"{kind}_PROTOTYPE", "operator": "REGEXP", "value": rf"^NUT \[.+\]: {escaped}$", "discover": "NO_DISCOVER"}]})

    status = r"\|ups\.status\|"
    device_item("ups.on_battery", "On battery", status, "1 while ups.status contains OB. Stored every {$NUT.ONBATTERY.HEARTBEAT}, so that short delays can be measured.",
                "power", js(JS_ON_BATTERY), heartbeat("ONBATTERY.HEARTBEAT"), only_ups=True, valuemap="NUT on battery")
    device_item("ups.avr", "Voltage regulation", status, "Correction of the input voltage by the UPS, decoded from ups.status: 0 - none, 1 - TRIM, 2 - BOOST.",
                "power", js(JS_AVR), heartbeat(), only_ups=True, valuemap="NUT voltage regulation")
    device_item("device.fingerprint", "Measurements in one line", status,
                "Input, output, load, battery and temperature values, in one line that changes as soon as one of them does. \"-\" when the device publishes fewer than 3 of them.",
                "raw", js(JS_FINGERPRINT), heartbeat(), only_ups=True, kind="CHAR", history="7d")
    device_item("ups.timer.shutdown", "Shutdown timer", r"\|ups\.timer\.shutdown\|", "NUT variable ups.timer.shutdown. Time before the output is cut; 0 when nothing is planned, or during a forced shutdown (FSD), which has its own alert.",
                "power", js(JS_TIMER), heartbeat(), unit="s", kind="FLOAT")
    device_item("battery.date.unix", "Battery date (decoded)", r"\|battery\.(mfr\.)?date\|", "battery.date, or battery.mfr.date, as a date. 0 when it is missing, not readable or earlier than 2010 (dummy date).",
                "inventory", js(JS_DATE), heartbeat("HEARTBEAT.INVENTORY"), unit="unixtime")
    device_item("output.voltage.deviation", "Output voltage deviation", r"\|output\.voltage\|", "Difference between output.voltage and output.voltage.nominal, or input.voltage.nominal when the device does not publish the former. 0 while the output is off.",
                "power", js(JS_OUTPUT), heartbeat(), unit="%", kind="FLOAT")
    # The nominal voltage may come from either variable.
    skip("ITEM", "Output voltage deviation", "Without a nominal voltage: Output voltage deviation", "{#NUT.VARS}", r"\|(output|input)\.voltage\.nominal\|", "NOT_MATCHES_REGEX")
    device_item("upsd.clients", "Logged in upsmon clients", r"\|upsd\.clients\|", "Number of clients (upsmon) logged in to this device, asked to upsd by the exporter of this folder (1.1.0 or later). The item is not created with the exporter of the standard version.",
                "health", path("$.vars['upsd.clients']"), heartbeat(), only_ups=True)

    battery, source = d("ups.on_battery"), d("ups.power_source")
    runtime, load, volts, iv = d("battery.runtime"), d("ups.load"), d("battery.voltage"), d("input.voltage")
    nominal = d("battery.voltage.nominal")

    # --- power failure
    device("On battery for more than {$NUT.ONBATTERY.TIME.HIGH}", f"min({battery},{m('ONBATTERY.TIME.HIGH')})=1", "HIGH",
           "This is not a flicker: the mains is still off and the battery is draining. Check the breaker, the outlet and the neighbourhood, and stop what is not needed. Hosts shut down when the battery is low, or after the delay of your upssched configuration. The alert closes after {$NUT.ONBATTERY.RECOVERY.TIME} back on mains.",
           opdata="On battery: {ITEM.LASTVALUE1}", recovery=f"max({battery},{{$NUT.ONBATTERY.RECOVERY.TIME}})=0")
    device("Power failures are frequent (>={$NUT.ONBATTERY.COUNT.MAX.WARN} in 24h)", f'changecount({battery},1d,"inc")>={{$NUT.ONBATTERY.COUNT.MAX.WARN}}', "WARNING",
           "The mains is unstable, or the UPS switches to battery for nothing: loose plug, overloaded circuit, transfer limits that are too narrow (input.transfer.low and .high, input.sensitivity). Each switch wears the battery. Closes when the failures are older than 24h.",
           opdata="On battery: {ITEM.LASTVALUE1}")
    device("Battery drains much faster than announced",
           f"min({battery},4m)=1 and max({runtime},3m)-last({runtime})>180*{{$NUT.BATTERY.DRAIN.FACTOR}} and last({runtime})*180<(max({runtime},3m)-last({runtime}))*{{$NUT.BATTERY.DRAIN.LEFT}}", "HIGH",
           "The announced runtime falls several times faster than the clock: the battery is worn, and the UPS may cut the power long before the announced time. Shut the hosts down now. Then replace the battery and run a runtime calibration.",
           opdata="On battery: {ITEM.LASTVALUE1}, announced runtime: {ITEM.LASTVALUE2}", recovery=f"last({battery})=0")
    device("Output will be cut soon (shutdown timer is running)", f"last({d('ups.timer.shutdown')})>0", "HIGH",
           "The UPS received the order to cut its output and counts down: everything still connected will lose power. Make sure that the hosts are shutting down. If nobody asked for it, find who sent the command (upscmd, upsmon, killpower) and cancel it with the command 'shutdown.stop' if the UPS has it.",
           opdata="Time left: {ITEM.LASTVALUE1}")

    # --- battery
    device("Battery does not recharge (<{$NUT.BATTERY.RECHARGE.MIN}% after {$NUT.BATTERY.RECHARGE.TIME} on mains)",
           f"max({d('battery.charge')},{{$NUT.BATTERY.RECHARGE.TIME}})<{m('BATTERY.RECHARGE.MIN')} and count({d('battery.charge')},1h:now-{{$NUT.BATTERY.RECHARGE.TIME}})>0 and max({battery},{{$NUT.BATTERY.RECHARGE.TIME}})=0", "AVERAGE",
           "The UPS has been on mains long enough to charge its battery and has not done it: the next power failure will be short. The battery or the charger is failing. Replace the battery first; if nothing changes, the UPS needs repair.",
           opdata="Charge: {ITEM.LASTVALUE1}")
    device("Battery voltage is too low on mains", f"max({volts},1h)*100<last({nominal})*{m('BATTERY.VOLTAGE.PCT.MIN')} and max({volts},1h)*2>last({nominal}) and max({battery},1h)=0", "AVERAGE",
           "A battery on charge must be above its nominal voltage. A lower value means a dead cell or a charger that no longer works, even if the UPS still announces a full charge. Run a self-test when an outage does no harm, then replace the battery.",
           opdata="Voltage: {ITEM.LASTVALUE1}, nominal: {ITEM.LASTVALUE2}")
    device("Battery is overcharged", f"min({volts},1h)*100>last({nominal})*{m('BATTERY.VOLTAGE.PCT.MAX')} and min({volts},1h)*10<last({nominal})*16 and max({battery},1h)=0", "HIGH",
           "The voltage is far above what a battery on charge needs: it heats up, swells and can leak or catch fire. Look at the UPS now, unplug it if it is hot, smells or bulges, and have the charger checked. If your UPS announces a wrong nominal voltage, raise {$NUT.BATTERY.VOLTAGE.PCT.MAX} for this device.",
           opdata="Voltage: {ITEM.LASTVALUE1}, nominal: {ITEM.LASTVALUE2}")
    past = f"{runtime},30d:now/d-30d"
    device("Runtime has dropped by more than {$NUT.BATTERY.RUNTIME.LOSS.MAX}% in a month",
           f"last({runtime})>0 and trendcount({past})>240 and trendavg({runtime},1d:now/d)*100<trendavg({past})*(100-{{$NUT.BATTERY.RUNTIME.LOSS.MAX}})", "WARNING",
           "The UPS holds for a much shorter time than one or two months ago. If the load did not grow, the battery is wearing out: plan its replacement before the runtime becomes too short to shut the hosts down.",
           opdata="Runtime: {ITEM.LASTVALUE1}", scope="notice")
    device("Battery temperature rises quickly", f"last({d('battery.temperature')})-min({d('battery.temperature')},1h)>{{$NUT.BATTERY.TEMP.RISE.MAX}}", "HIGH",
           "A battery that heats up fast may be short-circuited or overcharged, and can catch fire. Look at the UPS now. During a discharge or just after it, a few degrees are normal.",
           opdata="Temperature: {ITEM.LASTVALUE1}", depends=(existing[f"{DEV}: Battery temperature is high (critical)"],))
    date = d("battery.date.unix")
    device("Battery is older than {$NUT.BATTERY.AGE.MAX}", f"last({date})>0 and now()-last({date})>{m('BATTERY.AGE.MAX')}", "WARNING",
           "The battery reaches the end of its life. Replace it before it fails, then store the new date in the UPS ('upsrw -s battery.date=...') if it allows it. If the date was never updated after a replacement, raise the macro for this device.",
           opdata="Battery date: {ITEM.LASTVALUE1}", scope="notice")
    test = d("ups.test.result")
    never = '"iregexp","{$NUT.SELFTEST.NEVER.MATCHES}"'
    device("Battery was never tested", f"find({test},,{never})=1 and find({test},1h:now-{{$NUT.SELFTEST.NEVER.TIME}},{never})=1", "WARNING",
           "No self-test has been run since the UPS was started, so nobody knows if the battery still holds. Run one at a time when a failure does no harm ('upscmd UPS test.battery.start.quick'), then schedule it. If the UPS never keeps the result, set {$NUT.SELFTEST.NEVER.MATCHES} to CHANGE_IF_NEEDED.",
           opdata="Result: {ITEM.LASTVALUE1}", scope="notice")

    # --- who shuts the hosts down?
    device("No upsmon client is logged in, nothing will shut the hosts down", f"max({d('upsd.clients')},{{$NUT.TIME.PERIOD}})<{m('UPSMON.MIN')}", "HIGH",
           "upsd answers but no upsmon is connected to this UPS: at the end of the battery, the hosts will lose power without a clean shutdown. Check 'systemctl status nut-monitor' and its log on every host fed by the UPS, and the password in upsmon.conf. If nothing must be shut down, set {$NUT.UPSMON.MIN} to 0 for this device.",
           opdata="Clients: {ITEM.LASTVALUE1}")

    # --- mains and output
    long_avr = device("Voltage has been corrected without interruption for {$NUT.AVR.TIME.MAX.WARN}", f"min({d('ups.avr')},{{$NUT.AVR.TIME.MAX.WARN}})>0", "WARNING",
                      "The mains is permanently too low (BOOST) or too high (TRIM). The UPS copes, but heats up, and may switch to battery if it gets worse. Measure the outlet, move big loads to another circuit, and call the electricity company if the whole building is concerned.",
                      opdata="Regulation: {ITEM.LASTVALUE1}", scope="notice", depends=(bad_range, bad_absolute))
    device("Voltage is corrected again and again (>={$NUT.AVR.COUNT.MAX.WARN} times in 24h)", f'changecount({d("ups.avr")},1d,"inc")>={{$NUT.AVR.COUNT.MAX.WARN}} and min({d("ups.avr")},{{$NUT.AVR.TIME.MAX.WARN}})=0', "WARNING",
           "The mains often leaves the normal range and the UPS corrects it each time. Look for a big load that starts and stops on the same circuit (air conditioner, heater, compressor) or for a loose connection, which can start a fire. Closes when the corrections are older than 24h.",
           opdata="Regulation: {ITEM.LASTVALUE1}", scope="notice", depends=(long_avr,))
    device("Input voltage is unstable (more than {$NUT.INPUT.VOLTAGE.SPREAD.MAX}% within 1h)",
           f"(max({iv},1h)-min({iv},1h))*100>max({iv},1h)*{m('INPUT.VOLTAGE.SPREAD.MAX')} and min({iv},1h)>{{$NUT.INPUT.VOLTAGE.LOST}} and max({battery},1h)=0", "WARNING",
           "The mains moves a lot although it never fails: big load on the same circuit, undersized cable or loose connection, which can start a fire. Compare the graph with what starts at these times, and have the outlet checked.",
           opdata="Voltage: {ITEM.LASTVALUE1}", scope="notice", depends=(bad_range, bad_absolute))
    device("Input is dead although the device says that it is online", f"max({iv},2m)<{{$NUT.INPUT.VOLTAGE.LOST}} and max({iv},{{$NUT.SEEN.TIME}})>={{$NUT.INPUT.VOLTAGE.LOST}} and {flag('OL')}=1", "HIGH",
           "The input voltage has fallen to zero and the status did not change, which happens with power supply units and simple drivers. For a power supply unit, the server now runs on the other one: check the cable, the outlet, the breaker or the UPS that feeds this input.",
           opdata="Voltage: {ITEM.LASTVALUE1}")
    deviation = d("output.voltage.deviation")
    limit = m("OUTPUT.VOLTAGE.DEVIATION.MAX")
    device("Output voltage is wrong", f"min({deviation},{{$NUT.TIME.PERIOD}})>{limit} or max({deviation},{{$NUT.TIME.PERIOD}})<-{limit}", "HIGH",
           "What the UPS delivers is far from its nominal voltage: the connected equipment can stop or be damaged. Move it to another source, then have the UPS repaired. If the UPS announces a wrong nominal voltage, raise {$NUT.OUTPUT.VOLTAGE.DEVIATION.MAX} for this device.",
           opdata="Deviation: {ITEM.LASTVALUE1}")
    device("Load has suddenly dropped by more than {$NUT.LOAD.DROP.MAX}%",
           f"count({load},1h:now-10m)>0 and max({load},{{$NUT.TIME.PERIOD}})*100<avg({load},1h:now-10m)*(100-{m('LOAD.DROP.MAX')}) and avg({load},1h:now-10m)>{{$NUT.LOAD.DROP.MIN}} and max({battery},1h)=0", "WARNING",
           "Something that the UPS feeds has stopped: a server that went down, a power supply or a cable. Check the connected equipment. Closes by itself about one hour later, or when the load comes back.",
           opdata="Load: {ITEM.LASTVALUE1}", scope="notice", manual_close=True)

    # --- can the data be trusted?
    device("Status is unknown", f"max({source},{{$NUT.TIME.PERIOD}})=0", "AVERAGE",
           "The driver answers but tells neither mains nor battery (empty status, or WAIT), so a power failure would not be seen. Restart the driver and read its log ('journalctl -u nut-driver@NAME'), and check that this model is supported by the driver.",
           opdata="Power source: {ITEM.LASTVALUE1}")
    skip("TRIGGER", "Status is unknown", "Power supply unit: Status is unknown", "{#NUT.TYPE}", "^psu$")
    prints = d("device.fingerprint")
    device("Measurements are frozen", f'changecount({prints},{{$NUT.FROZEN.TIME}})=0 and count({prints},{{$NUT.FROZEN.TIME}})>=60 and count({prints},1h:now-{{$NUT.FROZEN.TIME}})>0 and find({prints},,"regexp","^-$")=0', "AVERAGE",
           "Voltage, load and battery values have not moved at all, which does not happen on a real UPS: the driver repeats old values and would not see a power failure. Restart the driver ('systemctl restart nut-driver@NAME'), unplug and plug the USB cable again, and update NUT if it comes back.",
           opdata="Values: {ITEM.LASTVALUE1}")
    connected = d("device.server_connected")
    device("Communication is lost again and again (>={$NUT.FLAP.COUNT.MAX} times in 1h)", f'changecount({d("device.available")},1h,"dec")-changecount({connected},1h,"dec")>={{$NUT.FLAP.COUNT.MAX}}', "AVERAGE",
           "The driver loses the device and finds it again, or keeps restarting: a power failure can be missed. Read 'journalctl -u nut-driver@NAME' and 'journalctl -k', change the USB or serial cable, use another port without a hub, and raise 'pollinterval' or 'maxretry' in ups.conf.",
           opdata="Available: {ITEM.LASTVALUE1}")
    # One loss at a time is reported by the standard alert; this one must not hide while the device is lost.
    dev["trigger_prototypes"][-1]["dependencies"] = [extend.dependency(t) for t in silent]

    # --- servers seen by an IPMI driver
    entries, last_event = d("experimental.sel.entries"), d("experimental.sel.last.1")
    event = device("New hardware event in the system event log", f"last({entries})-min({entries},{{$NUT.SEL.EVENT.TIME}})>0", "WARNING",
                   "The management controller of the server recorded an event: memory error, PCIe error, watchdog reset, power supply, open chassis. Read the whole log with 'ipmitool sel elist'.",
                   opdata="Entries: {ITEM.LASTVALUE1}", scope="notice", manual_close=True)
    event_name = {}
    for k, v in event.items():
        event_name[k] = v
        if k == "name":
            event_name["event_name"] = f"{v}: {{?last(//{last_event.split('/', 2)[2]})}}"
    dev["trigger_prototypes"][-1] = event_name
    device("Server is powered off", f'find({d("experimental.chassis.power")},,"iregexp","^off$")=1', "AVERAGE",
           "The management controller answers but the server is off. If nobody stopped it, look for a power failure or a protection stop in 'ipmitool sel elist', then start it. Some servers are set to stay off after a power failure (power restore policy).",
           opdata="Power: {ITEM.LASTVALUE1}")

    def supply(name, expression, description, opdata):
        t = x.trigger(f"{PSU}: {name}", expression, "HIGH", description, opdata=opdata, depends=silent)
        psu.setdefault("trigger_prototypes", []).append(t)

    failed = f'find({p("status")},,"iregexp","{{$NUT.PSU.FAIL.MATCHES}}")'
    critical = f'find({p("state")},,"iregexp","^(cr|nr)$")=0'
    supply("Power supply reports a failure or a lost input", f"{failed}=1 and {critical}",
           "The server runs on its other power supply: another failure stops it. \"AC lost\" means the cable, the outlet, the breaker or the UPS that feeds it; other texts mean the power supply itself. Fix it before you touch the other one.",
           "Status: {ITEM.LASTVALUE1}")
    supply("No input voltage", f"max({p('voltage')},2m)<{{$NUT.INPUT.VOLTAGE.LOST}} and max({p('voltage')},{{$NUT.SEEN.TIME}})>={{$NUT.INPUT.VOLTAGE.LOST}} and {failed}=0 and {critical}",
           "This power supply no longer receives anything, so the server runs on the other one: another failure stops it. Check the cable, the outlet, the breaker or the UPS that feeds it.",
           "Voltage: {ITEM.LASTVALUE1}")

    # --- NUT server and exporter
    def server(name, expression, priority, description, opdata, depends=silent):
        srv["trigger_prototypes"].append(x.trigger(f"{SRV}: {name}", expression, priority, description, opdata=opdata, depends=depends))

    online, devices = x.ref('nut.server.connected["{#NUT.SERVER}"]'), x.ref('nut.server.devices["{#NUT.SERVER}"]')
    server("Connection is lost again and again (>={$NUT.FLAP.COUNT.MAX} times in 1h)", f'changecount({online},1h,"dec")>={{$NUT.FLAP.COUNT.MAX}}', "AVERAGE",
           "upsd stops and starts again, or the network to it is unstable: the shutdown of the hosts depends on it. Read 'journalctl -u nut-server' (often an error in ups.conf or upsd.users) and check the network.",
           "Connected: {ITEM.LASTVALUE1}")
    server("A device is no longer served", f"max({devices},3m)<max({devices},{{$NUT.SEEN.TIME}}) and min({online},3m)=1", "HIGH",
           "upsd answers but lists fewer devices than before, so a UPS is no longer watched and its own alerts stay silent. Compare 'upsc -l' with ups.conf. If a device was removed on purpose, the alert closes after {$NUT.SEEN.TIME}, or lower this macro for a while.",
           "Devices: {ITEM.LASTVALUE1}")
    x.tpl["items"].append(item("nut.exporter.uptime", "NUT: Exporter running time", "Time since the start of zabbix-nut-exporter, rounded to 10s.", "health",
                               path("$.exporter"), js(JS_UPTIME), {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$NUT.HEARTBEAT}"]},
                               master=MASTER, unit="uptime", device=False) | {"triggers": [x.trigger(
                                   "NUT: Exporter keeps restarting (>={$NUT.FLAP.COUNT.MAX} times in 1h)", f'changecount({x.ref("nut.exporter.uptime")},1h,"dec")>={{$NUT.FLAP.COUNT.MAX}}', "AVERAGE",
                                   "zabbix-nut-exporter stops and systemd starts it again: UPS data has holes and an alert can be missed. Read 'journalctl -u zabbix-nut-exporter' and its settings in /etc/zabbix-nut-exporter.conf.",
                                   opdata="Running for: {ITEM.LASTVALUE1}", depends=silent)]})

    x.tpl["valuemaps"] += [{"uuid": x.uid(f"valuemap/{n}"), "name": n, "mappings": [{"value": str(i), "newvalue": v} for i, v in enumerate(values)]}
                           for n, values in VALUEMAPS.items()]
    x.tpl["macros"] += [{"macro": "{$NUT." + n + "}", "value": v, "description": t} for n, v, t in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Added alerts: long or frequent power failures, battery that drains too fast, does not recharge, is worn, too old or never tested, no upsmon client, output about to be cut, voltage corrected or unstable, wrong output, load that drops, frozen data, unstable driver, server or exporter, missing device, power supply without input, hardware events.\n"
        "Set {$NUT.ONBATTERY.TIME.HIGH} below the delay after which your hosts shut down. The alert on upsmon needs the exporter of this version (files/, 1.1.0); the others work with the one of the standard version.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
