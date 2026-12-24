#!/usr/bin/env python3
"""Generate the "extended alerts" version of the Linux Kernel and Hardware Telemetry template.

Starts from ../../zabbix-templates/linux-kernel-hw/ (never modified) and adds alerts, plus the
few items they need. Every threshold and window is a {$LKH.*} macro.

SPDX-License-Identifier: MIT
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT.parent / "tools"))
import extend  # noqa: E402

FILES = ["template_linux_kernel_hw_zabbix_agent.yaml", "template_linux_kernel_hw_zabbix_agent_active.yaml"]
VERSION = "7.0-1"
SLOW, HW = "{$LKH.INTERVAL.SLOW}", "{$LKH.INTERVAL.HW}"
WINDOW = "{$LKH.EVENT.WINDOW}"

OOM = r'vfs.file.regexp[/proc/vmstat,"^oom_kill ([0-9]+)",,,,\1]'
MEMINFO = "vfs.file.contents[/proc/meminfo]"
PSI = r'vfs.file.regexp[/proc/pressure/memory,"^full .*avg300=([0-9.]+)",,,,\1]'
BLOCKED = r'vfs.file.regexp[/proc/stat,"^procs_blocked ([0-9]+)",,,,\1]'
HUNG = "vfs.file.contents[/proc/sys/kernel/hung_task_detect_count]"
TAINT = "vfs.file.contents[/proc/sys/kernel/tainted]"
MCE = 'vfs.file.regexp[/proc/interrupts,"^ *MCE:.*"]'
THR = 'vfs.file.regexp[/proc/interrupts,"^ *THR:.*"]'
TRM = 'vfs.file.regexp[/proc/interrupts,"^ *TRM:.*"]'
CT_COUNT = "vfs.file.contents[/proc/sys/net/netfilter/nf_conntrack_count]"
CT_MAX = "vfs.file.contents[/proc/sys/net/netfilter/nf_conntrack_max]"
RESTARTS = "linux.systemd.restarts"
# The searched directory always exists, so a host without the hardware gets an empty list, not an unsupported rule.
NODES_KEY = 'vfs.dir.get[/sys/devices/system,"^node[0-9]+$",,dir,,1,,,,,"^(cpu|memory|edac)$"]'
EDAC_KEY = 'vfs.dir.get[/sys/devices/system,"^mc[0-9]+$",,dir,,2,,,,,"^(cpu|memory|node)$"]'
AER_KEY = 'vfs.dir.get[/sys/devices,"^aer_rootport_total_err_fatal$",,file,,,,,,,"^(system|virtual|platform|LNXSYSTM.*|pnp.*|breakpoint|software|tracepoint)$"]'
FAST_MASTER, SLOW_MASTER = "linux.telemetry[fast]", "linux.telemetry[slow]"

MACROS = [
    ("INTERVAL.HW", "1m", "Polling interval for hardware error counters (MCE, EDAC, PCIe AER, thermal events)."),
    ("EVENT.WINDOW", "1h", "How long an alert on an error counter stays open after the last increase."),
    ("NODATA.NATIVE", "10m", "Window without data from the native /proc and /sys items before raising a WARNING trigger."),
    ("GAPS.MIN.COUNT", "150", "Minimum number of fast samples expected in 5m (300 at a 1s interval). Lower it if {$LKH.INTERVAL.FAST} is longer."),
    ("SWAP.USED.MAX", "80", "Average threshold (%) for used swap space over 10m."),
    ("SWAP.THRASH.MIN", "500", "Average threshold (pages/s) that both swap-in and swap-out must exceed over 10m."),
    ("PSI.MEM.MAX.AVG", "10", "Average threshold (% of time) during which all tasks were stalled on memory (PSI full avg300)."),
    ("PSI.MEM.MAX.HIGH", "40", "High threshold (% of time) during which all tasks were stalled on memory (PSI full avg300)."),
    ("NUMA.AVAIL.MIN.WARN", "2", "Warning threshold (%) for allocatable memory of a NUMA node over 10m. Accepts the node number as context."),
    ("NUMA.AVAIL.MIN.HIGH", "1", "High threshold (%) for allocatable memory of a NUMA node over 2m. Accepts the node number as context."),
    ("TASKS.BLOCKED.MAX", "10", "Average threshold for tasks permanently blocked in uninterruptible I/O wait over 10m."),
    ("THROTTLE.MAX.WARN", "1000", "Warning threshold for CPU thermal event interrupts in 10m."),
    ("CE.MAX.WARN", "10", "Warning threshold for corrected memory or machine check errors within {$LKH.EVENT.WINDOW}."),
    ("AER.COR.MAX.WARN", "100", "Warning threshold for corrected PCIe errors of a root port within {$LKH.EVENT.WINDOW}. Accepts the port address as context."),
    ("SENSOR.TEMP.MAX", "90", "Average threshold (°C) for sensors other than CPU and NVMe over 10m. Accepts the sensor ID as context."),
    ('SENSOR.TEMP.MAX:regex:"^(spd5118|jc42)_"', "85", "Average threshold (°C) for memory module sensors, whose usual operating limit is 85°C."),
    ("NVME.NODATA", "10m", "Window without a reading of a discovered NVMe sensor before raising an AVERAGE trigger."),
    ("RESTARTS.NODATA", "1h", "Window without the restart counter before reporting that the collector is too old (INFO)."),
    ("RETRANS.MAX.WARN", "5", "Warning threshold (% of sent segments) for TCP retransmissions over 15m."),
    ("RETRANS.MIN.SEGS", "50", "Minimum sent segments/s for the TCP retransmission ratio to be meaningful."),
    ("UDP.RCVBUF.MAX.WARN", "10", "Warning threshold (errors/s) for UDP receive buffer overflows over 10m."),
    ("SOFTNET.SQUEEZE.MAX.WARN", "10", "Warning threshold (/s) for softnet time squeeze events over 10m."),
    ("CONNTRACK.MAX.WARN", "75", "Warning threshold (%) for the connection tracking table over 5m."),
    ("CONNTRACK.MAX.HIGH", "90", "High threshold (%) for the connection tracking table over 2m."),
    ("ENTROPY.MIN.WARN", "100", "Warning threshold (bits) for available kernel entropy over 5m."),
    ("UNITS.FAILED.MAX", "5", "High threshold for the number of failed systemd units over 5m."),
    ("UNITS.DROP.MAX", "10", "Warning threshold (%) for the drop of active systemd units over 30m, compared with the previous day."),
    ("RESTARTS.MAX.AVG", "5", "Average threshold for automatic service restarts in 15m."),
    ("RESTARTS.MAX.HIGH", "60", "High threshold for automatic service restarts in 1h."),
]

JS_SUM = """var m = value.match(/^\\s*[A-Z]+:((?:\\s+\\d+)+)/);
if (!m) {
    throw 'no such interrupt line';
}
return m[1].trim().split(/\\s+/).reduce(function (a, b) {
    return a + parseInt(b, 10);
}, 0);"""
JS_SWAP = """var total = value.match(/^SwapTotal:\\s+(\\d+)/m), free = value.match(/^SwapFree:\\s+(\\d+)/m);
if (!total || !free || total[1] === '0') {
    throw 'no swap configured';
}
return (100 * (total[1] - free[1]) / total[1]).toFixed(2);"""
JS_NODE = """var kb = {};
value.split('\\n').forEach(function (line) {
    var m = line.match(/^Node \\d+ ([^:]+):\\s+(\\d+)/);
    if (m) {
        kb[m[1]] = parseInt(m[2], 10);
    }
});
if (!kb.MemTotal || kb.MemFree === undefined) {
    throw 'unexpected meminfo format';
}
return (100 * (kb.MemFree + (kb['Active(file)'] || 0) + (kb['Inactive(file)'] || 0) + (kb.SReclaimable || 0)) / kb.MemTotal).toFixed(2);"""
JS_NODES = """var nodes = JSON.parse(value).filter(function (d) {
    return d.dirname === '/sys/devices/system/node';
}).map(function (d) {
    return {'{#NODE}': d.basename.substring(4)};
});
return JSON.stringify(nodes.length > 1 ? nodes : []);"""
JS_EDAC = """return JSON.stringify(JSON.parse(value).filter(function (d) {
    return d.dirname === '/sys/devices/system/edac/mc';
}).map(function (d) {
    return {'{#MC}': d.basename};
}));"""
JS_AER = """return JSON.stringify(JSON.parse(value).map(function (f) {
    return {'{#AER.PATH}': f.dirname, '{#AER.PORT}': f.dirname.split('/').pop()};
}));"""


def js(code: str, discard: bool = False) -> dict:
    return {"type": "JAVASCRIPT", "parameters": [code]} | ({"error_handler": "DISCARD_VALUE"} if discard else {})


OPTIONAL = {"type": "CHECK_NOT_SUPPORTED", "parameters": ["-1"], "error_handler": "DISCARD_VALUE"}
HEARTBEAT = {"type": "DISCARD_UNCHANGED_HEARTBEAT", "parameters": ["{$LKH.HEARTBEAT}"]}


def fix_nodata(x: extend.Extended) -> None:
    """nodata() needs an item that keeps its history; the master items keep none (history: 0).

    Zabbix 8.0 then answers "item history is disabled" and the alert never fires.
    """
    moves = {FAST_MASTER: "linux.fs.file_nr_alloc", SLOW_MASTER: "linux.systemd.failed_units"}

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

    def native(key, name, description, component, *steps, delay=SLOW, unit="", decimals=False, triggers=(), proto=False):
        i = {"uuid": x.uid(f"item/{key}"), "name": name, **x.agent_type(), "key": key, "delay": delay,
             "history": "{$LKH.HISTORY.SLOW}", "trends": "{$LKH.TRENDS}"}
        if decimals:
            i["value_type"] = "FLOAT"
        if unit:
            i["units"] = unit
        i["description"] = description
        if steps:
            i["preprocessing"] = list(steps)
        i["tags"] = [{"tag": "component", "value": component}]
        if triggers:
            i["trigger_prototypes" if proto else "triggers"] = list(triggers)
        return i

    def rise(key, window=WINDOW):
        return f"(last({r(key)})-min({r(key)},{window}))"

    def pair(name_low, name_high, key, low, high, prio, texts, recovery, opdata, scope):
        """Two levels of one alert: the lower one depends on the higher one."""
        top = x.trigger(name_high, high, prio[1], texts[1], opdata=opdata, scope=scope, recovery=recovery[1])
        return [x.trigger(name_low, low, prio[0], texts[0], opdata=opdata, scope=scope, recovery=recovery[0], depends=(top,)), top]

    no_fast = x.trigger_named("Linux kernel telemetry: No fast telemetry data")
    no_slow = x.trigger_named("Linux kernel telemetry: No slow telemetry data")
    value, count = "Now: {ITEM.LASTVALUE1}", "Total since boot: {ITEM.LASTVALUE1}"
    items = x.tpl["items"]

    # --- memory
    items.append(native(
        OOM, "Memory: Processes killed by the OOM killer",
        "Number of processes killed by the kernel because memory ran out, since boot (oom_kill in /proc/vmstat, kernel 4.13 or later). Includes kills inside a control group (container, service with a memory limit).",
        "memory", HEARTBEAT, triggers=[
            x.trigger("Memory: A process was killed because memory ran out", f"{rise(OOM)}>0", "HIGH",
                      "The kernel OOM killer ended at least one process within {$LKH.EVENT.WINDOW}: a service or a virtual machine may be gone. Find the victim with 'journalctl -k | grep -i -E \"out of memory|oom-kill\"', restart it, then reduce memory use or add memory. The alert closes {$LKH.EVENT.WINDOW} after the last kill.",
                      opdata=count, manual_close=True),
            x.trigger("Linux kernel telemetry: Native kernel items have no data", f"nodata({r(OOM)},{{$LKH.NODATA.NATIVE}})=1", "WARNING",
                      "The agent answers but the items that read /proc and /sys directly return nothing, so out-of-memory, hardware error and storage hang alerts are blind. Check the error of these items in Zabbix, AllowKey/DenyKey in the agent configuration, and that the kernel is 4.13 or later.",
                      opdata="Last value: {ITEM.LASTVALUE1}", depends=(no_fast,))]))
    items.append(native(
        MEMINFO, "Memory: Swap space used",
        "Used swap space, from /proc/meminfo. No value when the host has no swap.",
        "memory", js(JS_SWAP, True), unit="%", decimals=True, triggers=[
            x.trigger("Memory: Swap space is almost full (>{$LKH.SWAP.USED.MAX}% for 10m)",
                      f"min({r(MEMINFO)},10m)>{{$LKH.SWAP.USED.MAX}}", "AVERAGE",
                      "Once swap is full, the next memory peak ends with a process killed by the kernel. Find the largest users with 'smem -s swap' or 'grep VmSwap /proc/*/status', restart or limit them, or add memory.",
                      opdata="Swap used: {ITEM.LASTVALUE1}", scope="capacity",
                      recovery=f"max({r(MEMINFO)},10m)<{{$LKH.SWAP.USED.MAX}}*0.9")]))
    stall = ("Memory: Tasks are stalled waiting for memory (>{$LKH.PSI.MEM.MAX.AVG}%)",
             "Memory: The host is stalled waiting for memory (>{$LKH.PSI.MEM.MAX.HIGH}%)")
    items.append(native(
        PSI, "Memory: Time all tasks were stalled on memory (5m)",
        "Share of the last 5 minutes during which all non-idle tasks waited for memory (PSI, full avg300 of /proc/pressure/memory). No value when the kernel has no PSI.",
        "memory", OPTIONAL, HEARTBEAT, unit="%", decimals=True, triggers=pair(
            *stall, PSI,
            f"last({r(PSI)})>{{$LKH.PSI.MEM.MAX.AVG}}", f"last({r(PSI)})>{{$LKH.PSI.MEM.MAX.HIGH}}", ("AVERAGE", "HIGH"),
            ("The host loses time reclaiming memory or reading swap, and services slow down. Look for the process that grows ('ps aux --sort=-rss') and free memory before the kernel starts killing processes.",
             "The host does almost nothing but wait for memory; it may stop answering. Stop the largest non-essential process or virtual machine now."),
            (f"last({r(PSI)})<{{$LKH.PSI.MEM.MAX.AVG}}*0.7", f"last({r(PSI)})<{{$LKH.PSI.MEM.MAX.HIGH}}*0.7"),
            "Stalled: {ITEM.LASTVALUE1}", "performance")))

    # --- tasks and kernel health
    items.append(native(
        BLOCKED, "Kernel: Tasks blocked in I/O wait",
        "Tasks currently in uninterruptible sleep, usually waiting for a disk or a network file system (procs_blocked in /proc/stat).",
        "os", triggers=[
            x.trigger("Kernel: Many tasks are blocked waiting for storage (>{$LKH.TASKS.BLOCKED.MAX} for 10m)",
                      f"min({r(BLOCKED)},10m)>{{$LKH.TASKS.BLOCKED.MAX}}", "AVERAGE",
                      "Tasks have been waiting for storage without a pause: a disk is failing or saturated, or a network file system (NFS, SMB) no longer answers. List them with 'ps -eo state,pid,wchan:30,cmd | grep ^D', then check 'dmesg' and the mounted file systems.",
                      opdata="Blocked tasks: {ITEM.LASTVALUE1}", recovery=f"max({r(BLOCKED)},5m)<={{$LKH.TASKS.BLOCKED.MAX}}*0.5")]))
    items.append(native(
        HUNG, "Kernel: Hung tasks detected",
        "Number of tasks that stayed blocked longer than kernel.hung_task_timeout_secs (usually 120s), since boot. No value on kernels without this counter.",
        "os", OPTIONAL, HEARTBEAT, triggers=[
            x.trigger("Kernel: A task is hung", f"{rise(HUNG)}>0", "AVERAGE",
                      "A task stayed blocked in the kernel longer than the hung task timeout. Read its name and stack with 'journalctl -k | grep -A 20 \"blocked for more than\"'; a disk, a controller or a network file system that no longer answers is the usual cause.",
                      opdata=count, manual_close=True)]))
    items.append(native(
        TAINT, "Kernel: Taint flags",
        "Bit mask of /proc/sys/kernel/tainted. Flags of out-of-tree, unsigned or proprietary modules are ignored by the alerts.",
        "os", HEARTBEAT, triggers=[
            x.trigger("Kernel: Serious kernel error since boot (oops, lockup or bad memory page)",
                      f"bitand(last({r(TAINT)}),16544)>0", "HIGH",
                      "The kernel recorded an oops (128), a soft lockup (16384) or a bad memory page (32). It keeps running but may be unstable. Save the messages with 'journalctl -k', then plan a restart: the flag, and this alert, only clear at the next boot. Close it by hand once handled.",
                      opdata="Taint mask: {ITEM.LASTVALUE1}", manual_close=True),
            x.trigger("Kernel: Kernel warning since boot", f"bitand(last({r(TAINT)}),512)>0", "WARNING",
                      "The kernel issued at least one warning (taint flag 512). Read it with 'journalctl -k | grep -A 20 WARNING:' and look for a known bug of the kernel or of the driver named there. The flag only clears at the next boot; close the alert by hand once handled.",
                      opdata="Taint mask: {ITEM.LASTVALUE1}", scope="notice", manual_close=True)]))

    # --- hardware errors
    items.append(native(
        MCE, "Hardware: Machine check exceptions",
        "Machine check exceptions of all CPUs since boot (MCE line of /proc/interrupts, x86 only; no value elsewhere).",
        "hardware", js(JS_SUM, True), HEARTBEAT, delay=HW, triggers=[
            x.trigger("Hardware: Machine check exception (uncorrected hardware error)", f"{rise(MCE)}>0", "HIGH",
                      "The processor reported a hardware error that it could not correct (CPU, cache, memory or bus). Read the details with 'journalctl -k | grep -i mce' or 'ras-mc-ctl --errors' and the server's hardware log, back up, and plan the replacement of the faulty part.",
                      opdata=count, manual_close=True)]))
    items.append(native(
        THR, "Hardware: Corrected machine check interrupts",
        "Interrupts raised by corrected hardware errors on all CPUs since boot (THR line of /proc/interrupts, x86 only; no value elsewhere).",
        "hardware", js(JS_SUM, True), HEARTBEAT, delay=HW, triggers=[
            x.trigger("Hardware: Repeated corrected hardware errors (>{$LKH.CE.MAX.WARN} in {$LKH.EVENT.WINDOW})",
                      f"{rise(THR)}>{{$LKH.CE.MAX.WARN}}", "WARNING",
                      "The hardware corrects errors repeatedly, which often comes before a failure. Find the bank with 'ras-mc-ctl --errors' or 'journalctl -k | grep -i \"hardware error\"'; reseat or replace the memory module or CPU concerned.",
                      opdata=count, scope="notice", manual_close=True)]))
    cpu_hot = x.trigger_named("CPU: Hwmon temperature is high (>{$LKH.CPU.TEMP.MAX.WARN}°C for 3m)")
    cpu_crit = x.trigger_named("CPU: Hwmon temperature is critical (>{$LKH.CPU.TEMP.MAX.CRIT}°C for 3m)")
    items.append(native(
        TRM, "Hardware: CPU thermal event interrupts",
        "Thermal interrupts of all CPUs since boot, raised when a CPU reaches its limit and slows down (TRM line of /proc/interrupts, x86 only; no value elsewhere).",
        "hardware", js(JS_SUM, True), HEARTBEAT, delay=HW, triggers=[
            x.trigger("CPU: Slowed down by heat (>{$LKH.THROTTLE.MAX.WARN} thermal events in 10m)",
                      f"{rise(TRM, '10m')}>{{$LKH.THROTTLE.MAX.WARN}}", "WARNING",
                      "The CPU repeatedly reaches its thermal limit and lowers its frequency. Check fans, dust, thermal paste and room temperature. A thin laptop under full load does this normally: raise the macro there.",
                      opdata=count, scope="performance", depends=(cpu_hot, cpu_crit))]))

    # --- connection tracking
    items.append(native(
        CT_COUNT, "Network: Tracked connections",
        "Entries of the netfilter connection tracking table. No value when connection tracking is not loaded.",
        "network", OPTIONAL))
    items.append(native(
        CT_MAX, "Network: Tracked connections limit",
        "Size limit of the netfilter connection tracking table. No value when connection tracking is not loaded.",
        "network", OPTIONAL, HEARTBEAT))

    def ratio(func, limit, cmp=">", factor=""):
        return f"{func}*100{cmp}last({r(CT_MAX)})*{{$LKH.CONNTRACK.MAX.{limit}}}{factor}"

    multi = pair(
        "Network: Connection tracking table is filling up (>{$LKH.CONNTRACK.MAX.WARN}% for 5m)",
        "Network: Connection tracking table is almost full (>{$LKH.CONNTRACK.MAX.HIGH}% for 2m)", CT_COUNT,
        ratio(f"min({r(CT_COUNT)},5m)", "WARN"), ratio(f"min({r(CT_COUNT)},2m)", "HIGH"), ("WARNING", "HIGH"),
        ("New connections will be refused when the table is full. See who opens them with 'conntrack -L', and raise net.netfilter.nf_conntrack_max if the traffic is legitimate.",
         "The kernel is about to drop new connections ('nf_conntrack: table full, dropping packet'). Raise net.netfilter.nf_conntrack_max now, then look for the source of the connections with 'conntrack -L'."),
        (ratio(f"max({r(CT_COUNT)},5m)", "WARN", "<", "*0.9"), ratio(f"max({r(CT_COUNT)},2m)", "HIGH", "<", "*0.9")),
        "Entries: {ITEM.LASTVALUE1}, limit: {ITEM.LASTVALUE2}", "capacity")

    # --- alerts on items that the standard version already collects
    sin, sout = r("linux.vm.pswpin.rate"), r("linux.vm.pswpout.rate")
    multi.append(x.trigger(
        "Memory: Continuous swapping in both directions (>{$LKH.SWAP.THRASH.MIN} pages/s for 10m)",
        f"avg({sin},10m)>{{$LKH.SWAP.THRASH.MIN}} and avg({sout},10m)>{{$LKH.SWAP.THRASH.MIN}}", "AVERAGE",
        "Pages are written to swap and read back at the same time: active programs no longer fit in memory and everything slows down. Find the growing process ('ps aux --sort=-rss'), stop or limit it, or add memory.",
        opdata="In: {ITEM.LASTVALUE1}, out: {ITEM.LASTVALUE2}", scope="performance", depends=(no_fast,),
        recovery=f"avg({sin},10m)<{{$LKH.SWAP.THRASH.MIN}}*0.5 or avg({sout},10m)<{{$LKH.SWAP.THRASH.MIN}}*0.5"))
    retr, out = r("linux.tcp.retrans_segs.rate"), r("linux.tcp.out_segs.rate")
    multi.append(x.trigger(
        "TCP: Too many retransmissions (>{$LKH.RETRANS.MAX.WARN}% of sent segments for 15m)",
        f"avg({out},15m)>{{$LKH.RETRANS.MIN.SEGS}} and avg({retr},15m)*100>avg({out},15m)*{{$LKH.RETRANS.MAX.WARN}}", "WARNING",
        "Packets are being lost between this host and its peers. Check the cable, the link speed and duplex, the error counters of the network card ('ip -s link') and of the switch port, and look for a saturated link ('ss -ti').",
        opdata="Sent: {ITEM.LASTVALUE1}, retransmitted: {ITEM.LASTVALUE2}", scope="performance", depends=(no_fast,),
        recovery=f"avg({retr},15m)*100<avg({out},15m)*{{$LKH.RETRANS.MAX.WARN}}*0.6 or avg({out},15m)<{{$LKH.RETRANS.MIN.SEGS}}*0.5"))

    def on(key: str, *triggers: dict) -> None:
        x.item(key).setdefault("triggers", []).extend(triggers)

    k = "linux.udp.rcvbuf_errs.rate"
    on(k, x.trigger(
        "UDP: Datagrams lost, receive buffer too small (>{$LKH.UDP.RCVBUF.MAX.WARN}/s for 10m)",
        f"avg({r(k)},10m)>{{$LKH.UDP.RCVBUF.MAX.WARN}}", "WARNING",
        "A program receives UDP datagrams faster than it reads them (DNS, syslog, sFlow, SNMP traps, media). Find it with 'ss -uamp' (column d), then raise net.core.rmem_max and its buffer, or give it more CPU.",
        opdata="Lost: {ITEM.LASTVALUE1}", scope="performance", recovery=f"avg({r(k)},10m)<{{$LKH.UDP.RCVBUF.MAX.WARN}}*0.5", depends=(no_fast,)))
    k = "linux.softnet.time_squeeze.rate"
    drops = x.trigger_named("Softnet: Packet drops detected (>{$LKH.SOFTNET.DROPS.MAX.WARN} pkt/s)")
    on(k, x.trigger(
        "Softnet: Packet processing runs out of time (>{$LKH.SOFTNET.SQUEEZE.MAX.WARN}/s for 10m)",
        f"avg({r(k)},10m)>{{$LKH.SOFTNET.SQUEEZE.MAX.WARN}}", "WARNING",
        "The kernel often stops processing packets because its budget is used up; packet drops usually follow. Raise net.core.netdev_budget and net.core.netdev_budget_usecs, and spread the network card interrupts over more CPUs.",
        opdata="Squeezes: {ITEM.LASTVALUE1}", scope="performance", recovery=f"avg({r(k)},10m)<{{$LKH.SOFTNET.SQUEEZE.MAX.WARN}}*0.5", depends=(no_fast, drops)))
    k = "linux.kernel.entropy_avail"
    on(k, x.trigger(
        "Kernel: Entropy is low (<{$LKH.ENTROPY.MIN.WARN} bits for 5m)", f"max({r(k)},5m)<{{$LKH.ENTROPY.MIN.WARN}}", "WARNING",
        "Programs that need random numbers (TLS, SSH, key generation) may block. Kernels 5.18 and later always report 256; on older kernels install 'rng-tools' or add a virtio-rng device to the virtual machine.",
        opdata="Available: {ITEM.LASTVALUE1}", scope="performance", recovery=f"min({r(k)},5m)>{{$LKH.ENTROPY.MIN.WARN}}*1.2", depends=(no_fast,)))
    k = "linux.fs.file_nr_alloc"
    on(k, x.trigger(
        "Linux kernel telemetry: Fast data arrives with gaps for 10m",
        f"count({r(k)},5m)<{{$LKH.GAPS.MIN.COUNT}} and count({r(k)},5m:now-5m)<{{$LKH.GAPS.MIN.COUNT}} and count({r(k)},5m:now-5m)>0", "WARNING",
        "Fewer than {$LKH.GAPS.MIN.COUNT} samples arrived in each of the last two 5-minute periods, so short incidents can be missed. The host or the Zabbix server is overloaded, or the network loses packets. Check the host's load, the agent log, and the Zabbix queue.",
        opdata="Last value: {ITEM.LASTVALUE1}", recovery=f"count({r(k)},5m)>{{$LKH.GAPS.MIN.COUNT}}*1.2", depends=(no_fast,)))

    k = "linux.systemd.failed_units"
    many = x.trigger(
        "Systemd: Many failed units (>={$LKH.UNITS.FAILED.MAX} for 5m)", f"min({r(k)},5m)>={{$LKH.UNITS.FAILED.MAX}}", "HIGH",
        "Several services failed together, which points to a common cause: full or read-only disk, missing mount, network or DNS failure, broken update. List them with 'systemctl --failed' and start with the oldest one ('journalctl -b -p err').",
        opdata="Failed units: {ITEM.LASTVALUE1}", recovery=f"max({r(k)},5m)<{{$LKH.UNITS.FAILED.MAX}}", depends=(no_slow,))
    x.trigger_named("Systemd: Failed units detected")["dependencies"].append(extend.dependency(many))
    on(k, many)
    k = "linux.systemd.active_units"
    on(k, x.trigger(
        "Systemd: Units are missing (active units down by more than {$LKH.UNITS.DROP.MAX}%)",
        f"max({r(k)},30m)<avg({r(k)},1d:now-1h)*(100-{{$LKH.UNITS.DROP.MAX}})/100", "WARNING",
        "Far fewer units are active than during the previous day, although they may not be in the failed state: a target, a set of mounts or services was stopped or did not start after a boot. Compare 'systemctl list-units --state=inactive --all' with what this host should run. Closes by itself within a day if the change is intended.",
        opdata="Active units: {ITEM.LASTVALUE1}", manual_close=True, depends=(no_slow,)))

    # --- restart loops
    loop = pair(
        "Systemd: A service keeps restarting (>={$LKH.RESTARTS.MAX.AVG} times in 15m)",
        "Systemd: A service has been restarting in a loop (>={$LKH.RESTARTS.MAX.HIGH} times in 1h)", RESTARTS,
        f"{rise(RESTARTS, '15m')}>={{$LKH.RESTARTS.MAX.AVG}}", f"{rise(RESTARTS, '1h')}>={{$LKH.RESTARTS.MAX.HIGH}}", ("AVERAGE", "HIGH"),
        ("systemd restarts at least one service again and again; it is never seen in the failed state. Find it with \"systemctl show '*' --type=service -p Id,NRestarts | grep -B1 -E 'NRestarts=[1-9]'\", then read 'journalctl -u <service>'.",
         "A service has not managed to stay up for a long time, so what it provides is down. Find it with \"systemctl show '*' --type=service -p Id,NRestarts | grep -B1 -E 'NRestarts=[1-9]'\", then read 'journalctl -u <service>'."),
        (f"{rise(RESTARTS, '15m')}=0", f"{rise(RESTARTS, '15m')}=0"), "Restarts since boot: {ITEM.LASTVALUE1}", "availability")
    for t in loop:
        t.setdefault("dependencies", []).append(extend.dependency(no_slow))
    loop.append(x.trigger(
        "Linux kernel telemetry: Restart loops are not monitored (collector too old)", f"nodata({r(RESTARTS)},{{$LKH.RESTARTS.NODATA}})=1", "INFO",
        "The collector on this host does not send systemd_restarts_total, so a service that restarts in a loop is not seen. Install files/linux-telemetry.sh of the extended alerts version, or close this alert by hand.",
        opdata="Last value: {ITEM.LASTVALUE1}", scope="notice", manual_close=True, depends=(no_slow,)))
    items.append({
        "uuid": x.uid(f"item/{RESTARTS}"), "name": "Systemd: Automatic service restarts", "type": "DEPENDENT", "key": RESTARTS, "delay": "0",
        "history": "{$LKH.HISTORY.SLOW}", "trends": "{$LKH.TRENDS}",
        "description": "Sum of the automatic restarts (NRestarts) of all loaded services. It goes down when a service is unloaded or reset. Needs the collector of the extended alerts version; no value with an older one.",
        "preprocessing": [{"type": "JSONPATH", "parameters": ["$.systemd_restarts_total"], "error_handler": "DISCARD_VALUE"}, HEARTBEAT],
        "master_item": {"key": SLOW_MASTER}, "tags": [{"tag": "component", "value": "os"}], "triggers": loop})

    # --- discovered sensors: other chips too hot, NVMe drive gone
    temps = next(d for d in x.tpl["discovery_rules"] if d["key"] == "linux.telemetry[temp.discovery]")
    sensor = temps["item_prototypes"][0]
    # By default Zabbix disables an object as soon as the discovery no longer returns it: the alert on a lost
    # drive would be switched off by the loss itself. "lifetime" (7d) still deletes what stays lost.
    # The other rules keep the default: none of their alerts is about something that disappears.
    temps["enabled_lifetime_type"] = "DISABLE_NEVER"
    limit = '{$LKH.SENSOR.TEMP.MAX:"{#TEMP.ID}"}'
    sensor["trigger_prototypes"] = [
        x.trigger("Temperature: {#TEMP.CHIP} {#TEMP.LABEL} is too hot", f"min({r(sensor['key'])},10m)>{limit}", "AVERAGE",
                  "This sensor (memory module, network card, GPU, chipset, controller) stayed above its limit for 10 minutes. Check the airflow around the part, the fans and the room temperature; a hot network card or memory module causes errors before it fails.",
                  opdata="Now: {ITEM.LASTVALUE1}, limit: " + limit + "°C", scope="performance", recovery=f"max({r(sensor['key'])},5m)<{limit}-5", manual_close=True, depends=(no_slow,)),
        x.trigger("NVMe: {#TEMP.CHIP} {#TEMP.LABEL} no longer answers", f"nodata({r(sensor['key'])},{{$LKH.NVME.NODATA}})=1", "AVERAGE",
                  "The temperature of this NVMe drive was read before and no longer is: the drive may have dropped off the PCIe bus. Check 'nvme list' and 'journalctl -k | grep -i nvme' before anything is written, and back up. If the drive was removed on purpose, close the alert by hand; Zabbix deletes the sensor after 7 days.",
                  opdata="Last value: {ITEM.LASTVALUE1}", manual_close=True, depends=(no_slow,))]

    def override(step: int, name: str, regex: str, target: str, negate: bool = False) -> dict:
        cond = {"macro": "{#TEMP.ID}", "value": regex} | ({"operator": "NOT_MATCHES_REGEX"} if negate else {}) | {"formulaid": "A"}
        return {"name": name, "step": str(step), "filter": {"conditions": [cond]},
                "operations": [{"operationobject": "TRIGGER_PROTOTYPE", "operator": "LIKE", "value": target, "discover": "NO_DISCOVER"}]}

    temps["overrides"] = [
        override(1, "CPU and NVMe have their own temperature alerts", "^(coretemp|k10temp|zenpower|acpitz|nvme)_", "is too hot"),
        override(2, "Only NVMe drives are expected to answer all the time", "^nvme_", "no longer answers", negate=True)]

    # --- discovered hardware
    def rule(key, name, description, code, prototypes):
        return {"uuid": x.uid(f"discovery/{key}"), "name": name, **x.agent_type(), "key": key, "delay": "1h", "lifetime": "7d",
                "description": description, "item_prototypes": prototypes, "preprocessing": [js(code)]}

    node = 'vfs.file.contents["/sys/devices/system/node/node{#NODE}/meminfo"]'
    x.tpl["discovery_rules"].append(rule(
        NODES_KEY, "NUMA nodes discovery",
        "Discovers NUMA nodes. Finds nothing on hosts with a single node, where the usual memory alerts are enough.", JS_NODES, [native(
            node, "NUMA node {#NODE}: Allocatable memory",
            "Memory that this node can still provide: free, file cache and reclaimable slab, in % of the node (/sys/devices/system/node/node{#NODE}/meminfo).",
            "memory", js(JS_NODE), unit="%", decimals=True, proto=True, triggers=pair(
                "NUMA node {#NODE}: Little memory left (<{$LKH.NUMA.AVAIL.MIN.WARN:\"{#NODE}\"}% for 10m)",
                "NUMA node {#NODE}: Almost no memory left (<{$LKH.NUMA.AVAIL.MIN.HIGH:\"{#NODE}\"}% for 2m)", node,
                f'max({r(node)},10m)<{{$LKH.NUMA.AVAIL.MIN.WARN:"{{#NODE}}"}}', f'max({r(node)},2m)<{{$LKH.NUMA.AVAIL.MIN.HIGH:"{{#NODE}}"}}',
                ("WARNING", "HIGH"),
                ("One NUMA node is nearly full even if the host still has free memory. A program or virtual machine bound to this node ('numactl --membind', numatune strict) cannot use the other nodes. Check 'numastat -m' and 'numastat -p <process>'. If a large virtual machine is meant to fill the node, lower the macro for this node.",
                 "The kernel is about to kill a process if a program bound to this node asks for memory, even while other nodes have room. Move or stop a program on this node, or replace the strict binding with a preferred one ('numastat -m')."),
                (f'min({r(node)},5m)>{{$LKH.NUMA.AVAIL.MIN.WARN:"{{#NODE}}"}}*1.25', f'min({r(node)},5m)>{{$LKH.NUMA.AVAIL.MIN.HIGH:"{{#NODE}}"}}*1.25'),
                "Allocatable: {ITEM.LASTVALUE1}", "capacity"))]))

    ue, ce = (f'vfs.file.contents["/sys/devices/system/edac/mc/{{#MC}}/{f}_count"]' for f in ("ue", "ce"))
    x.tpl["discovery_rules"].append(rule(
        EDAC_KEY, "ECC memory controllers discovery",
        "Discovers the memory controllers known to the kernel EDAC driver. Finds nothing without ECC memory or in a virtual machine.", JS_EDAC, [
            native(ue, "ECC {#MC}: Uncorrected memory errors", "Memory errors that ECC could not correct, since boot.", "hardware", HEARTBEAT, delay=HW, proto=True, triggers=[
                x.trigger("ECC {#MC}: Uncorrected memory error", f"{rise(ue)}>0", "HIGH",
                          "A memory module returned wrong data that ECC could not repair: data may be corrupted. Find the module with 'ras-mc-ctl --errors' or the server's hardware log and replace it soon.",
                          opdata=count, manual_close=True)]),
            native(ce, "ECC {#MC}: Corrected memory errors", "Memory errors corrected by ECC, since boot.", "hardware", HEARTBEAT, delay=HW, proto=True, triggers=[
                x.trigger("ECC {#MC}: Repeated corrected memory errors (>{$LKH.CE.MAX.WARN} in {$LKH.EVENT.WINDOW})", f"{rise(ce)}>{{$LKH.CE.MAX.WARN}}", "WARNING",
                          "ECC corrects errors repeatedly on this controller. A rare error is normal; a steady flow announces a failing module. Find it with 'ras-mc-ctl --errors', reseat it, and replace it if errors continue.",
                          opdata=count, scope="notice", manual_close=True)])]))

    def aer(kind: str) -> str:
        return f'vfs.file.contents["{{#AER.PATH}}/aer_rootport_total_err_{kind}"]'

    def port(kind, label, prio, expr_limit, title, text, scope="availability"):
        return native(aer(kind), f"PCIe {{#AER.PORT}}: {label}", f"{label} reported to this root port since boot (AER counter aer_rootport_total_err_{kind}).",
                      "hardware", HEARTBEAT, delay=HW, proto=True, triggers=[
                          x.trigger(f"PCIe {{#AER.PORT}}: {title}", f"{rise(aer(kind))}>{expr_limit}", prio, text, opdata=count, scope=scope, manual_close=True)])

    x.tpl["discovery_rules"].append(rule(
        AER_KEY,
        "PCIe root ports discovery",
        "Discovers PCIe root ports with Advanced Error Reporting handled by the kernel. One root port counts the errors of all devices behind it.", JS_AER, [
            port("fatal", "Fatal errors", "HIGH", "0", "Fatal bus error",
                 "A PCIe link failed; the device behind this port (disk controller, network card, GPU) may be lost. Find it with 'lspci -t' and 'journalctl -k | grep -i aer', check that its service still works, then reseat or replace the card."),
            port("nonfatal", "Non-fatal errors", "AVERAGE", "0", "Uncorrected bus error",
                 "A PCIe transfer was lost although the link still works. Find the device with 'lspci -t' and 'journalctl -k | grep -i aer'; reseat the card, check its cooling, and update its firmware if it happens again."),
            port("cor", "Corrected errors", "WARNING", '{$LKH.AER.COR.MAX.WARN:"{#AER.PORT}"}',
                 "Repeated corrected bus errors (>{$LKH.AER.COR.MAX.WARN:\"{#AER.PORT}\"} in {$LKH.EVENT.WINDOW})",
                 "The PCIe link corrects many errors, which costs performance and points to a poor contact, a riser cable or a signal problem. Find the device with 'journalctl -k | grep -i aer', reseat it, or lower the link speed.", "notice")]))

    x.export["triggers"] = multi
    x.tpl["macros"] += [{"macro": "{$LKH." + n + "}", "value": v, "description": d} for n, v, d in MACROS]
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] = (
        "Extended alerts version of \"" + x.host.removesuffix(" " + extend.SUFFIX) + "\": same items and same keys, more alerts.\n"
        "Link this version OR the standard one to a host, never both (duplicate keys).\n\n"
        "Added alerts: processes killed for lack of memory, swap, memory stalls, NUMA node full, storage hangs, kernel errors, machine checks, ECC memory, PCIe errors, heat, connection tracking, TCP and UDP losses, services that fail together or restart in a loop, missing or irregular data.\n"
        "The added items use native agent keys (vfs.file.*, vfs.dir.get) and need no change on the host. Only the restart loop alerts need files/linux-telemetry.sh of this version.\n"
        "In a container, /proc and /sys show the host's memory kills, NUMA nodes and hardware: use the standard version there and this one on the host.\n\n"
        "Author: technomagniaque\nLicense: MIT\nTemplate version: " + VERSION + "\n")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
