#!/usr/bin/env python3
"""Build the extended alerts version of the NUT energy template from the standard one (see ../../tools/extend.py).

    python3 -B tools/generate_template.py [--check]

No item is added: every alert reads values that the contract file already gives.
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
FILES = ["template_nut_energy_zabbix_agent.yaml"]
P = "NUT Energy: "
# The producer writes null for these when the reference server cannot be read, and for one minute after midnight.
HOUR = {1: "1h:now/h", 2: "1h:now/h-1h"}  # the last full hour and the one before
WEEK = "168h:now/h-2h"  # the 7 days before them
NULLABLE = ("power.server", "power.others", "power.avg.day")

MACROS = [
    ("MISSING.TIME", "10m", "Time without a value that the contract file should contain, before the alert. Keep it well above {$NUT.ENERGY.HEARTBEAT}."),
    ("GAPS.MAX", "15m", "Warning threshold for the time that was not counted within 1 day."),
    ("RESET.MIN", "1", "Smallest fall of the cumulative energy, in kWh, that counts as a reset."),
    ("CALIBRATION.POINTS.MIN", "1440", "Number of calibration points (1 per minute) after which the calibration should have succeeded."),
    ("UNCERTAINTY.MAX", "20", "Information threshold for the uncertainty of the total power once calibrated, in % of this power."),
    ("POWER.RISE.MAX", "30", "Warning threshold for the total power above its average of 7 days, in %."),
    ("OTHERS.RISE.MAX", "50", "Warning threshold for the power of the other devices above its average of 7 days, in %."),
    ("OTHERS.DROP.MAX", "50", "Warning threshold for the power of the other devices under its average of 7 days, in %."),
    ("MONTH.RISE.MAX", "20", "Warning threshold for the average power of this month above the one of last month, in %."),
    ("COST.PROJECTED.MAX", "0", "Budget of a month in {$NUT.ENERGY.CURRENCY}, compared with the projected cost at the tier 2 rate. 0 disables the alert."),
]


def m(name: str) -> str:
    return "{$NUT.ENERGY." + name + "}"


def check_windows(expression: str) -> None:
    """Zabbix imports 7d:now/h but never evaluates it: the unit of the period must not be larger than the one of the shift."""
    units = "hdwMy"
    for window, period, shift in re.findall(r"(\d+([hdwMy]):now/([hdwMy]))", expression):
        if units.index(period) > units.index(shift):
            raise ValueError(f"{window}: write the period in {shift}")


def has(item: str, window: str) -> str:
    """1 if there are trends in this window. Before a trendavg(), it keeps the trigger known when there are none, also in a recovery
    expression: Zabbix evaluates it even when the alert is closed."""
    return f"trendcount({item},{window})>0"


def build(filename: str) -> dict:
    x = extend.Extended("nut-energy", filename)
    x.tpl["vendor"]["version"] = VERSION
    x.tpl["description"] += "\nExtended alerts version: link it instead of the standard template, never with it."
    x.tpl["macros"] += [{"macro": m(k), "value": v, "description": d} for k, v, d in MACROS]
    items = {i["key"]: i for i in x.tpl["items"]}
    last1, last2, last3 = ("{ITEM.LASTVALUE%d}" % n for n in (1, 2, 3))

    for key in NULLABLE:  # without this step, "null" makes the item unsupported
        items[f"nut.energy.{key}"]["preprocessing"].insert(1, {"type": "NOT_MATCHES_REGEX", "parameters": ["^null$"], "error_handler": "DISCARD_VALUE"})

    def r(key: str) -> str:
        if f"nut.energy.{key}" not in items:
            raise KeyError(key)
        return x.ref(f"nut.energy.{key}")

    def alert(name: str, expression: str, priority: str, text: str, last: str, **kw) -> dict:
        check_windows(expression + (kw.get("recovery") or ""))
        t = x.trigger(P + name, expression, priority, text, opdata=last, **kw)
        used = set(re.findall(re.escape(f"/{x.host}/") + r"([\w.]+)", expression + (kw.get("recovery") or "")))
        home = items[used.pop()] if len(used) == 1 else x.export
        home.setdefault("triggers", []).append(t)
        return t

    no_data, stale, failed = (x.trigger_named(P + n) for n in ("No data from contract file", "Contract file is stale", "Calculation error"))
    ok, total, server, others, doubt = r("ok"), r("power.total"), r("power.server"), r("power.others"), r("power.uncertainty")
    calibrated, points, scale = (r(f"calibration.{k}") for k in ("state", "points", "scale"))
    cumulative, gaps, month, budget = r("kwh.total.cumulative"), r("gaps"), r("power.avg.month"), r("cost.projected.tier2")

    # --- Is everything measured and counted?
    missing = m("MISSING.TIME")
    alert(f"Contract file is incomplete (values missing for {missing})",
          f"min({ok},{missing})=1 and nodata({ok},{m('NODATA.TIME')})=0 and "
          f"(nodata({total},{missing})=1 or nodata({cumulative},{missing})=1 or nodata({budget},{missing})=1)", "AVERAGE",
          "The file is read and says that all is well, but the total power, the cumulative energy or the projected cost is no longer in it: the graphs have stopped without any error. The program that writes it was probably updated and renamed fields. Compare the file with the contract of the template (CONTRAT.md), then correct the program.",
          f"Status: {last1}, total: {last2}, energy: {last3}", depends=(no_data, failed))
    alert(f"Reference server power is no longer measured (for {missing})",
          f"nodata({server},{missing})=1 and nodata({server},7d)=0 and nodata({total},{missing})=0", "WARNING",
          "The total is still counted, but not the share of the server nor the one of the other devices, and the calibration no longer learns. The server is off, or its power sensor cannot be read: ask NUT for it with upsc. If the server was removed on purpose, close the problem by hand; it also closes after 7 days.",
          f"Last server power: {last1}, total: {last2}", manual_close=True, depends=(no_data, stale))
    # Trends and not history in all long windows: these values change every second and would fill the value cache of the server.
    alert(f"Energy was not counted for more than {m('GAPS.MAX')} within a day",
          f"trendcount({gaps},24h:now/h)>0 and last({gaps})-trendmin({gaps},24h:now/h)>{m('GAPS.MAX')}", "WARNING",
          "The program that integrates the power was too slow or was suspended, so the energy and the cost of the day are too low. Look at the load of the host and at the journal of the energy service. Slow answers of a NUT server are a frequent reason. Closes one day after the gaps.",
          f"Total of the gaps: {last1}", scope="performance", manual_close=True)
    alert("Energy counters went back (saved counters lost)",
          f"trendcount({cumulative},24h:now/h)>0 and trendmax({cumulative},24h:now/h)-last({cumulative})>{m('RESET.MIN')}", "WARNING",
          "The cumulative energy is lower than before: the program did not find its saved counters again, so the energy and the cost of the day and of the month are too low. Check that its state file exists and can be written, and that its disk is not full, or it will happen again at the next restart. Closes after one day.",
          f"Cumulative energy: {last1}", manual_close=True)

    # --- Can the figures be trusted?
    wanted = m("CALIBRATION.POINTS.MIN")
    alert(f"Figures are not calibrated (after {wanted} points)", f"max({calibrated},1h)=0 and last({points})>={wanted}", "INFO",
          "The power of the UPS could not be compared with the one of the reference server, although there are enough points: power, energy and cost are rough estimates. The power of the server must vary for the calibration to work, and its sensor must be readable. Disable this alert if the load of the server is always the same.",
          f"State: {last1}, points: {last2}", scope="notice", recovery=f"min({calibrated},1h)=1")

    def hour(item: str, ago: int = 1) -> str:
        """Average of one full hour, 1 being the last one."""
        return f"trendavg({item},{HOUR[ago]})"

    def both(item: str) -> str:
        return f"{has(item, HOUR[1])} and {has(item, HOUR[2])}"

    alert(f"Power figures are uncertain (more than {m('UNCERTAINTY.MAX')}% either way)",
          f"last({calibrated})=1 and {both(doubt)} and {both(total)} and " + " and ".join(f"{hour(doubt, n)}*100>{m('UNCERTAINTY.MAX')}*{hour(total, n)}" for n in (1, 2)), "INFO",
          "The calibration succeeded, but the UPS and the reference server do not agree well: energy and cost may be wrong by as much. The other devices may have a very variable power, or the load may be very low for this UPS. Often settles within a few days.",
          f"Calibration: {last1}, uncertainty: {last2}, total: {last3}", scope="notice",
          recovery=f"last({calibrated})=0 or ({has(doubt, HOUR[1])} and {has(total, HOUR[1])} and {hour(doubt)}*100<{m('UNCERTAINTY.MAX')}*0.8*{hour(total)})")
    negative = alert("Reference server uses more than the UPS delivers",
                     f"{has(others, HOUR[1])} and {hour(others)}<-1*last({doubt})", "WARNING",
                     "Impossible if the server is entirely fed by this UPS: the power of the other devices becomes negative. One of its power supplies is plugged elsewhere, and is not protected by this UPS, or one of the two readings is wrong. Follow the power cables of the server first.",
                     f"Others: {last1}, uncertainty: {last2}", recovery=f"{has(others, HOUR[1])} and {hour(others)}>-0.5*last({doubt})")

    # --- Consumption
    def usual(item: str) -> str:
        return f"trendavg({item},{WEEK})"

    def known(item: str) -> str:
        """A whole week was measured. 0 without data, so that the rest of the expression does not make the trigger unknown."""
        return f"{has(item, '24h:now/h-6d')} and {both(item)}"

    def closes(item: str) -> str:
        return f"{has(item, HOUR[1])} and {has(item, WEEK)} and "

    # The split between the server and the other devices moves with the calibration.
    steady = f"abs(last({scale})-trendavg({scale},{WEEK}))<0.05*last({scale})"
    rise, drop, more = m("OTHERS.RISE.MAX"), m("OTHERS.DROP.MAX"), m("POWER.RISE.MAX")
    new_device = alert(
        f"Other devices use much more power than usual (>{rise}% above 7 days)",
        f"{known(others)} and {steady} and " + " and ".join(
            f"{hour(others, n)}>{usual(others)}*(1+{rise}/100) and {hour(others, n)}-{usual(others)}>2*last({doubt})" for n in (1, 2)), "WARNING",
        "Apart from the reference server, something uses more power than during the last 7 days, for 2 full hours. A device was plugged into the UPS, or one of them works harder. The runtime on battery is shorter: check it, and move what does not need the UPS. Closes by itself when this has become usual.",
        f"Others: {last1}, uncertainty: {last3}", scope="capacity",
        recovery=f"{closes(others)}({hour(others)}<{usual(others)}*(1+0.5*{rise}/100) or {hour(others)}-{usual(others)}<last({doubt}))")
    alert(f"Other devices use much less power than usual (>{drop}% under 7 days)",
          f"{known(others)} and {steady} and " + " and ".join(
              f"{hour(others, n)}<{usual(others)}*(1-{drop}/100) and {usual(others)}-{hour(others, n)}>2*last({doubt})" for n in (1, 2)), "WARNING",
          "A device other than the reference server has probably stopped, for 2 full hours: switch, access point, disk enclosure. The load of the UPS hardly shows it, because the server hides it. Check what is plugged into the UPS. Closes by itself when this has become usual.",
          f"Others: {last1}, uncertainty: {last3}", depends=(negative,),
          recovery=f"{closes(others)}({hour(others)}>{usual(others)}*(1-0.5*{drop}/100) or {usual(others)}-{hour(others)}<last({doubt}))")
    surge = alert(f"Total power is much higher than usual (>{more}% above 7 days)",
                  f"{known(total)} and " + " and ".join(
                      f"{hour(total, n)}>{usual(total)}*(1+{more}/100) and {hour(total, n)}-{usual(total)}>last({doubt})" for n in (1, 2)), "WARNING",
                  "For 2 full hours the UPS has delivered more power than during the last 7 days: more heat, higher cost, shorter runtime. The graph \"Power breakdown\" says whether it is the server. If so, look for a program that runs in a loop, fans at full speed or a power saving setting that was lost. Closes by itself when this has become usual.",
                  f"Total: {last1}, uncertainty: {last2}", scope="performance", depends=(new_device,),
                  recovery=f"{closes(total)}{hour(total)}<{usual(total)}*(1+0.5*{more}/100)")
    grown, before = m("MONTH.RISE.MAX"), f"trendavg({total},1M:now/M)"
    alert(f"More power used this month than last month (>{grown}% more)",
          f"dayofmonth()>=4 and {has(total, '10d:now/M-10d')} and min({month},1h)>{before}*(1+{grown}/100)", "WARNING",
          "The average power since the start of the month is well above the one of last month, so the bill will be too. A slow rise is not seen by the alert about 7 days. Compare the two months in the graph \"Power breakdown\" to find when it started, and whether it is the server or the other devices.",
          f"Average this month: {last1}", scope="performance", depends=(surge,),
          recovery=f"dayofmonth()<4 or ({has(total, '1M:now/M')} and max({month},1h)<{before}*(1+0.5*{grown}/100))")
    limit = m("COST.PROJECTED.MAX")
    alert(f"Projected cost of the month is over budget (>{limit} {m('CURRENCY')})", f"{limit}>0 and min({budget},6h)>{limit}", "WARNING",
          "At this pace the electricity that goes through the UPS will cost more than your budget by the end of the month, at the tier 2 rate. The graph \"Power breakdown\" says what uses it. This is only the UPS, not the whole bill. Set the budget to 0 to disable this alert.",
          f"Projected: {last1}", scope="capacity", recovery=f"{limit}=0 or max({budget},1h)<0.95*{limit}")
    return x.doc


if __name__ == "__main__":
    raise SystemExit(extend.main(ROOT, FILES, build))
