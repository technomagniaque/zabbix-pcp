#!/usr/bin/env python3
"""Generate the "extended alerts" version of the Linux hardware and AMD GPU template.

Starts from ../../zabbix-templates/linux-hw-gpu/ (never modified) and adds alerts, plus the items they need.
Every threshold is a {$LHW.*} macro. A computer that is switched off or asleep raises nothing, unless {$LHW.ALWAYS.ON} is 1.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_linux_hw_gpu_zabbix_agent.yaml"]
VERSION = "7.0-1"
MASTER = 'vfs.file.contents["{$LHW.EXPORTER.FILE}"]'
EXISTS = 'vfs.file.exists["{$LHW.EXPORTER.FILE}"]'
C = "Linux hardware exporter"
GPU, NVME, NIC, RDMA = "GPU [{#LHW.GPU}]", "NVMe [{#LHW.NVME}] ({#LHW.NVME.MODEL})", "NIC [{#LHW.NIC}]", "RDMA port [{#LHW.RDMA}]"
PAST = "30d:now/d"

MACROS = [
    ("ALWAYS.ON", "0", "0 - computer that is switched off or sleeps: its silence raises nothing. 1 - server: its silence raises a High alert."),
    ("SILENT.TIME", "5m", "Time without any answer of the agent before the alert, when {$LHW.ALWAYS.ON} is 1."),
    ("COLLECTOR.TIME", "2m", "Time without data from the collector while the agent answers. At least 4 times {$LHW.INTERVAL.SLOW}."),
    ("RESTARTS.MAX", "5", "Average threshold for the number of collector restarts within 1h. Each start of the computer counts for one."),
    ("POLL.MAX.WARN", "500", "Warning threshold (ms) for the average time that one reading of the sensors takes."),
    ("CPU.FREQ.PCT.MIN", "50", "Warning threshold: highest frequency of any core within 30m, in % of the highest one of the last 30 days."),
    ("SEEN.TIME", "7d", "A graphics card or an RDMA device is expected if it was seen within this period."),
    ("GPU.MEM.MAX.WARN", "95", "Warning threshold (°C) for the temperature of the video memory. Card context allowed."),
    ("GPU.MEM.MAX.CRIT", "105", "High threshold (°C) for the temperature of the video memory. Card context allowed."),
    ("GPU.EDGE.MAX.CRIT", "95", "High threshold (°C) for the edge temperature of cards without a hot spot (junction) sensor. Card context allowed."),
    ("GPU.HOTSPOT.GAP.MAX", "40", "Warning threshold (°C) for the difference between the hot spot and the edge of the chip. Card context allowed."),
    ("GPU.FAN.EDGE.MIN", "70", "Edge temperature (°C) above which the fan must turn. Many cards stop it on purpose below 50-60 °C. Card context allowed."),
    ("GPU.BUSY.MIN", "90", "The clock of the card is judged only when it is busier than this (%)."),
    ("GPU.CLOCK.PCT.MIN", "40", "Warning threshold: clock of a busy card, in % of its highest clock. Card context allowed."),
    ("GPU.VRAM.PCT.MAX", "95", "Warning threshold (%) for the use of the video memory. Card context allowed."),
    ("GPU.GTT.PCT.MAX", "90", "Average threshold (%) for the use of the system memory lent to the card, when the video memory is full too."),
    ("GPU.RESETS.MAX", "3", "High threshold for the number of driver resets within 24h."),
    ("GPU.ECC.CE.MAX", "10", "Warning threshold for the number of corrected memory errors of a card within 1h."),
    ("NIC.REMOVABLE.MATCHES", "^(enx|usb|wwx|enp.*u[0-9])", "Interfaces that come and go (USB, docks, phones): no alert when they disappear or lose their link."),
    ("NIC.LINK.CHANGES.MAX", "6", "Warning threshold for the number of times a link goes down or up within 1h. Interface context allowed."),
    ("NIC.ERRORS.MAX", "0.1", "Warning threshold for the frames in error per second, received and sent, over 10m. Interface context allowed."),
    ("NIC.DROPS.MAX", "1", "Warning threshold for the frames per second dropped before being sent, over 10m. Interface context allowed."),
    ("RDMA.DROPS.MAX", "3", "Warning threshold for the number of times an RDMA port leaves the active state within 1h."),
    ("RDMA.ERRORS.MAX", "10", "Warning threshold for the link errors of an RDMA port within 1h. Port context allowed."),
]
VALUEMAPS = {
    "LHW presence": [("0", "Missing"), ("1", "Present")],
    "LHW interface state": [("-1", "Gone"), ("0", "Down"), ("1", "Up")],
    "LHW yes no": [("0", "No"), ("1", "Yes")],
}
TAGS = {"rdma": "rdma-port"}
COLLECTOR_ALERTS = (f"{C}: No data from collector", f"{C}: Output file is stale", f"{C}: Collector sequence stalled")


def m(name: str, macro: str) -> str:
    """Macro that accepts the discovered object as context."""
    return "{$LHW." + name + ':"{#LHW.' + macro + '}"}'


def build(filename: str) -> dict:
    x = extend.Extended(ROOT.name, filename)
    r = x.ref
    rules = {i["key"]: i for i in x.tpl["discovery_rules"]}
    gpu, nvme, nic, rdma = (rules[f"lhw.{k}.discovery"] for k in ("gpu", "nvme", "nic", "rdma"))
    protos = {t["name"]: t for rule in rules.values() for t in rule.get("trigger_prototypes", []) +
              [t for i in rule["item_prototypes"] for t in i.get("trigger_prototypes", [])]}

    # --- the two alerts of the standard version that do not work
    exists, seq = r(EXISTS), r("lhw.exporter.seq")
    no_data, stalled = x.trigger_named(COLLECTOR_ALERTS[0]), x.trigger_named(COLLECTOR_ALERTS[2])
    no_data["expression"] = f"nodata({seq},{{$LHW.COLLECTOR.TIME}})=1 and count({exists},{{$LHW.COLLECTOR.TIME}})>=3"
    no_data["opdata"] = "File present: {ITEM.LASTVALUE2}"
    no_data["description"] = (
        "The computer answers but its collector sends nothing: no hardware alert can be raised any more. Read 'systemctl status linux-hw-gpu-exporter' "
        "and its journal. File present: 0 means that the service is stopped, or that {$LHW.EXPORTER.FILE} is not the right path.\n"
        "A computer that is switched off or asleep does not raise this alert.")
    stalled["expression"] = f"min({seq},2m)=max({seq},2m) and count({seq},{{$LHW.NODATA.TIME}}:now-1m)>0"
    x.item(MASTER)["triggers"].remove(no_data)
    if not x.item(MASTER)["triggers"]:
        del x.item(MASTER)["triggers"]
    x.export["triggers"] = [no_data] + x.export.get("triggers", [])
    fixed = {t["name"]: t["expression"] for t in (no_data, stalled)}
    for t in [*x.triggers(), *protos.values()]:
        for d in t.get("dependencies", []):
            d["expression"] = fixed.get(d["name"], d["expression"])
    silent = tuple(x.trigger_named(n) for n in COLLECTOR_ALERTS)

    # The file is missing while the collector is stopped, and for a moment at every start. The error would spread to about 100 items, and
    # those that this computer does not feed (discarded values) would stay in error for good, which mutes the alerts that read them.
    x.item(MASTER)["preprocessing"] = [{"type": "CHECK_NOT_SUPPORTED", "parameters": ["0", "(?i)no such file"], "error_handler": "DISCARD_VALUE"}]

    # --- helpers
    def path(p, missing=None):
        return {"type": "JSONPATH", "parameters": [p]} | (
            {"error_handler": "DISCARD_VALUE"} if missing is None else {"error_handler": "CUSTOM_VALUE", "error_handler_params": missing})

    def beat(macro="HEARTBEAT"):
        return {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$LHW." + macro + "}"]}

    def gone(*steps):
        """A file that no longer exists means that the device is gone. Other errors stay errors."""
        return [{"type": "CHECK_NOT_SUPPORTED", "parameters": ["0", "(?i)no such (file|device)"], "error_handler": "CUSTOM_VALUE", "error_handler_params": "gone"},
                {"type": "TRIM", "parameters": ["\\r\\n "]}, *steps, beat()]

    def item(key, name, description, component, steps, *, native=False, unit="", kind="", valuemap="", tag=None):
        i = {"uuid": x.uid(f"item/{key}"), "name": name}
        i |= {"key": key, "delay": "{$LHW.INTERVAL.SLOW}"} if native else {"type": "DEPENDENT", "key": key, "delay": "0"}
        i |= {"history": "{$LHW.HISTORY.SLOW}", "trends": "0" if kind == "CHAR" else "{$LHW.TRENDS}"}
        if kind:
            i["value_type"] = kind
        if unit:
            i["units"] = unit
        i["description"] = description
        if valuemap:
            i["valuemap"] = {"name": valuemap}
        if steps:
            i["preprocessing"] = steps
        if not native:
            i["master_item"] = {"key": MASTER}
        i["tags"] = [{"tag": "component", "value": component}] + ([{"tag": TAGS.get(tag, tag), "value": "{#LHW." + tag.upper() + "}"}] if tag else [])
        return i

    def adder(rule, prefix, tag, component):
        def add_item(key, name, description, *steps, native=False, **kw):
            full = key if native else f'lhw.{key}["{{#LHW.{tag.upper()}}}"]'
            rule["item_prototypes"].append(item(full, f"{prefix}: {name}", description, component, list(steps), native=native, tag=tag, **kw))
            return r(full)

        def add_alert(name, expression, priority, description, *, depends=(), collector=True, **kw):
            t = x.trigger(f"{prefix}: {name}", expression, priority, description, depends=(*depends, *(silent if collector else ())), **kw)
            rule.setdefault("trigger_prototypes", []).append(t)
            return t
        return add_item, add_alert, lambda k: r(f'lhw.{k}["{{#LHW.{tag.upper()}}}"]')

    def slower(key, window):
        """The best value of the window is under the best one of the last 30 days."""
        return f"max({key},{window})<trendmax({key},{PAST})"

    def host(name, expression, priority, description, **kw):
        x.export["triggers"].append(x.trigger(name, expression, priority, description, **kw))

    # --- the computer and its collector
    items = x.tpl["items"]
    items.append(item(EXISTS, f"{C}: Output file exists",
                      "1 while the collector runs. The agent answers this request even when the collector is stopped: this is how a stopped collector is told from a computer that is switched off.",
                      "health", [], native=True, valuemap="LHW yes no"))
    for kind, label in (("gpus", "AMD GPUs"), ("rdma", "RDMA ports")):
        items.append(item(f"lhw.{kind.rstrip('s')}.count", f"Number of {label}",
                          "Number of entries in the document of the collector. The alerts on a missing device read it, so that a device that only changed its name raises nothing.",
                          "inventory", [path(f"$.{kind}"), *extend.script("return Object.keys(JSON.parse(value)).length;"), beat("LLD.HEARTBEAT")]))
    host("Host does not answer for {$LHW.SILENT.TIME}", f"{{$LHW.ALWAYS.ON}}=1 and nodata({exists},{{$LHW.SILENT.TIME}})=1", "HIGH",
         "You declared this host as always on ({$LHW.ALWAYS.ON} = 1) and its agent no longer answers: power, crash, network or agent. Try to ping it, then look at its console. Set the macro to 0 for a computer that is switched off or sleeps.",
         opdata="File present at the last answer: {ITEM.LASTVALUE1}")
    host(f"{C}: Collector keeps restarting (>={{$LHW.RESTARTS.MAX}} times in 1h)", f'changecount({seq},1h,"dec")>={{$LHW.RESTARTS.MAX}}', "AVERAGE",
         "The collector stops and systemd starts it again, so hardware data has holes and an alert can be missed. Read 'journalctl -u linux-hw-gpu-exporter'. The same alert is raised if the computer itself restarts in a loop.",
         opdata="Sequence: {ITEM.LASTVALUE1}")
    host(f"{C}: Reading the sensors is slow (>{{$LHW.POLL.MAX.WARN}} ms for 5m)", f"min({r('lhw.exporter.poll_ms')},5m)>{{$LHW.POLL.MAX.WARN}} and count({r('lhw.exporter.poll_ms')},1m:now-4m)>0", "WARNING",
         "One reading normally takes a few milliseconds. A sensor or a driver that answers slowly is often the first sign of a graphics card or an NVMe drive that is about to hang. Read 'journalctl -k', and look for a computer that lacks CPU or memory.",
         opdata="Duration: {ITEM.LASTVALUE1}", scope="performance", depends=silent)
    host(f"{C}: Failed units are not monitored", f"max({r('lhw.systemd.active')},10m)=0 and count({r('lhw.systemd.active')},10m)>=5", "INFO",
         "The collector counts no active systemd unit, which is impossible on a running system: 'systemctl' fails in its service, so \"Systemd has failed units\" can never be raised. Install the collector of this version, which runs as the user of the agent. If you disabled this on purpose (CHECK_SYSTEMD=0), disable this alert.",
         opdata="Active units: {ITEM.LASTVALUE1}", scope="notice", depends=silent)
    host(f"{C}: Collector is too old for some alerts", f'find({r("lhw.exporter.version")},,"regexp","^1[.]0([.]|$)")=1', "INFO",
         "This collector does not send driver resets, slowdowns, PCIe link and memory errors of the graphics cards, nor the speed of the interfaces and the errors of the RDMA ports: the alerts that need them stay silent. Install the collector of this version (files/install.sh).",
         opdata="Version: {ITEM.LASTVALUE1}", scope="notice")
    freq = r("lhw.cpu.freq.max")
    host("CPU is stuck at a low frequency (<{$LHW.CPU.FREQ.PCT.MIN}% of its best for 30m)",
         f"max({freq},30m)*100<trendmax({freq},{PAST})*{{$LHW.CPU.FREQ.PCT.MIN}} and trendcount({freq},{PAST})>=24 and count({freq},5m:now-25m)>0", "WARNING",
         "No core went above half of the usual frequency: everything is slow although nothing looks broken. Common causes: a power supply or a voltage regulator that calls for help (PROCHOT), a cooler that came loose, a power-saving profile, a changed firmware setting. Compare with 'cpupower frequency-info' and the temperatures.",
         opdata="Highest core: {ITEM.LASTVALUE1}", scope="performance", depends=silent)

    # --- graphics cards
    add, alert, g = adder(gpu, GPU, "gpu", "device")
    power = add('vfs.file.contents["/sys/class/drm/{#LHW.GPU}/device/power/runtime_status"]', "Power state",
                "active, suspended (hybrid laptops switch the card off when nobody uses it), or \"gone\" when the card is no longer on the bus.", *gone(), native=True, kind="CHAR")
    answers = add("gpu.answers", "Driver answers", "1 while the driver gives the load of the card.",
                  path("$.gpus['{#LHW.GPU}'].busy_pct", "-1"), *extend.script("return Number(value) < 0 ? 0 : 1;"), beat(), valuemap="LHW yes no")
    heat = add("gpu.throttle.heat", "Slowed down by heat", "1 while the card lowers its clocks because a part is too hot (gpu_metrics). Empty on cards that do not tell.",
               path("$.gpus['{#LHW.GPU}'].throttle_heat"), beat(), valuemap="LHW yes no")
    limit = add("gpu.throttle.power", "Limited by power", "1 while the card is at its power or current limit (gpu_metrics). Normal at full load.",
                path("$.gpus['{#LHW.GPU}'].throttle_power"), beat(), valuemap="LHW yes no")
    top = add("gpu.freq.sclk.max", "Highest SCLK frequency", "Highest clock in the table of the driver (pp_dpm_sclk).", path("$.gpus['{#LHW.GPU}'].sclk_max_hz"), beat("LLD.HEARTBEAT"), unit="Hz")
    dump = add("gpu.crash_dump", "Crash dump of the driver", "1 for 5 minutes after the driver has reset the card, while the kernel keeps its dump (/sys/class/devcoredump).",
               path("$.gpus['{#LHW.GPU}'].crash_dump"), beat(), valuemap="LHW yes no")
    width = add("gpu.pcie.width", "PCIe lanes of the slot", "Number of PCIe lanes in use between the slot and the card.", path("$.gpus['{#LHW.GPU}'].pcie_width"), beat())
    speed = add("gpu.pcie.speed", "PCIe speed of the slot", "Speed of each lane. It drops when the card is idle, to save power.", path("$.gpus['{#LHW.GPU}'].pcie_speed_gts"), beat(), unit="GT/s", kind="FLOAT")
    ue = add("gpu.ecc.ue", "Uncorrected memory errors", "Total of the RAS counters since the start of the driver (cards with ECC memory only).", path("$.gpus['{#LHW.GPU}'].ecc_ue"), beat())
    ce = add("gpu.ecc.ce", "Corrected memory errors", "Total of the RAS counters since the start of the driver (cards with ECC memory only).", path("$.gpus['{#LHW.GPU}'].ecc_ce"), beat())
    edge, junction, memory = (g(f"gpu.temp.{k}") for k in ("edge", "junction", "mem"))
    busy, sclk, used, total, gtt, gtt_total, fan = (g(f"gpu.{k}") for k in ("busy", "freq.sclk", "vram.used", "vram.total", "gtt.used", "gtt.total", "fan.rpm"))
    # The alerts on something missing recover only when it is back, not at the next start of the computer, when the windows are empty.
    def compared(count, operator):
        return f"last({count}){operator}max({count},{{$LHW.SEEN.TIME}})"
    fewer, enough = compared(r("lhw.gpu.count"), "<"), compared(r("lhw.gpu.count"), ">=")

    alert("Card has disappeared", f'count({power},3m,"ne","gone")=0 and count({power},3m)>=2 and {fewer}', "HIGH",
          "The card is no longer on the PCIe bus. Read 'journalctl -k' for \"fallen off the bus\" or \"device lost\". Save your work, shut down completely, then check the power cables of the card, its slot and its temperature. If you removed it on purpose, the alert closes after {$LHW.SEEN.TIME}.",
          opdata="State: {ITEM.LASTVALUE1}", recovery=f'find({power},,"like","gone")=0 or {enough}')
    alert("Driver no longer answers", f'max({answers},5m)=0 and count({answers},5m)>=4 and find({power},,"regexp","^(gone|suspend.*)$")=0 and {fewer}', "AVERAGE",
          "The card is still on the bus but amdgpu gives nothing: the driver is not loaded, or it stopped after an error. Read 'journalctl -k -g amdgpu'. After a kernel or firmware update, start the previous kernel. Otherwise restart the computer.",
          opdata="Answers: {ITEM.LASTVALUE1}, power state: {ITEM.LASTVALUE2}",
          recovery=f'last({answers})=1 or find({power},,"regexp","^(gone|suspend.*)$")=1 or {enough}')
    resets = f'changecount({dump},1d,"inc")'
    alert("Driver has reset the card", f"max({dump},1h)=1 and {resets}<{{$LHW.GPU.RESETS.MAX}}", "AVERAGE",
          "The card stopped answering and the driver restarted it: the programs that used it have probably crashed. Read 'journalctl -k -g amdgpu' to find the program and the kind of hang (ring timeout). Once may be a bug of a game or of Mesa. Closes after 1h.",
          opdata="Dump present: {ITEM.LASTVALUE1}")
    alert("Card is unstable (>={$LHW.GPU.RESETS.MAX} resets in 24h)", f"{resets}>={{$LHW.GPU.RESETS.MAX}}", "HIGH",
          "The driver keeps restarting the card. Remove any overclocking or undervolting, check its power cables and temperatures, then try another version of the kernel, linux-firmware or Mesa. If it goes on, the card or the power supply is failing.",
          opdata="Dump present: {ITEM.LASTVALUE1}")
    high, warn = m("GPU.MEM.MAX.CRIT", "GPU"), m("GPU.MEM.MAX.WARN", "GPU")
    alert("Memory temperature critical", f"min({memory},1m)>{high}", "HIGH",
          "The video memory is close to the temperature where it makes errors and wears out. Stop what uses the card, then check its fans, the dust and the air flow of the case. On an old card, replace the thermal pads.",
          opdata="Memory: {ITEM.LASTVALUE1}", recovery=f"max({memory},3m)<{high}-5")
    alert("Memory temperature elevated", f"min({memory},1m)>{warn} and min({memory},1m)<={high}", "WARNING",
          "The video memory is hotter than it should be, often because of dust, worn thermal pads or a case without enough air. The hot spot alert does not see it.",
          opdata="Memory: {ITEM.LASTVALUE1}", recovery=f"max({memory},3m)<{warn}-5 or min({memory},1m)>{high}")
    limit_edge = m("GPU.EDGE.MAX.CRIT", "GPU")
    alert("Temperature critical", f"min({edge},1m)>{limit_edge} and count({junction},10m)=0", "HIGH",
          "This card has no hot spot sensor, so its edge temperature is judged instead. Stop what uses the card, then check its fans, the dust and the air flow of the case.",
          opdata="Edge: {ITEM.LASTVALUE1}", recovery=f"max({edge},3m)<{limit_edge}-5")
    gap = m("GPU.HOTSPOT.GAP.MAX", "GPU")
    alert("Hot spot is far above the rest of the chip", f"min({junction},10m)-max({edge},10m)>{gap} and count({junction},10m)>=5", "WARNING",
          "Part of the chip no longer touches the cooler well: dried thermal paste, or a cooler that is not flat or not tight. The card will slow down, then stop. Plan to clean it and to replace the paste.",
          opdata="Hot spot: {ITEM.LASTVALUE1}, edge: {ITEM.LASTVALUE2}", scope="notice", recovery=f"count({junction},10m)=0 or avg({junction},10m)-avg({edge},10m)<{gap}-5")
    start = m("GPU.FAN.EDGE.MIN", "GPU")
    alert("Fan is stopped although the card is hot", f'min({edge},3m)>{start} and count({fan},3m,"gt",0)=0 and count({fan},3m)>=2', "HIGH",
          "At this temperature the fan must turn. Stop what uses the card now. Look for a cable in the blades, a failed fan, or a manual fan control (pwm1_enable, CoreCtrl, LACT) that was left at 0. If this card starts its fan later, raise {$LHW.GPU.FAN.EDGE.MIN} for it.",
          opdata="Edge: {ITEM.LASTVALUE1}, fan: {ITEM.LASTVALUE2}", recovery=f'count({fan},3m,"gt",0)>0 or max({edge},3m)<{start}-5')
    alert("Slowed down by heat for 5m", f"min({heat},5m)=1 and count({heat},5m)>=4", "AVERAGE",
          "The card lowers its clocks to protect itself: one of its temperatures (chip, memory, voltage regulator) has reached its limit. Clean the card and the filters, and improve the air flow of the case.",
          opdata="Slowed down: {ITEM.LASTVALUE1}", scope="performance", recovery=f"max({heat},5m)=0",
          depends=(protos[f"{GPU}: Junction temperature critical (over {{$LHW.GPU.TEMP.MAX.CRIT}} °C)"],))
    share = m("GPU.CLOCK.PCT.MIN", "GPU")
    cool = f'count({heat},10m,"eq",1)=0'
    alert("Power limit holds the card far below its clock", f"min({limit},10m)=1 and count({limit},10m)>=8 and min({busy},10m)>{{$LHW.GPU.BUSY.MIN}} and avg({sclk},10m)*100<last({top})*{share} and {cool}", "WARNING",
          "The card is busy and always at its power limit, yet its clock stays very low: the limit was probably lowered (power1_cap, laptop profile, tool), or a power cable is missing. Compare power1_cap with power1_cap_default in its hwmon folder.",
          opdata="Limited: {ITEM.LASTVALUE1}, load: {ITEM.LASTVALUE2}, clock: {ITEM.LASTVALUE3}", scope="performance")
    alert("Clock stays low although the card is busy", f'min({busy},10m)>{{$LHW.GPU.BUSY.MIN}} and max({sclk},10m)*100<trendmax({sclk},{PAST})*{share} and trendcount({sclk},{PAST})>=24 and count({busy},3m:now-7m)>0 and {cool} and count({limit},10m,"eq",1)=0', "WARNING",
          "The card works without a break but never goes near the clocks of the last 30 days, and tells no reason: it is stuck in a low power state, or half hung. Look at power_dpm_force_performance_level (it should be \"auto\") and at 'journalctl -k -g amdgpu'. A restart usually fixes it.",
          opdata="Load: {ITEM.LASTVALUE1}, clock: {ITEM.LASTVALUE2}", scope="performance")
    alert("PCIe link is slower than before", f"({slower(width, '1d')} or {slower(speed, '1d')}) and trendcount({speed},{PAST})>=24 and count({speed},1d)>=240", "WARNING",
          "In a whole day, the link never reached the number of lanes or the speed of the last 30 days. Shut down, put the card back firmly in its slot, clean the contacts, check the riser cable and the firmware settings. If you moved the card on purpose, the alert closes when the old values are 30 days old.",
          opdata="Lanes: {ITEM.LASTVALUE1}, speed: {ITEM.LASTVALUE2}", scope="performance")
    vram, room = m("GPU.VRAM.PCT.MAX", "GPU"), "{$LHW.GPU.GTT.PCT.MAX}"
    gtt_full, gtt_ok = f"min({gtt},5m)*100>last({gtt_total})*{room}", f"min({gtt},5m)*100<=last({gtt_total})*{room}"
    alert("Video memory is almost full for 10m", f"min({used},10m)*100>last({total})*{vram} and count({used},3m:now-7m)>0 and {gtt_ok}", "WARNING",
          "What no longer fits goes to the system memory, many times slower: games and video stutter, computations crawl. Find the program with 'nvtop' or 'amdgpu_top', lower the textures or the size of the model, close unused windows.",
          opdata="Used: {ITEM.LASTVALUE1} of {ITEM.LASTVALUE2}", scope="capacity", recovery=f"max({used},5m)*100<last({total})*({vram}-5) or {gtt_full}")
    alert("Video memory and shared memory are almost full", f"min({used},5m)*100>last({total})*{vram} and {gtt_full}", "AVERAGE",
          "The card has nowhere left to put its data: the next allocation fails, programs crash and the desktop can freeze. Close the biggest user of the card now ('nvtop', 'amdgpu_top').",
          opdata="Used: {ITEM.LASTVALUE1} of {ITEM.LASTVALUE2}, shared: {ITEM.LASTVALUE3} of {ITEM.LASTVALUE4}", scope="capacity")
    alert("Uncorrected memory error", f"last({ue})-min({ue},1h)>0", "HIGH",
          "The video memory returned wrong data that ECC could not repair: do not trust the results computed since. Read 'journalctl -k -g RAS'. If it happens again, replace the card. Closes after 1h.",
          opdata="Total: {ITEM.LASTVALUE1}")
    alert("Repeated corrected memory errors (>{$LHW.GPU.ECC.CE.MAX} in 1h)", f"last({ce})-min({ce},1h)>{{$LHW.GPU.ECC.CE.MAX}}", "WARNING",
          "ECC repaired the errors, but their number grows: the video memory is wearing out or too hot. Check its temperature and plan a replacement.",
          opdata="Total: {ITEM.LASTVALUE1}", scope="notice")

    # --- NVMe drives: read by the agent itself, no collector needed
    add, alert, _ = adder(nvme, NVME, "nvme", "health")
    files = "/sys/class/nvme/{#LHW.NVME}/"
    state = add(f'vfs.file.contents["{files}state"]', "Controller state", "live when all is well; dead after an error that the driver could not repair; \"gone\" when the drive is no longer there.", *gone(), native=True, kind="CHAR")
    skip = {"type": "CHECK_NOT_SUPPORTED", "parameters": ["-1"], "error_handler": "DISCARD_VALUE"}

    def number(pattern):
        return {"type": "REGEX", "parameters": [pattern, r"\1"], "error_handler": "DISCARD_VALUE"}
    lanes = add(f'vfs.file.contents["{files}device/current_link_width"]', "PCIe lanes", "Number of PCIe lanes in use.", skip, number(r"^(\d+)"), beat(), native=True)
    pace = add(f'vfs.file.contents["{files}device/current_link_speed"]', "PCIe speed", "Speed of each lane.", skip, number(r"^([0-9.]+) GT/s"), beat(), native=True, unit="GT/s", kind="FLOAT")
    alert("Drive is dead or has disappeared", f'count({state},3m,"regexp","^(gone|dead)$")=count({state},3m) and count({state},3m)>=2', "HIGH",
          "The drive no longer answers and its data cannot be reached. Read 'journalctl -k -g nvme'. Shut down completely (a restart is not enough), then start again. If it comes back, save its data now, check its temperature and firmware, and plan its replacement. If you removed it on purpose, the alert closes when the drive is deleted, after 7 days.",
          opdata="State: {ITEM.LASTVALUE1}", collector=False, recovery=f'find({state},,"regexp","^(gone|dead)$")=0')
    alert("PCIe link is slower than before", f"({slower(lanes, '1h')} or {slower(pace, '1h')}) and trendcount({lanes},{PAST})>=24 and count({lanes},1h)>=10", "WARNING",
          "The drive lost PCIe lanes or speed, compared with the last 30 days: bad contact, dirty connector, or a slot shared with another card. Shut down and put the drive back in its slot. If you moved it on purpose, the alert closes when the old values are 30 days old.",
          opdata="Lanes: {ITEM.LASTVALUE1}, speed: {ITEM.LASTVALUE2}", scope="performance", collector=False)

    # --- network interfaces
    add, alert, n = adder(nic, NIC, "nic", "network")
    link = add("nic.link", "Link state", "From operstate: 1 - up, 0 - down, -1 - the interface no longer exists.", path("$.nics['{#LHW.NIC}'].operstate", "gone"),
               *extend.script("return value === 'gone' ? -1 : value === 'up' || value === 'unknown' ? 1 : 0;"), beat(), kind="FLOAT", valuemap="LHW interface state")
    rate = add("nic.speed", "Negotiated speed", "Speed negotiated with the switch, while the link is up.", path("$.nics['{#LHW.NIC}'].speed_bps"), beat(), unit="bps")
    seen = f'(count({link},1h:now-5m,"eq",1)>0 or trendcount({link},7d:now/d)>0 and trendmax({link},7d:now/d)=1)'
    lost = alert("Link is lost", f"max({link},5m)=0 and count({link},5m)>=4 and {seen}", "WARNING",
                 "This interface was connected within the last 7 days and its link is now down: cable, transceiver, port of the switch, or a switch without power. If you unplugged it on purpose, the alert closes after 7 days; to forget the interface, use {$LHW.NIC.FILTER.NOT_MATCHES}.",
                 opdata="State: {ITEM.LASTVALUE1}",
                 recovery=f'last({link})<>0 or count({link},1h:now-5m,"eq",1)=0 and trendcount({link},7d:now/d)>0 and trendmax({link},7d:now/d)<1')
    missing = alert("Interface has disappeared", f"max({link},5m)=-1 and count({link},5m)>=4", "AVERAGE",
                    "The kernel no longer has this interface: card lost from the bus, driver that failed after an update, or an interface that changed its name. Read 'journalctl -k' and 'ip link'. After a change of name, the alert closes when the old one is deleted, after 7 days.",
                    opdata="State: {ITEM.LASTVALUE1}", recovery=f"last({link})>-1")
    nic["overrides"] = [{
        "name": "Removable interface", "step": "1", "filter": {"conditions": [{"macro": "{#LHW.NIC}", "value": "{$LHW.NIC.REMOVABLE.MATCHES}", "formulaid": "A"}]},
        "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "REGEXP", "value": "(" + "|".join(t["name"].split(": ")[1] for t in (lost, missing)) + ")$", "discover": "NO_DISCOVER"}]}]
    changes = m("NIC.LINK.CHANGES.MAX", "NIC")
    alert("Link keeps going down and up", f"changecount({link},1h)>={changes}", "WARNING",
          "Each cut stops the traffic for a few seconds. Change the cable or the transceiver, try another port of the switch, and look for energy saving (EEE) or a driver that restarts ('journalctl -k').",
          opdata="State: {ITEM.LASTVALUE1}")
    alert("Link speed is lower than before", f"{slower(rate, '10m')} and trendcount({rate},{PAST})>=24 and count({rate},10m)>=5", "WARNING",
          "The interface negotiated a lower speed than its best one of the last 30 days, for example 100 Mb/s instead of 1 Gb/s: most often one damaged pair in the cable, or a dirty connector. If you changed the switch on purpose, the alert closes when the old values are 30 days old.",
          opdata="Speed: {ITEM.LASTVALUE1}", scope="performance")
    rx, tx, drop = n("nic.rx_errors.rate"), n("nic.tx_errors.rate"), n("nic.tx_dropped.rate")
    errors = m("NIC.ERRORS.MAX", "NIC")
    alert("Frames in error", f"avg({rx},10m)+avg({tx},10m)>{errors} and count({rx},3m:now-7m)>0", "WARNING",
          "A healthy link has no error at all. Clean or change the cable or the transceiver, then try another port of the switch. 'ethtool -S' tells the kind of error.",
          opdata="Received: {ITEM.LASTVALUE1}, sent: {ITEM.LASTVALUE2}", recovery=f"avg({rx},10m)+avg({tx},10m)<{errors}/2")
    drops = m("NIC.DROPS.MAX", "NIC")
    alert("Frames are dropped before being sent", f"avg({drop},10m)>{drops} and count({drop},3m:now-7m)>0", "WARNING",
          "The interface cannot send as fast as it is asked to, so data is lost and sent again. Look for a link slower than the traffic, a driver in trouble, or transmit queues that are too short ('ethtool -g').",
          opdata="Dropped: {ITEM.LASTVALUE1}", scope="performance", recovery=f"avg({drop},10m)<{drops}/2")

    # --- RDMA ports
    add, alert, d = adder(rdma, RDMA, "rdma", "network")
    present = add("rdma.present", "Port exists", "0 when the port is no longer in the document of the collector.", path("$.rdma['{#LHW.RDMA}'].active", "-1"),
                  *extend.script("return Number(value) < 0 ? 0 : 1;"), beat(), valuemap="LHW presence")
    rdma_rate = add("rdma.rate", "Speed", "Speed of the active port.", path("$.rdma['{#LHW.RDMA}'].rate_bps"), beat(), unit="bps")
    bad = add("rdma.errors", "Link errors", "Sum of symbol errors, link recoveries, link losses, receive errors, integrity errors and buffer overruns. Empty for drivers without these counters (most iWARP cards).", path("$.rdma['{#LHW.RDMA}'].errors"), beat())
    count = r("lhw.rdma.count")
    alert("Port has disappeared", f"max({present},5m)=0 and count({present},5m)>=4 and {compared(count, '<')}", "AVERAGE",
          "The RDMA device no longer exists: NFS over RDMA, iSER or SMB Direct on this port have stopped or gone back to TCP. The RDMA driver was not loaded (after a kernel update, for example), or the card is lost. Read 'rdma link' and 'journalctl -k'. If you removed it on purpose, the alert closes after {$LHW.SEEN.TIME}.",
          opdata="Port exists: {ITEM.LASTVALUE1}", recovery=f"last({present})=1 or {compared(count, '>=')}")
    alert("Link keeps going down (>={$LHW.RDMA.DROPS.MAX} times in 1h)", f'changecount({d("rdma.active")},1h,"dec")>={{$LHW.RDMA.DROPS.MAX}}', "WARNING",
          "Every cut breaks the RDMA connections, which freezes the mounts that use them. Check the cable or the transceiver, the port of the switch and its flow control settings.",
          opdata="Active: {ITEM.LASTVALUE1}")
    alert("Speed is lower than before", f"{slower(rdma_rate, '10m')} and trendcount({rdma_rate},{PAST})>=24 and count({rdma_rate},10m)>=5", "WARNING",
          "The port runs slower than its best speed of the last 30 days: damaged cable, wrong transceiver or fewer lanes. Check 'rdma link', 'ibstat' or 'ethtool', and the port of the switch.",
          opdata="Speed: {ITEM.LASTVALUE1}", scope="performance")
    alert("Link errors", f"last({bad})-min({bad},1h)>{m('RDMA.ERRORS.MAX', 'RDMA')}", "WARNING",
          "The physical link makes errors, which RDMA supports very badly: throughput collapses long before the link goes down. Clean or change the cable or the transceiver. Closes after 1h without new errors.",
          opdata="Total: {ITEM.LASTVALUE1}")

    x.tpl["valuemaps"] += [{"uuid": x.uid(f"valuemap/{n}"), "name": n, "mappings": [{"value": a, "newvalue": b} for a, b in v]} for n, v in VALUEMAPS.items()]
    x.tpl["macros"] += [{"macro": "{$LHW." + n + "}", "value": v, "description": t} for n, v, t in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Added alerts: graphics card or driver lost, driver resets, memory and hot spot temperatures, fan stopped while hot, slowdowns by heat or power, PCIe link slower than before, video memory full, memory errors, NVMe drive dead or missing, network and RDMA links lost, slower, unstable or in error, CPU stuck at a low frequency, collector in trouble.\n"
        "A computer that is switched off or asleep raises nothing. For a server, set {$LHW.ALWAYS.ON} to 1.\n"
        "Driver resets, slowdowns, PCIe link of the cards, interface speeds and RDMA errors need the collector of this version (files/, 1.1.0); the others work with the one of the standard version.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
