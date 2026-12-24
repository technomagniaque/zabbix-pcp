# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/nut-energy/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 3 | the same, unchanged |
| Added alerts | — | 12, one of them disabled until you give a budget |
| Added items | — | none |
| Corrected items | — | 3: they no longer become *not supported* when the reference server cannot be read |
| Changes on the monitored host | — | none |
| Suits | graphs of the energy and of its cost | figures that must stay right, and being told when the consumption changes |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

None of these alerts is above *Average*: this template counts energy, it does not protect anything. What needs an action at once is
in [`nut`](../nut/).

## Added alerts

### Is everything measured and counted?

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT Energy: Contract file is incomplete (values missing for {$NUT.ENERGY.MISSING.TIME}) | AVERAGE | total power, cumulative energy or projected cost missing for 10m while the status is OK | A field that is missing is discarded without any error, and the graphs just stop | Field renamed by an update of the program |
| NUT Energy: Reference server power is no longer measured (for {$NUT.ENERGY.MISSING.TIME}) | WARNING | 10m, if it was measured within 7d | The status stays OK, because it only speaks about the UPS | Management controller that stopped answering |
| NUT Energy: Energy was not counted for more than {$NUT.ENERGY.GAPS.MAX} within a day | WARNING | 15m in a day, which is 1% | The counter of the gaps is on no graph, and the bill looks lower than it is | Program slowed down by a NUT server |
| NUT Energy: Energy counters went back (saved counters lost) | WARNING | 1 kWh less than within the last day | The counters start again from 0 as if nothing had happened | State file lost, disk full |

### Can the figures be trusted?

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT Energy: Reference server uses more than the UPS delivers | WARNING | other devices below 0 W, beyond the uncertainty, for a full hour | It is impossible if the UPS feeds the whole server | Power supply plugged into another socket, so not protected |
| NUT Energy: Figures are not calibrated (after {$NUT.ENERGY.CALIBRATION.POINTS.MIN} points) | INFO | for 1h, after 1440 points (one day) | The figures look as precise as the calibrated ones | Load of the server too steady, sensor lost |
| NUT Energy: Power figures are uncertain (more than {$NUT.ENERGY.UNCERTAINTY.MAX}% either way) | INFO | 20% of the total power, for 2 full hours | Same | Very low load for this UPS |

### Consumption

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT Energy: Total power is much higher than usual (>{$NUT.ENERGY.POWER.RISE.MAX}% above 7 days) | WARNING | 30% and more than the uncertainty, in each of the last 2 full hours | Far from an overload, but it makes heat, costs money and shortens the runtime | Program in a loop, fans at full speed |
| NUT Energy: Other devices use much more power than usual (>{$NUT.ENERGY.OTHERS.RISE.MAX}% above 7 days) | WARNING | 50% and more than twice the uncertainty, same duration | The server hides them in the total | Heater or printer plugged into the UPS |
| NUT Energy: Other devices use much less power than usual (>{$NUT.ENERGY.OTHERS.DROP.MAX}% under 7 days) | WARNING | 50% and more than twice the uncertainty, same duration | Too small for the "load has suddenly dropped" of `nut` | Switch or access point that stopped |
| NUT Energy: More power used this month than last month (>{$NUT.ENERGY.MONTH.RISE.MAX}% more) | WARNING | 20%, from the 4th of the month | A slow rise becomes the usual value of the alerts above | Machine left on, summer |
| NUT Energy: Projected cost of the month is over budget (>{$NUT.ENERGY.COST.PROJECTED.MAX} {$NUT.ENERGY.CURRENCY}) | WARNING | your budget, for 6h. **Disabled by default (0)** | There is no value that suits everybody | — |

## Changed alerts

None.

## Corrected items

When the reference server cannot be read, the program writes `null` for its power and for the one of the other devices. It does so too for the
average of the day during the first minute after midnight. In the standard version this text makes the three items *not supported*.
Here it is discarded and the items stay supported. Reproduced on Zabbix 8.0.

## What is left to the `nut` template

Both templates usually watch the same UPS. These alerts exist in [`nut`](../nut/) and are **not** repeated here:

| Subject | Where |
|---|---|
| Overload, sudden drop of the total load | `nut`, from the load in % |
| On battery, battery, runtime, voltages, temperatures | `nut` |
| UPS, power supply or server that NUT no longer reads, connection lost again and again | `nut`. Here only the consequence is told: the energy is no longer split |
| Frozen measurements of the UPS | `nut` |
| Server powered off, redundancy of its power supplies | `nut` |

"Calculation error" of the standard version is open at the same time as the alert of `nut` about the UPS that is not read any more.

## What the long windows cost

They read the **hourly trends**, not the history: the total power changes almost every second, and 7 days of it would fill the value cache of
the Zabbix server. In return:

- a change of consumption is told 2 to 3 hours after it starts, on purpose;
- the alerts about 7 days start to work after 7 days of data, and the one about last month needs data from before its last 10 days;
- the trends must be kept for at least 62 days (the default is 365).

The history is read over 10 minutes, 1 hour or 6 hours, on items that change slowly, and on the status over 10 minutes (600 values).

## What this template cannot see

- **Energy used while the program was stopped.** It is in no counter, not even in the gaps. "Contract file is stale" tells it at that moment.
- A program that restarts again and again, if it does so quickly.
- What does not go through the UPS, hence the real bill.
- A reference server that was never measured. Its alert is shown as "unknown" during the first 7 days, without any effect.
- A device that was never there.
- A usual value that is already wrong when the monitoring starts.
