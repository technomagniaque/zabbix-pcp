# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/nut/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 55 | the same, unchanged |
| Added alerts | — | 28 (1 on the host, 2 per NUT server, 23 per device, 2 per power supply of a server) |
| Added items | — | 1 on the host, up to 7 per device; only those that the device can feed |
| Changes on the monitored host | — | none for 27 of the added alerts; the one on `upsmon` needs the exporter of this folder |
| Suits | a UPS that is only looked at from time to time | a UPS that must shut hosts down cleanly, or carry them through an outage |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

"Measured" values come from five weeks of one line-interactive UPS and one server with two power supplies. **No power failure happened
in that time**: thresholds about discharge, heat and cuts are not based on a real failure.

The standard version already covers: on battery, battery low, forced shutdown, overload, bypass, output off, battery to replace, failed
self-test, charge, runtime, temperatures, input voltage and frequency, device lost, server unreachable, exporter stopped, redundancy.

## Added alerts

### Power failure

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT [{#NUT.ID}]: On battery for more than {$NUT.ONBATTERY.TIME.HIGH} | HIGH | 1m, to adapt to the site | The standard alert is *Average* for a flicker and for a real outage alike | Any lasting power failure |
| NUT [{#NUT.ID}]: Battery drains much faster than announced | HIGH | runtime falls 3 times faster than the clock, less than 15m left at that pace | The announced runtime is an estimate, and it is wrong with a worn battery | Hosts cut although "20 minutes" were announced |
| NUT [{#NUT.ID}]: Output will be cut soon (shutdown timer is running) | HIGH | timer above 0, without a forced shutdown (FSD) | Somebody, or a script, told the UPS to cut everything | Wrong command, forgotten test |
| NUT [{#NUT.ID}]: No upsmon client is logged in, nothing will shut the hosts down | HIGH | 0 clients for 5m | Everything looks healthy until the battery is empty | `upsmon` stopped or refused after a password change |
| NUT [{#NUT.ID}]: Power failures are frequent (>={$NUT.ONBATTERY.COUNT.MAX.WARN} in 24h) | WARNING | 3 in 24h | Each alert closes on its own; nobody sees the series | Loose plug, sensitive UPS |

### Battery

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT [{#NUT.ID}]: Battery is overcharged | HIGH | above 125% of the nominal voltage for 1h. Measured: 108 to 109% | Heat, swelling, fire | Failed charger |
| NUT [{#NUT.ID}]: Battery temperature rises quickly | HIGH | 10 °C in 1h | Comes long before the fixed limit of 50 °C | Short-circuited cell |
| NUT [{#NUT.ID}]: Battery does not recharge (<{$NUT.BATTERY.RECHARGE.MIN}% after {$NUT.BATTERY.RECHARGE.TIME} on mains) | AVERAGE | under 90% after 24h on mains | The standard alert only sees less than 50% | Failed charger, worn battery |
| NUT [{#NUT.ID}]: Battery voltage is too low on mains | AVERAGE | under 100% of the nominal voltage for 1h | The UPS often still announces 100% of charge | Dead cell |
| NUT [{#NUT.ID}]: Runtime has dropped by more than {$NUT.BATTERY.RUNTIME.LOSS.MAX}% in a month | WARNING | 30%. Measured: daily averages within 12% of each other | Wear is seen before the fixed limits are reached | Battery at the end of its life |
| NUT [{#NUT.ID}]: Battery is older than {$NUT.BATTERY.AGE.MAX} | WARNING | 4 years | Lead-acid batteries last 3 to 5 years | Same |
| NUT [{#NUT.ID}]: Battery was never tested | WARNING | 7d | The standard version sees a failed test, not a missing one | **Seen in production**: "No test initiated" for five weeks |

### Mains and output

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT [{#NUT.ID}]: Input is dead although the device says that it is online | HIGH | under 30 V for 2m, if it was above within 7d | Some drivers of power supplies always say OL | Unplugged cable on one of two supplies |
| NUT [{#NUT.ID}]: Output voltage is wrong | HIGH | 15% away from the nominal voltage for 5m | The standard version checks the input only | Failed inverter or regulator |
| NUT [{#NUT.ID}]: Voltage has been corrected without interruption for {$NUT.AVR.TIME.MAX.WARN} | WARNING | 1h | BOOST and TRIM raise no alert in the standard version | Overloaded circuit, brownout |
| NUT [{#NUT.ID}]: Voltage is corrected again and again (>={$NUT.AVR.COUNT.MAX.WARN} times in 24h) | WARNING | 10 in 24h, unless the alert above applies | Big load on the same circuit, loose connection | Same |
| NUT [{#NUT.ID}]: Input voltage is unstable (more than {$NUT.INPUT.VOLTAGE.SPREAD.MAX}% within 1h) | WARNING | 10% within 1h. Measured: 8% at most, 2% most of the time | The average stays normal | Same |
| NUT [{#NUT.ID}]: Load has suddenly dropped by more than {$NUT.LOAD.DROP.MAX}% | WARNING | 50% for 5m. Measured: 38 to 59% of load | A device behind the UPS has stopped | Server that went down |

### Can the data be trusted?

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT server [{#NUT.SERVER}]: A device is no longer served | HIGH | 3m, if it was there within 7d | A device that is gone raises nothing: its last values stay | Error in `ups.conf` |
| NUT [{#NUT.ID}]: Measurements are frozen | AVERAGE | nothing moved for 2h. Measured: 11 minutes at most | The driver repeats old values and would not see an outage | Hung USB driver |
| NUT [{#NUT.ID}]: Status is unknown | AVERAGE | 5m | Neither mains nor battery: an outage would not be seen | Driver that stays in WAIT |
| NUT [{#NUT.ID}]: Communication is lost again and again (>={$NUT.FLAP.COUNT.MAX} times in 1h) | AVERAGE | 3 in 1h, not counting the losses of the server | Each loss is short and closes on its own | Bad USB cable, driver in a restart loop |
| NUT server [{#NUT.SERVER}]: Connection is lost again and again (>={$NUT.FLAP.COUNT.MAX} times in 1h) | AVERAGE | 3 in 1h. Measured: 14 in 35 days, never 3 in 1h | Same | `upsd` in a restart loop |
| NUT: Exporter keeps restarting (>={$NUT.FLAP.COUNT.MAX} times in 1h) | AVERAGE | 3 in 1h | Holes in the data | Exporter in a restart loop |

### Servers and power supplies read by an IPMI driver

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| NUT [{#NUT.ID}] PSU {#NUT.PSU}: Power supply reports a failure or a lost input | HIGH | immediately, on the text of the status | The state can stay "ok" while the text says "AC lost" | One of two supplies lost |
| NUT [{#NUT.ID}] PSU {#NUT.PSU}: No input voltage | HIGH | under 30 V for 2m, if the text says nothing | Same, for a controller that does not say it | Same |
| NUT [{#NUT.ID}]: Server is powered off | AVERAGE | immediately | Seen from the management controller, so also when the server is the one that stopped | Server that stayed off after a power failure |
| NUT [{#NUT.ID}]: New hardware event in the system event log | WARNING | 1 event, stays open 1h; the event is in the alert | The standard version only sees a full log | **Seen in production**: 2 events recorded without an alert |

## Changed alerts

None.

## One failure, sometimes several alerts

- An outage raises "Device is on battery (OB)" (*Average*) at once, then "On battery for more than ..." (*High*) if it lasts. A battery
  that fails adds "Battery drains much faster than announced".
- A power supply that loses its input can be seen three ways: by its own device (`psu`), by the management controller of the server, and by
  its redundancy. They are separate devices for NUT; which of them exist depends on the drivers.
- A UPS removed from a server that has no other device raises "A device is no longer served", and "No device served by the NUT servers"
  when no server has any left.
- "Battery charge is low" and "Battery does not recharge" may both be open the day after an outage: the first gives the level, the second says that waiting is useless.

## What this template cannot see

- **An outage that also stops Zabbix.** If the Zabbix server or its network loses power, or shuts down after a few seconds on battery,
  nothing is sent. See the [README](README.md#set-the-delay-of-your-site-first).
- The date of the last self-test: drivers publish it in too many formats. An old test is not reported.
- Uneven sharing between two power supplies: many servers put one of them to rest on purpose.
- Frozen data of power supply units and management controllers: their values are rounded and stayed the same for more than 8 hours in normal use.
- A device or a server that was never seen.
- Whether the shutdown really works: only a test tells.
