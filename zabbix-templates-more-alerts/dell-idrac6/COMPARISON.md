# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/dell-idrac6/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 8 | the same, one of them quieter (see below) |
| Added alerts | — | 34: 10 by polling, 24 by the traps that the iDRAC6 sends |
| Added items | — | 15: one more SNMP request every 5 minutes, and 14 read from the traps |
| Changes on the monitored iDRAC6 | — | none for the alerts by polling; the others need [traps](README.md#configure-the-traps) |
| Suits | a server whose hardware is already watched another way | a server that nobody looks at, or whose hardware is only seen through its iDRAC6 |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

**An iDRAC6 answers very little by SNMP**: its identity, and one health value for the whole server. There is no temperature, fan, voltage
or power supply to read (checked with firmware 2.92). It does name the failed part in the *platform event traps* that it sends: that is what
the second group of alerts uses.

"Measured" values come from 16 days of one server, without any hardware failure.

## Added alerts

### By polling

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Dell iDRAC6: System has been in critical state for {$IDRAC6.CRITICAL.TIME} | HIGH | 10m | The standard alert is *Average*, for a passing state and for a dead part alike | Failed fan or power supply |
| Dell iDRAC6: No SNMP answer for {$IDRAC6.SILENT.TIME}, remote management is lost | AVERAGE | 30m | The standard alert is a *Warning* after 5 minutes, and says nothing when the availability is unknown | **Seen in production**: silent for 26 hours, and for 1 hour |
| Dell iDRAC6: Controller keeps restarting (>={$IDRAC6.RESTART.COUNT.MAX} times in 24h) | AVERAGE | 3 in 24h. Measured: 2 at most, during maintenance | Each restart is only an *Information* | Hung or failing iDRAC6 |
| Dell iDRAC6: Health status is no longer reported | AVERAGE | 13h, while SNMP answers | The last state, often "ok", stays displayed | Internal service of the iDRAC6 stopped |
| Dell iDRAC6: Health status is unknown | WARNING | "other", "unknown" or a value outside the MIB, at two readings in a row, more than 10 minutes after a start | No standard alert looks at these values | Sensors not read by the iDRAC6 |
| Dell iDRAC6: Health status changes again and again (>={$IDRAC6.STATUS.CHANGES.MAX} times in 24h) | WARNING | 4 in 24h. Measured: 0 in 16 days | Each problem closes on its own | Loose cable, fan at the edge of its limit |
| Dell iDRAC6: Management address has changed | WARNING | immediately, closes within 12h | After a reset to default settings, the password is the default one | Reset, wrong change, intrusion |
| Dell iDRAC6: SNMP requests are refused (wrong community) | WARNING | 10 in 1h. Measured: 0 | The iDRAC6 keeps a counter that nobody reads | Scan of the network, tool with old settings |
| Dell iDRAC6: Service Tag is empty | WARNING | immediately | The standard alert ignores an empty value | System board replaced and not programmed |
| Dell iDRAC6: This controller is not an iDRAC6 | INFO | product name | Other controllers answer the same requests | Template linked to the wrong host |

### By traps

Thresholds are those of the server itself. Each alert shows the text of the event.

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Dell iDRAC6: Fan has failed | HIGH | critical event | The health value does not say what failed | Dead fan |
| Dell iDRAC6: Fan is about to fail | WARNING | predictive failure | Time to order a part | Worn fan |
| Dell iDRAC6: Fan redundancy is lost | HIGH | critical event, unless "Fan has failed" | One more failure overheats the server | Fan removed or dead |
| Dell iDRAC6: Fan redundancy is degraded | WARNING | warning event | Same, earlier | Same |
| Dell iDRAC6: Power supply has failed, was removed or has lost its input | HIGH | critical event | The server keeps running, so nobody notices | Unplugged cable, dead supply |
| Dell iDRAC6: Power supply reports a warning | WARNING | predictive failure | Time to order a part | Worn supply |
| Dell iDRAC6: Power supply redundancy is lost | HIGH | critical event, unless the supply itself is reported | The next failure stops everything | One of two supplies lost |
| Dell iDRAC6: Power supply redundancy is degraded | WARNING | warning event | Same, earlier | Same |
| Dell iDRAC6: Temperature is critical | HIGH | critical event | The server may power off | Air conditioning stopped |
| Dell iDRAC6: Temperature is out of its normal range | AVERAGE | warning event | Time to act | Same |
| Dell iDRAC6: Voltage is critical | HIGH | critical event | Unexpected stops, damage | Failed regulator |
| Dell iDRAC6: Voltage is out of its normal range | AVERAGE | warning event | Same, earlier | Same |
| Dell iDRAC6: Battery has failed | AVERAGE | critical event | BIOS settings or write cache lost | Empty CMOS or RAID battery |
| Dell iDRAC6: Battery is low | WARNING | warning event | Time to order a part | Same |
| Dell iDRAC6: Chassis was opened | AVERAGE | critical event | Somebody has access to the disks, and the air flow is wrong | Cover left open |
| Dell iDRAC6: Processor has failed | HIGH | internal error, thermal trip, self-test, disabled, missing | The server stopped, or runs with less | Machine check |
| Dell iDRAC6: Processor is slowed down | WARNING | throttling event | Slow server without an error in the system | Dust, power limit |
| Dell iDRAC6: Watchdog has expired, the operating system was hung | HIGH | critical event | The server may have restarted by itself | Kernel hung |
| Dell iDRAC6: Power consumption is critical | HIGH | critical event | The server may slow down or stop | One supply left for a full load |
| Dell iDRAC6: Power consumption is too high | WARNING | warning event | Same, earlier | Same |
| Dell iDRAC6: System event log is full, new hardware events are lost | AVERAGE | log full | The next failure would leave no trace | Log never cleared |
| Dell iDRAC6: SD card has failed or its redundancy is lost | AVERAGE | critical event | A hypervisor may not start again | Worn SD card |
| Dell iDRAC6: SD card needs attention | WARNING | warning event | Same, earlier | Same |
| Dell iDRAC6: Platform event is not known by this template | INFO | number outside the MIB | Limit of this template | — |

## Changed alerts

| Alert | Change | Reason |
|---|---|---|
| Dell iDRAC6: Controller has been restarted | silent when "Controller keeps restarting" applies | One alert for one fault |
| Dell iDRAC6: System status is in warning state | closes at the next reading after "critical state", instead of up to 6 hours later: the health status is stored at each reading | When one value closes both alerts, Zabbix closes the one that waits for the other at the next stored value |

## One failure, sometimes several alerts

- With traps, a failure is seen twice: the trap names the part at once, and the overall health follows at the next poll. They are not tied
  together: a trap can be lost, and an alert left open would hide another failure.
- A critical state raises the standard *Average* alert at once, then *High* if it lasts. Silence works the same way: *Warning*, then *Average*.
- An alert raised by a trap closes when the "cleared" event has come **and** the overall health is OK, so a second failed fan is not
  forgotten. Without such an event it closes after `{$IDRAC6.TRAP.KEEP}` if the health is OK, or by hand.

## What this template cannot see

- **Anything about a part, without traps.** Then only the overall health tells that something is wrong.
- Temperatures, speeds, voltages and power as numbers: read them by IPMI, or from the operating system.
- Memory modules: the iDRAC6 has no trap for them. Corrected errors are counted by the operating system.
- The event log *almost* full: only "full" is sent.
- A trap that was lost: the iDRAC6 sends each one once and expects no answer.
- An old firmware: only its change is reported.
