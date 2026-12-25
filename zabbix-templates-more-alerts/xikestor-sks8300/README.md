# XikeStor SKS8300 by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for the XikeStor SKS8300-8X 10G switches and their twins (ONTi ONT-S508CL-8S, JT-COM JT-FG6700-8TFM,
Hicomdata HK-ES3058-8P-L). It tells you that the switch, its memory, its saved configuration or one of its important links has a problem, and what to do about it.
It is the [standard template](../../zabbix-templates/xikestor-sks8300/) with the same items and keys and **24 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

Traffic, damaged frames and storms are left to [RMON by SNMP](../rmon/): **link both templates to the switch**, then read
[what to leave to whom](COMPARISON.md#with-rmon-by-snmp-on-the-same-switch), to avoid two alerts for one cause.

**The firmware gives no temperature and no optical power of the modules by SNMP**, so no alert reads them:
see [what this template cannot see](COMPARISON.md#what-this-template-cannot-see).

## Installation

1. On the switch, enable SNMP for the address of the Zabbix server only, then **save its configuration**.
2. Import `template_xikestor_sks8300_snmp.yaml`.
3. On the host, add an SNMP interface (SNMPv3 if possible) and link the template.
4. Tell it which ports matter, as below.

## Tell it which ports matter

A computer that is switched off in the evening must not wake you up. So a link that goes down only opens an *Information* alert, except on the ports
that you declare, with a macro on the host and the interface name as context:

| Macro on the host | Value | Effect |
| --- | --- | --- |
| `{$SKS8300.IF.CRITICAL:"Ethernet1/0/1"}` | `1` | Port that must never go down: alerts when it is down, disabled, unstable or slower than before |
| `{$SKS8300.IF.SPEED.MIN:"Ethernet1/0/1"}` | `10000` | Lowest normal speed of the port, in Mbit/s: the alert stays open as long as the link is slower |
| `{$SKS8300.IF.SPEEDCONTROL:"Ethernet1/0/5"}` | `1` | Port that must keep its speed, without being important |
| `{$SKS8300.IFCONTROL:"Ethernet1/0/8"}` | `0` | Port whose link changes do not matter |

Several ports at once: `{$SKS8300.IF.CRITICAL:regex:"^Ethernet1/0/(1|2)$"}`.

## Macros

The macros of the standard version keep their values. Keep `{$SKS8300.INTERVAL.SLOW}` and `{$SKS8300.INTERVAL.PERF}` at `1m`: several alerts count the readings of the last minutes. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$SKS8300.IF.CRITICAL}` | `0` | Set to 1, with the interface name as context, for each port that must never go down (uplink, server, storage, access point). |
| `{$SKS8300.IF.SPEEDCONTROL}` | `0` | Set to 1, with the interface name as context, to be told when this port is slower than before. Always on for the ports of {$SKS8300.IF.CRITICAL}. Off by default: a computer that is switched off often keeps a slow link. |
| `{$SKS8300.IF.SPEED.MIN}` | `0` | Lowest normal speed of a port, in Mbit/s, with the interface name as context: 10000 for a 10G link. 0 = compare only with the last 7 days. |
| `{$SKS8300.IF.CHANGES.HOUR}` | `8` | Warning threshold for the changes of state of a port within 1 hour. A cut and its return count for two. |
| `{$SKS8300.IF.CHANGES.DAY}` | `6` | Average threshold for the changes of state of an important port within 24 hours, without those of a restart of the switch. |
| `{$SKS8300.IF.LOST.MIN}` | `3` | Average threshold for the number of ports that lose their link within a few minutes. At least half of the active ports must also be lost. |
| `{$SKS8300.CPU.UTIL.SATURATED}` | `97` | Average threshold for the 5-minute CPU average, in %, when it is reached all the time for 30 minutes. |
| `{$SKS8300.CPU.UTIL.RISE}` | `25` | Warning threshold for the CPU utilization of the last hour, in points above the average of the last 7 days. |
| `{$SKS8300.MEMORY.UTIL.EXHAUSTED}` | `97` | High threshold for the memory utilization, in %, when it is reached all the time for 10 minutes. |
| `{$SKS8300.MEMORY.UTIL.RISE}` | `15` | Warning threshold for the memory utilization of the last hour, in points above the average of the last 7 days. |
| `{$SKS8300.MEMORY.UTIL.GROWTH}` | `8` | Warning threshold for the memory utilization of the last 24 hours, in points above the same day 4 weeks ago. |
| `{$SKS8300.ICMP.LOSS.MINUTES}` | `15` | Warning threshold for the number of minutes with some lost packets within 1 hour. Minutes without any answer are not counted. |
| `{$SKS8300.CONTACT.LOST.DAY}` | `4` | Warning threshold for the number of times the switch stops answering to ping within 24 hours, without its restarts. |
| `{$SKS8300.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24 hours. |

Good to know:

- The two alerts "far above the last 7 days" need two days of history, "grows week after week" needs four weeks.
- No load is added to the switch: the three added items are computed from data that the standard version already collects.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with the SNMP walks of a simulated switch, then on a simulated switch that gives only
  the basic values, busy, with a full memory, and that restarts.
- **This version was not linked to a real switch yet.** The states that were never seen on a real one are listed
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
