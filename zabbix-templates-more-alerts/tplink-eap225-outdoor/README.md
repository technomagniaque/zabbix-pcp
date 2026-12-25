# TP-Link EAP225-Outdoor by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for the TP-Link EAP225-Outdoor access point. It tells you that the Wi-Fi is off, that nobody
can connect any more, that the access point keeps restarting or that its outdoor cable is failing, and what to do about it. It is the
[standard template](../../zabbix-templates/tplink-eap225-outdoor/) with the same items and keys and **16 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the access point, enable SNMP for the address of the Zabbix server only.
2. Import `template_tplink_eap225_outdoor_snmp.yaml`.
3. On the host, add an SNMP interface and link the template.

## Two settings to check

| Your situation | Macro on the host |
| --- | --- |
| The PoE injector or the switch port cannot do more than 100 Mbit/s | `{$EAP225.IF.SPEED.MIN}` = `100`, or "Ethernet speed degraded" stays open |
| The Wi-Fi is switched off on a schedule, for example at night | `{$EAP225.WIFI.CONTROL}` = `0`, or an alert opens every evening |

## Macros

The macros of the standard version keep their values. Keep `{$EAP225.INTERVAL.SLOW}` at `1m` or less: several alerts need several readings within 5 to 15 minutes. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$EAP225.WIFI.CONTROL}` | `1` | Set to 0 if the Wi-Fi is switched off on a schedule: the three alerts about stopped Wi-Fi interfaces are then off. |
| `{$EAP225.CLIENTS.LOST.MIN}` | `5` | Warning threshold for the number of clients that all leave within about 10 minutes. |
| `{$EAP225.CLIENTS.USUAL.MIN}` | `1` | Number of clients that were always connected at the same hour of the last 3 weeks, from which their absence is told. |
| `{$EAP225.CLIENTS.MAX}` | `50` | Warning threshold for the number of clients during 15 minutes. |
| `{$EAP225.WIFI.CHANGES.HOUR}` | `6` | Warning threshold for the changes of the number of Wi-Fi interfaces in service within 1 hour. A stop and its return count for two. |
| `{$EAP225.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24 hours. |
| `{$EAP225.CUTS.DAY}` | `4` | Average threshold for the number of times the access point stops answering to ping within 24 hours, without its restarts. |
| `{$EAP225.ICMP.LOSS.READINGS}` | `20` | Warning threshold for the number of readings with some lost packets within 1 hour. Readings without any answer are not counted. |
| `{$EAP225.IF.WIRED.MATCHES}` | `^eth[0-9]+$` | Regex of the names of the wired interfaces. |
| `{$EAP225.IF.SPEED.MIN}` | `1000` | Lowest normal speed of the Ethernet link, in Mbit/s. Set it to 100 if the PoE injector or the switch cannot do more. |
| `{$EAP225.IF.WIRED.CHANGES.DAY}` | `6` | Information threshold for the changes of the Ethernet link within 24 hours, without those of a restart. |
| `{$EAP225.IF.ERRORS.HOUR}` | `100` | Warning threshold for the damaged frames received on the Ethernet link within 1 hour, when they are spread over the hour. |
| `{$EAP225.IF.BROADCAST.MAX}` | `1000` | Warning threshold for the broadcast and multicast frames received on the Ethernet link, per second, for 5 minutes. |
| `{$EAP225.IF.UTIL.MAX}` | `90` | Warning threshold for the usage of the Ethernet link, in % of its speed, on average for 15 minutes. |
| `{$EAP225.INTERVAL.CHANGE}` | `1m` | Polling interval of the time of the last link changes (two values per interface). At most 30m. |

Good to know:

- "No client, unlike the last 3 weeks at this hour" needs 3 weeks of history. It opens only for an hour when somebody was connected all the time during each of these weeks: an empty night opens nothing.
- With fewer than 5 usual clients, "All the clients left at the same time" never opens: the alert above does that work, one hour later.
- When an access point goes back to its factory settings, it no longer answers SNMP: "No SNMP data although the device answers to ping" is then the only sign.
- Keep `{$EAP225.INTERVAL.FAST}` at `1s` if you can: the rates are stored as whole numbers, so with a longer interval one damaged frame now and then counts as zero.
- Added load on the access point: one walk of two values per interface, once a minute.
- If the access point is powered by a switch that you also monitor, both templates tell a cut of the cable, each from its side.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with the SNMP walks of a simulated access point that has the interface table of a real one,
  then on a simulated access point without the optional values, flooded, losing packets and restarting.
- **This version was not linked to a real access point yet.** What this leaves open is listed [here](COMPARISON.md#not-verified-on-a-real-access-point).

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with these commands instead of
`tools/live_test.py` and `tools/live_errors.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .     # about 15 minutes
../tools/disposable-zabbix.sh run python3 -u -B tools/run_errors.py .
```

## License

MIT — see [`LICENSE`](LICENSE).
