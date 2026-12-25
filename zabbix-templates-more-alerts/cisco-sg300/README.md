# Cisco SG300 by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for the Cisco Small Business SG300 / Sx300 switches. It tells you that the switch, its fans,
its power supplies, its PoE, its configuration or one of its important links has a problem, and what to do about it. It is the
[standard template](../../zabbix-templates/cisco-sg300/) with the same items and keys and **34 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

Traffic, frame errors, storms and loops are left to [RMON by SNMP](../rmon/): **link both templates to the switch**, then read
[what to leave to whom](COMPARISON.md#with-rmon-by-snmp-on-the-same-switch), to avoid two alerts for one cause.

## Installation

1. On the switch, enable SNMP for the address of the Zabbix server only, then **save its configuration**.
2. Import `template_cisco_sg300_snmp.yaml`.
3. On the host, add an SNMP interface (SNMPv3 if possible) and link the template. Models without PoE, fan or second power supply need no setting.
4. Tell it which ports matter, as below.

## Tell it which ports matter

A computer that is switched off in the evening must not wake you up. So a link that goes down only opens an *Information* alert, except on the ports
that you declare, with a macro on the host and the interface name as context:

| Macro on the host | Value | Effect |
| --- | --- | --- |
| `{$SG300.IF.CRITICAL:"gi1"}` | `1` | Port that must never go down: alerts when it is down, disabled, unstable or slower than before |
| `{$SG300.POE.CRITICAL:"gi3"}` | `1` | Port that powers an important device: alert when it gives no power. Declare the port here **or** in `{$SG300.IF.CRITICAL}`, not in both |
| `{$SG300.IF.SPEEDCONTROL:"gi5"}` | `1` | Port that must keep its speed, without being important |
| `{$SG300.IFCONTROL:"gi8"}` | `0` | Port whose link changes do not matter |
| `{$SG300.POE.CONTROL:"gi8"}` | `0` | Port whose powered device is often unplugged |

Several ports at once: `{$SG300.IF.CRITICAL:regex:"^gi(1|2)$"}`.

## Macros

The macros of the standard version keep their values. Keep `{$SG300.INTERVAL.SLOW}` at `1m` or less: several alerts need two readings within 3 minutes. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$SG300.IF.CRITICAL}` | `0` | Set to 1, with the interface name as context, for each port that must never go down (uplink, server, access point). |
| `{$SG300.IF.SPEEDCONTROL}` | `0` | Set to 1, with the interface name as context, to be told when this port is slower than before. Always on for the ports of {$SG300.IF.CRITICAL}. Off by default: a computer that is switched off often keeps a slow link. |
| `{$SG300.IF.CHANGES.HOUR}` | `10` | Warning threshold for the link changes of a port within 1 hour. A cut counts for one or two changes. |
| `{$SG300.IF.CHANGES.DAY}` | `6` | Average threshold for the link changes of an important port within 24 hours, without those of a restart of the switch. |
| `{$SG300.IF.LOST.MIN}` | `4` | Average threshold for the number of ports that lose their link within a few minutes. At least half of the active ports must also be lost. |
| `{$SG300.POE.CRITICAL}` | `0` | Set to 1, with the interface name as context, for each port that powers a device that must never stop (access point, camera, phone of the reception). |
| `{$SG300.POE.UTIL.CRIT}` | `97` | Average threshold for the PoE budget usage, in %. It must stay at least 5 above the usual level, or the alert does not close. |
| `{$SG300.POE.LOSSES.HOUR}` | `3` | Warning threshold for the number of times a powered device lost its power within 1 hour. |
| `{$SG300.POE.USUAL.PCT}` | `20` | Warning threshold for the power of a device, in % of its average of the last 7 days. |
| `{$SG300.POE.WATTS.MIN}` | `2` | Below this average power, in W, a drop is ignored. |
| `{$SG300.POE.VOLT.MIN}` | `44` | Lowest voltage of a powered port, in V (IEEE 802.3af). |
| `{$SG300.POE.VOLT.MAX}` | `57` | Highest voltage of a powered port, in V (IEEE 802.3af and 802.3at). |
| `{$SG300.CPU.UTIL.SATURATED}` | `99` | Average threshold for the 5-minute CPU average, in %, when it is reached all the time for 30 minutes. |
| `{$SG300.CPU.UTIL.RISE}` | `25` | Warning threshold for the CPU utilization of the last hour, in points above the average of the last 7 days. |
| `{$SG300.ICMP.LOSS.MINUTES}` | `15` | Warning threshold for the number of minutes with some lost packets within 1 hour. Minutes without any answer are not counted. |
| `{$SG300.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24 hours. |
| `{$SG300.CONFIG.UNSAVED}` | `2` | Value of rlRunningCDBequalToStartupCDB when the running configuration is not saved: 2 = false. Set it to 1 if your firmware answers the opposite, or to 0 to switch the alert off. |
| `{$SG300.INTERVAL.CONFIG}` | `10m` | Polling interval of the state of the configuration (one value). At most 30m. |
| `{$SG300.INTERVAL.POE.COUNTERS}` | `5m` | Polling interval of the PoE event counters (four values per port). At most 15m. |

Good to know:

- "CPU utilization is far above" and "draws almost nothing" need two days of history. "Configuration is not saved" needs one day.
- Added load on the switch: one value per port and per minute, four values per PoE port every 5 minutes, and one value every 10 minutes.
- If "Running configuration is not saved" opens on a switch that is saved, set `{$SG300.CONFIG.UNSAVED}` to `1`: the MIB file contradicts itself about this value.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with the SNMP walks of a simulated switch, then on a simulated small model
  without PoE, fan or power supply table, busy and restarting.
- **This version was not linked to a real switch yet.** The objects that it reads and the standard version does not are listed
  [here](COMPARISON.md#not-verified-on-a-real-switch).

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with these commands instead of
`tools/live_test.py` and `tools/live_errors.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .     # about 10 minutes
../tools/disposable-zabbix.sh run python3 -u -B tools/run_errors.py .
```

## License

MIT — see [`LICENSE`](LICENSE).
