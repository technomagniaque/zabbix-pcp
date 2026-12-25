# RMON by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for switches, routers and probes that implement the statistics group of RMON
(RFC 2819, and RFC 3273 for 64-bit counters). It tells you that a loop, a cable, a duplex setting, a saturated link or the statistics
themselves have a problem, and what to do about it. It is the [standard template](../../zabbix-templates/rmon/) with the same items and keys
and **16 more alerts**, and five alerts that could not open are [corrected](COMPARISON.md#changed-alerts).

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the device, enable SNMP for the address of the Zabbix server only, and the RMON statistics of the ports if they are not on by default
   (for example `rmon collection stats 1`), then save its configuration.
2. Import `template_rmon_snmp.yaml`.
3. On the host, add an SNMP interface (SNMPv3 if possible) and link the template.
4. Set `{$RMON.INTERVAL.FAST}` according to the device: read [Load warning](../../zabbix-templates/rmon/README.md#load-warning-rmonintervalfast--5s-by-default) first.
5. Tell it which ports matter, as below.

## Tell it which ports matter

A port without a device must not wake you up. So the alerts about a silent port exist only for the ports that you declare, with a macro on the
host and the interface name as context:

| Macro on the host | Value | Effect |
| --- | --- | --- |
| `{$RMON.IF.CRITICAL:"Gi1/0/1"}` | `1` | Port that always carries traffic: alerts when it carries nothing, or far less than usual |
| `{$RMON.UTIL.WARN:"Gi1/0/1"}` | `180` | Port whose two directions are counted together by the device |
| `{$RMON.ERRORS.PCT.WARN:"Gi1/0/8"}` | `5` | Old link whose errors are known |

Several ports at once: `{$RMON.IF.CRITICAL:regex:"^Gi1/0/(1|2)$"}`.

**Another template already watches the ports of this device?** Read [what to leave to whom](COMPARISON.md#with-another-template-on-the-same-device), to avoid two alerts for one cause.

## Macros

The macros of the standard version keep their values; `{$RMON.ANOMALY.SEASONS}` and `{$RMON.ANOMALY.STDDEV.MAX}` are not used here ([why](COMPARISON.md#changed-alerts)). Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$RMON.IF.CRITICAL}` | `0` | Set to 1, with the interface name as context, for each port that always carries traffic (uplink, server, access point). The alerts about a silent port exist only for these ports. |
| `{$RMON.IF.SILENT.TIME}` | `5m` | High threshold for the time without a single packet on an important port. Must hold at least 4 readings. |
| `{$RMON.IF.USUAL.PCT}` | `10` | Warning threshold for the traffic of an important port over the last hour, in % of the same hour of the last two weeks. |
| `{$RMON.UTIL.WARN}` | `90` | Warning threshold for the load of a link over 15 minutes, in % of its speed. Up to 200 is possible when the device counts both directions. |
| `{$RMON.ERRORS.PCT.WARN}` | `0.1` | Average threshold for the damaged frames over 15 minutes, in % of all packets. |
| `{$RMON.ERRORS.PCT.MIN}` | `0.1` | Below this number of damaged frames per second, their share of the packets is ignored (idle links). |
| `{$RMON.ERRORS.HOUR.MIN}` | `6` | Warning threshold for the number of damaged frames per hour, when it is reached in each of the last 3 hours. |
| `{$RMON.ERRORS.PORTS.MIN}` | `3` | Average threshold for the number of ports with errors at the same time. Must be at least 2. |
| `{$RMON.STORM.PORTS.MIN}` | `2` | High threshold for the number of ports above {$RMON.BCAST.PPS.WARN} broadcasts per second at the same time. |
| `{$RMON.BCAST.PEAK.MIN}` | `100` | Below this broadcast rate (pps), a rate higher than usual is ignored. |
| `{$RMON.ANOMALY.CONTROL}` | `1` | Set to 0, with the interface name as context, to switch off the comparisons with the previous weeks for a port. |
| `{$RMON.ANOMALY.RATIO}` | `3` | A rate is abnormal when it is above this number of times the highest of the same hours of the last 4 weeks. |
| `{$RMON.SMALL.PCT}` | `80` | Warning threshold for the share of 64 octet frames over 5 minutes, in % of all packets. |
| `{$RMON.SMALL.PPS.MIN}` | `100000` | Below this packet rate (pps), a flood of small frames is ignored. |

Good to know:

- "Broadcast rate is higher than all the last 7 days" needs two days of history, "far less traffic than usual" two weeks, "every hour" three hours, and
  the "Abnormal … compared to previous weeks" alerts four weeks.
- The load on the device is almost the same as with the standard version: one more small request per minute.
- A device with the etherStats table only (no 64-bit counters, no interface name, no speed, no frame size) works. Without a speed, "Link is saturated" and "Counters wrap" never open.

## Tested

- Every added or corrected alert was fired and closed on a disposable Zabbix 8.0 server, with the SNMP walks of a simulated switch, then on a simulated
  device without the optional parts.
- **This version was not linked to a real device yet**, and its thresholds were not compared with the history of a real switch.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with these commands instead of
`tools/live_test.py` and `tools/live_errors.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .     # about 20 minutes
../tools/disposable-zabbix.sh run python3 -u -B tools/run_errors.py .
```

## License

MIT — see [`LICENSE`](LICENSE).
