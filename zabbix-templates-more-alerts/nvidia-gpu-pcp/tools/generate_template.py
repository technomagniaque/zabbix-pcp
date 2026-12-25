#!/usr/bin/env python3
"""Build the extended alerts version of the NVIDIA GPU templates from the standard ones (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

No item is added. The card is often in a computer that is switched off, asleep, or that cuts its card to save energy: every alert about
missing values needs proof that the collector is running, and every duration is counted in values really received.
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
FILES = ["template_nvidia_gpu_pcp_agent2.yaml", "template_nvidia_gpu_pcp_agent2_active.yaml"]
G, RULE = "{#GPU.INST}", "nvidiasmi.gpu.discovery"
HOST, CARD = "NVIDIA GPU", "NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME})"
BEST = "720h:now/h"

MACROS = [
    ("CARD.ALWAYS.ON", "0", "0 - the computer may cut its card to save energy: a card that is not there raises nothing. 1 - desktop or server: no card at all raises a High alert."),
    ("DOWN.TIME", "2m", "Time without any fresh sample of nvidia-smi before the alert."),
    ("NODATA.VALUES", "2m", "Time without the values of the module, or without the temperature of a card, while the rest still answers, before the alert."),
    ("NODATA.SLOW", "5m", "Time without slow values, while the fast ones arrive, before the alert."),
    ("RESTARTS.MAX", "5", "Warning threshold for the number of times nvidia-smi was started again within 1 hour."),
    ("SAMPLE.AGE.WARN", "2", "Warning threshold for the usual age of a sample, in seconds. It is about half a second with one reading per second; raise it if loop_ms is longer than 1000."),
    ("FAN.TEMP.MIN", "70", "Core temperature (°C) above which the fan must turn. Many cards stop it on purpose below 50-60 °C. Accepts the GPU UUID as context."),
    ("HEAT.PCT", "80", "Warning threshold for the share of the last 15 minutes during which heat has slowed the card down, in %. Accepts the GPU UUID as context."),
    ("BRAKE.TIME", "2m", "Period of which the hardware power brake or slowdown must take at least half before the alert. Accepts the GPU UUID as context."),
    ("BUSY.MIN", "90", "The clock of a card is judged only when the card is busier than this, in %."),
    ("CLOCK.PCT.MIN", "40", "Warning threshold for the clock of a busy card, in % of its highest clock. Accepts the GPU UUID as context."),
]


def m(name: str, context: str = "") -> str:
    return "{$NVGPU." + name + (f':"{context}"' if context else "") + "}"


def build(filename: str) -> dict:
    x = extend.Extended("nvidia-gpu-pcp", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    rule = next(d for d in x.tpl["discovery_rules"] if d["key"] == RULE)
    nodes = {i["key"]: i for i in x.tpl["items"] + rule["item_prototypes"]}
    last1, last2, last3 = ("{ITEM.LASTVALUE%d}" % n for n in (1, 2, 3))
    fast, slow = m("FAST.INTERVAL"), m("SLOW.INTERVAL")

    def r(key: str) -> str:
        if f"nvidiasmi.{key}" not in nodes:
            raise KeyError(key)
        return x.ref(f"nvidiasmi.{key}")

    def card(key: str) -> str:
        return r(f"gpu.{key}[{G}]")

    def standard() -> dict[str, dict]:
        return {t["name"]: t for i in nodes.values() for t in i.get("triggers", []) + i.get("trigger_prototypes", [])}

    old = standard()

    def alert(name: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        proto = name.startswith(CARD)
        used = re.findall(re.escape(f"/{x.host}/") + r"((?:[^\[,)]|\[[^\]]*\])+)", expression + (kw.get("recovery") or ""))
        t = x.trigger(name, expression, priority, text, opdata=last, **kw)
        home = nodes[used[0]] if len(set(used)) == 1 else rule if proto else x.export
        home.setdefault("trigger_prototypes" if proto else "triggers", []).append(t)
        return t

    def correct(name: str, expression: str = "", recovery: str = "", text: str = "", opdata: str = "", depends: tuple = ()) -> dict:
        """Change an alert of the standard version; the reason is in differences.yaml."""
        t = old[name]
        t["expression"] = expression or t["expression"]
        if recovery:
            t |= {"recovery_mode": "RECOVERY_EXPRESSION", "recovery_expression": recovery}
        t["description"] += text and f" {text}"
        t["opdata"] = opdata or t["opdata"]
        if depends:
            t["dependencies"] = t.get("dependencies", []) + [extend.dependency(d) for d in depends]
        return t

    def absent(ref: str, window: str) -> str:
        """For a recovery expression. Zabbix evaluates it even while the alert is closed: a value that a card does not have would make the alert
        unknown, whatever the guards of the problem expression."""
        return f"count({ref},{window})=0"

    ok, up, present, age = r("collector.pmcd.ok"), r("collector.up"), r("collector.gpu_present"), r("collector.age")
    restarts, message = r("collector.restarts"), r("collector.last_error")

    # --- Collector. A message that nvidia-smi repeats tells the cause: these two alerts hide the general one. They also read the fast source,
    # so that they close when the card answers again even if the slow one has stopped: an alert left open would hide the general one.
    pmcd = correct(f"{HOST}: pmcd unreachable by Agent 2 plugin", f"max({ok},2m)=0 and count({ok},2m)*{fast}>=60",
                   text="The cards are not watched meanwhile. Look at systemctl status pmcd and at /var/log/pcp/pmcd/pmcd.log. If pmcd is running, check that the .metrics files are in /etc/zabbix/pcp-profiles/ and readable by the agent.")

    def said(pattern: str, window: str = "2m") -> str:
        return f'count({message},{window},"iregexp","{pattern}")'

    lost = alert(f"{HOST}: A card has stopped answering its driver", f"{said('is lost|fallen off|device handle')}*{slow}>=60 and last({up})=0", "HIGH",
                 "nvidia-smi says that a card is lost: it has fallen off the PCIe bus, and what was running on it is dead. Save your work and restart the computer. Look for Xid in dmesg (79 = fallen off the bus). If it happens again, check the power cables of the card, its seat in the slot, the power supply, the temperature and any overclocking.",
                 f"Message: {last1}", recovery=f"last({up})=1 or {said('is lost|fallen off|device handle')}=0", depends=(pmcd,))
    mismatch = alert(f"{HOST}: Driver was updated without a restart of the computer", f"{said('version mismatch')}*{slow}>=60 and last({up})=0", "AVERAGE",
                     "The programs of the driver are newer than the module in the kernel. What was already running goes on, but no new program can use the card, and the card is no longer watched. Restart the computer. If the message comes back, the module was not built for this kernel: look at dkms status.",
                     f"Message: {last1}", recovery=f"last({up})=1 or {said('version mismatch')}=0", depends=(pmcd,))
    period = m("DOWN.TIME")
    # min(): when a cut card comes back, last() could see gpu_present=1 just before collector.up=1.
    down = correct(f"{HOST}: nvidiasmi PMDA collector down or no GPU present",
                   f"last({ok})=1 and max({up},{period})=0 and count({up},{period})*{fast}>={period}/2 and (min({present},{period})=1 or {m('CARD.ALWAYS.ON')}=1)",
                   text="When the driver answers that there is no card at all, this alert needs {$NVGPU.CARD.ALWAYS.ON} = 1, because a laptop cuts its card on purpose. Run nvidia-smi by hand: if it does not come back, the card or its driver hangs. Look for Xid and NVRM in dmesg, then at the item \"Collector last error\" and at /var/log/pcp/pmcd/nvidiasmi.log.",
                   depends=(lost, mismatch))
    stale = correct(f"{HOST}: nvidiasmi PMDA sample data stale", old[f"{HOST}: nvidiasmi PMDA sample data stale"]["expression"] + f" and last({up})=1")
    correct(f"{HOST}: persistent nvidia-smi process restarted", f"change({restarts})>0 and min({present},1m)=1")

    def running(source: str, window: str) -> str:
        """nodata() is also evaluated while the computer is off: these values prove that it is running, and for long enough."""
        return f'nodata({source},1m)=0 and count({source},{window},"eq","1")*{fast}>={window}/2'

    window = m("NODATA.VALUES")
    blind = alert(f"{HOST}: Values are missing although pmcd answers", f"nodata({up},{window})=1 and {running(ok, window)}", "AVERAGE",
                  "The nvidiasmi module of pmcd has stopped or is not installed: no card is watched. Look at /var/log/pcp/pmcd/nvidiasmi.log, then run ./Install as root in /var/lib/pcp/pmdas/nvidiasmi/. If this computer no longer has an NVIDIA card, unlink the template.",
                  f"Last state of the collector: {last1}")
    window = m("NODATA.SLOW")
    alert(f"{HOST}: Slow values stopped arriving (nothing for {window})", f"nodata({restarts},{window})=1 and {running(up, window)}", "AVERAGE",
          "Fast values still arrive, but memory errors (ECC), the messages of nvidia-smi, power limits and highest clocks are no longer watched. Check that nvidiasmi-slow.metrics is in /etc/zabbix/pcp-profiles/ and readable by the agent.",
          f"Last number of restarts: {last1}", depends=(blind,))
    limit = m("RESTARTS.MAX")
    alert(f"{HOST}: nvidia-smi keeps stopping (>={limit} times in 1h)",
          f'last({restarts})-min({restarts},1h)>={limit} and last({restarts})-min({restarts},30m)>0 and min({present},1m)=1 and count({up},1h,"eq","0")*{fast}<120', "WARNING",
          "Each stop is too short for the other alerts, but nvidia-smi does not last. The driver or a card is unstable. Look for Xid and NVRM in dmesg, and at the item \"Collector last error\".",
          f"Restarts since the start of the module: {last1}", recovery=f"last({restarts})-min({restarts},30m)=0", depends=(down, lost, mismatch))
    limit = m("SAMPLE.AGE.WARN")
    alert(f"{HOST}: nvidia-smi answers slowly (sample usually older than {limit}s for 10m)",
          f"percentile({age},10m,50)>{limit} and max({age},10m)<=30 and count({age},10m)*{fast}>=480", "WARNING",
          "The driver needs several seconds to read its cards. It often does so before a card hangs. Look for Xid and NVRM in dmesg. If the computer has many cards, or if loop_ms is long in nvidiasmi.conf, raise the limit.",
          f"Age of the sample: {last1}", scope="performance", recovery=f"percentile({age},5m,50)<=0.75*{limit}", depends=(down, stale))

    # --- Card: lost, silent
    index, temp, util, clock = card("index"), card("temperature.gpu"), card("utilization.gpu"), card("clocks.graphics")
    gone = correct(f"{CARD}: GPU disappeared from nvidia-smi",
                   f"nodata({index},{m('NODATA.TIME')})=1 and nodata({up},1m)=0 and min({up},1m)=1 and count({up},1m)*{fast}>=45 and count({card('uuid')},1d)>0",
                   text="Another card still answers. Look for Xid in dmesg (79 = fallen off the bus), then check the power cables of the card and its seat. If you removed it on purpose, such as an external card, the alert closes after one day: disable it for a card that you often unplug.",
                   opdata=f"Last index: {last1}")
    base = (down, pmcd)
    window = m("NODATA.VALUES")
    alert(f"{CARD}: Card answers but no longer gives its temperature",
          f"nodata({temp},{window})=1 and nodata({index},30s)=0 and count({index},{window})*{fast}>=0.75*{window} and trendcount({temp},24h:now/h)>0", "AVERAGE",
          "nvidia-smi shows ERR! or Unknown Error instead of a value: the card is hanging or failing, and nothing warns about its heat any more. Stop what is using it and restart the computer. Look for Xid in dmesg.",
          f"Last temperature: {last1}", depends=(gone, *base))

    # --- Card: heat. A first reading, alone in its window, is both its minimum and its maximum: the count prevents an alert at a start.
    start = m("FAN.TEMP.MIN", G)
    fan = card("fan_speed")
    stopped = alert(f"{CARD}: Fan is stopped although the card is hot (>{start}°C for 3m)", f"max({fan},3m)=0 and min({temp},3m)>{start} and count({fan},3m)*{fast}>=150", "HIGH",
                    "At this temperature the fan must turn. Stop what is using the card. Look for a manual fan control left at 0 (nvidia-settings, GreenWithEnvy, CoolerControl) and set it back to automatic. If this card starts its fan later, raise the limit for it.",
                    f"Fan: {last1}, temperature: {last2}", scope="performance", recovery=f"{absent(fan, '10m')} or last({fan})>0 or max({temp},3m)<={start}-5", depends=base)
    for what, item, macro in (("Core", temp, "TEMP"), ("Memory", card("temperature.memory"), "MEM_TEMP")):
        for word, level in (("critical", "CRIT"), ("elevated", "WARN")):
            value = m(f"{macro}.{level}")
            correct(f"{CARD}: {what} temperature {word} (>{value} °C)", f"min({item},1m)>{value} and count({item},1m)*{fast}>=45", f"max({item},1m)<={value}-3",
                    "Stop what is using the card if it keeps rising, then check the fans, the dust and the space around the card." if level == "CRIT"
                    else "Check the fans, the dust and the space around the card. Many laptops reach this temperature in games: raise the limit for them.",
                    depends=(stopped,) if (macro, level) == ("TEMP", "WARN") else ())
    for word, level in (("critical", "CRIT"), ("high", "WARN")):
        value = m(f"VRAM.{level}")
        correct(f"{CARD}: VRAM usage {word} (>{value}%)", recovery=f"max({card('memory.used.pct')},1m)<={value}-2",
                text="The next program that asks for video memory may fail. nvidia-smi shows who uses it.")
    hot, sw_hot, brake, hw, cap = (card(f"throttle.{k}") for k in ("hw_thermal_slowdown", "sw_thermal_slowdown", "hw_power_brake_slowdown", "hw_slowdown", "sw_power_cap"))
    halved = correct(f"{CARD}: Thermal throttling active", f"sum({hot},1m)*{fast}>=15", f"max({hot},5m)=0",
                     "This is the protection of the hardware itself: the clocks are divided by two or more because the card is too hot. Stop what is using it, then check the fans, the dust and the thermal paste.",
                     f"Hardware thermal slowdown: {last1}, 0 - no, 1 - yes")
    share = m("HEAT.PCT", G)
    names = {k: old[f"{CARD}: Core temperature {w} (>{m(f'TEMP.{k}')} °C)"] for w, k in (("critical", "CRIT"), ("elevated", "WARN"))}
    alert(f"{CARD}: Slowed down by heat (>={share}% of the last 15m)", f"avg({sw_hot},15m)*100>={share} and count({sw_hot},15m)*{fast}>=720", "WARNING",
          "The driver lowers the clocks to stay under the highest temperature allowed for this card. Nothing is in danger, but the card is slower than it should be. Check the fans, the dust and the space around the card. This is normal for a thin laptop in a long game: raise the limit for it, or set 101 to disable the alert.",
          f"Slowed down by heat: {last1}, 0 - no, 1 - yes", scope="performance", recovery=f"avg({sw_hot},5m)*100<{share}/2", depends=(halved, names["CRIT"], names["WARN"], stopped, *base))

    # --- Card: power and clocks
    period = m("BRAKE.TIME", G)
    braked = correct(f"{CARD}: Hardware power brake / slowdown active",
                     f"(avg({brake},{period})>=0.5 or (avg({hw},{period})>=0.5 and max({hot},{period})=0)) and count({brake},{period})*{fast}>=0.75*{period}",
                     f"{absent(brake, '5m')} or {absent(hw, '5m')} or (avg({brake},5m)<0.1 and avg({hw},5m)<0.1)",
                     "The clocks are divided by two or more, and not because of heat: the power supply of the computer asks for it, or the card draws too much. Check the power cables of the card, the power supply, and the charger of a laptop.",
                     f"Power brake: {last1}, hardware slowdown: {last2}, 0 - no, 1 - yes")
    correct(f"{CARD}: Sustained software power-cap throttling", f"min({cap},5m)=1 and count({cap},5m)*{fast}>=240")
    busy, percent, top = m("BUSY.MIN"), m("CLOCK.PCT.MIN", G), card("clocks.max_graphics")
    working = f"avg({util},10m)>{busy} and count({util},10m)*{fast}>=480 and count({top},10m)>0"

    def flagged(item: str) -> str:
        """Seconds of the last 10 minutes with this flag. count() gives 0 when the card does not have it, avg() would make the alert unknown."""
        return f'count({item},10m,"eq","1")*{fast}'

    back = f"{absent(top, '10m')} or max({clock},10m)*100>={percent}*last({top}) or max({util},10m)<{busy}/2"
    alert(f"{CARD}: Power limit holds the card far below its clock (<{percent}% for 10m)",
          f"{working} and avg({clock},10m)*100<{percent}*last({top}) and {flagged(cap)}>=480 and {flagged(sw_hot)}<300 and {flagged(hw)}<300", "WARNING",
          "Being at the power limit is normal for a busy card; being this slow is not. Compare power.limit and power.default_limit in nvidia-smi -q -d POWER: the limit may have been left too low. A laptop on battery or with a small charger does this too: raise or lower the threshold for it.",
          f"Load: {last1}, highest clock: {last2}, clock: {last3}", scope="performance", recovery=back, depends=(halved, braked, *base))
    alert(f"{CARD}: Clock stays low although the card is busy (<{percent}% for 10m)",
          f"{working} and max({clock},10m)*100<{percent}*last({top}) and {flagged(cap)}<300 and {flagged(sw_hot)}<300 and {flagged(hw)}<300", "WARNING",
          "The card works, but slowly, and gives no reason such as heat or power. It is often stuck in a low power state after a sleep or a driver error: restart the computer. If it stays slow, look for clocks that were locked by hand (nvidia-smi -rgc removes the lock).",
          f"Load: {last1}, highest clock: {last2}, clock: {last3}", scope="performance", recovery=back, depends=(halved, braked, *base))
    lanes, gen = card("pcie.width_current"), card("pcie.gen_current")
    alert(f"{CARD}: PCIe link is slower than before",
          f"(max({lanes},30m)<trendmax({lanes},{BEST}) or max({gen},30m)<trendmax({gen},{BEST})) and trendcount({lanes},{BEST})>=24 and trendcount({gen},{BEST})>=24 and count({util},30m,\"ge\",\"50\")*{fast}>=300", "WARNING",
          "The card has worked for a while and its link never came back to the best lanes or generation of the last 30 days. An idle link slows down on purpose, a busy one does not. Switch the computer off, seat the card again and check the riser. If you moved the card or changed the BIOS on purpose, the alert closes once the old values are more than 30 days old: disable it until then.",
          f"Lanes: {last1}, generation: {last2}", scope="performance", recovery=f"trendcount({lanes},{BEST})=0 or trendcount({gen},{BEST})=0 or (max({lanes},30m)>=trendmax({lanes},{BEST}) and max({gen},30m)>=trendmax({gen},{BEST}))", depends=base)

    # --- Card: memory errors
    corrected, mode = card("ecc.corrected_volatile"), card("ecc.mode")
    correct(f"{CARD}: Corrected ECC errors increasing", f"last({corrected})-min({corrected},1h)>{m('ECC.CORR.WARN')}",
            text="They are counted over one hour here. The data is still right, but such errors often come before uncorrectable ones: plan a test of the card.")
    alert(f"{CARD}: ECC memory protection has been switched off", f'last({mode})="Disabled" and count({mode},1d,"like","Enabled")>0', "WARNING",
          "The card still had this protection less than a day ago. Without it, a memory error gives wrong results and nothing tells you. If nobody did it on purpose, run nvidia-smi -e 1 as root, then restart the computer. The alert closes after one day.",
          f"ECC: {last1}", scope="notice", depends=base)

    # A dependency repeats the expressions of its alert: write them again now that they are corrected.
    extra = x.export.get("triggers", []) + rule.get("trigger_prototypes", [])
    final = standard() | {t["name"]: t for t in extra}
    for t in final.values():
        if "dependencies" in t:
            t["dependencies"] = [extend.dependency(final[d["name"]]) for d in t["dependencies"]]
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
