# Ubiquiti airMAX AC by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for Ubiquiti airMAX AC bridges under airOS 8 (LiteBeam 5AC, NanoBeam 5AC, PowerBeam 5AC…). A bridge that fails isolates a whole building:
this version tells you **what comes before**, such as an antenna that moves, a noise that rises, a link that drops or a cable that takes water, and what to do about it. It is the
[standard template](../../zabbix-templates/ubiquiti-airmax-ac/) with the same items and keys and **18 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the device, enable *Services > SNMP Agent*.
2. Import `template_ubiquiti_airmax_ac_snmp.yaml`.
3. On the host, add an SNMP interface in **SNMPv1** (airOS 8 does not answer to the other versions) and link the template.
4. If you monitor both ends of the bridge, set up the far one as below.

## Settings to check

| Your situation | What to do |
| --- | --- |
| Both ends of the bridge are monitored | On the **far** host: `{$AIRMAX.PING.WINDOW}` = `4m`, `{$AIRMAX.LINK.CONTROL}` = `0`, and a dependency of its ping alert on the near host. Without it, a cut raises two alerts: [steps](COMPARISON.md#both-ends-of-a-bridge) |
| The device or its PoE injector cannot do more than 100 Mbit/s | `{$AIRMAX.IF.SPEED.MIN}` = `100`, or "Ethernet speed degraded" stays open |
| A second Ethernet port is unused | `{$AIRMAX.IFCONTROL:"eth1"}` = `0`, or "Link down" stays open |

## Macros

The macros of the standard version keep their values. Keep `{$AIRMAX.INTERVAL.SLOW}` at `1m` or less: several alerts need several readings within 5 to 15 minutes. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$AIRMAX.LINK.CONTROL}` | `1` | Set to 0 on one end when both ends of the bridge are monitored: the alerts about the shared radio link then come from the other end only. |
| `{$AIRMAX.PING.WINDOW}` | `#3` | How long the ping must fail before the device counts as unavailable. Set it to 4m on the far end of a bridge. |
| `{$AIRMAX.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24 hours. |
| `{$AIRMAX.CUTS.DAY}` | `4` | Average threshold for the number of times the device stops answering to ping within 24 hours, without its restarts. |
| `{$AIRMAX.ICMP.LOSS.READINGS}` | `20` | Warning threshold for the number of readings with some lost packets within 1 hour. Readings without any answer are not counted. |
| `{$AIRMAX.LINK.DROPS.DAY}` | `4` | Average threshold for the number of times a station connects again within 24 hours, without the restarts of this device. |
| `{$AIRMAX.SIGNAL.DROP}` | `6` | Warning threshold for the loss of signal, in dB below the usual level, during 6 hours. 6 dB is a quarter of the power. |
| `{$AIRMAX.NOISE.RISE}` | `6` | Warning threshold for the rise of the noise, in dB above the usual level, during 6 hours. |
| `{$AIRMAX.SNR.MIN}` | `15` | Average threshold for the distance between the signal and the noise, in dB, on average for 15 minutes. |
| `{$AIRMAX.CHAIN.DIFF.MAX}` | `6` | Warning threshold for the difference between the two chains (polarizations), in dB, on average for 30 minutes. |
| `{$AIRMAX.CAPACITY.MIN.PCT}` | `60` | Warning threshold for the capacity of the radio link, in % of its usual value, during 12 hours. |
| `{$AIRMAX.AIRTIME.MAX}` | `90` | Warning threshold for the air time used in both directions by one station, in %, on average for 15 minutes. |
| `{$AIRMAX.CHANNEL.CHANGES.DAY}` | `3` | Warning threshold for the changes of the radio frequency within 24 hours. |
| `{$AIRMAX.IF.WIRED.MATCHES}` | `^eth[0-9]+$` | Regex of the names of the wired interfaces. |
| `{$AIRMAX.IF.SPEED.MIN}` | `1000` | Lowest normal speed of the Ethernet link, in Mbit/s. Set it to 100 if the device, the PoE injector or the switch cannot do more. |
| `{$AIRMAX.IF.WIRED.CHANGES.DAY}` | `6` | Warning threshold for the changes of state of the Ethernet link within 24 hours. A cut and its return count for two. |
| `{$AIRMAX.IF.ERRORS.HOUR}` | `100` | Warning threshold for the damaged frames received on the Ethernet link within 1 hour, when they are spread over the hour. |

Good to know:

- The levels are negative: a signal of -46 dBm is 6 dB **weaker** than -40 dBm. The macros about a loss or a rise are positive numbers of dB.
- "Weaker than usual" compares with the week that ended yesterday, and with the week of 4 weeks ago to see a slow drift. These alerts begin to work the day after the installation, and see a slow drift after 4 weeks.
- A shower opens none of them: they need 6 to 12 hours. Snow that stays on the dish does.
- After a change that you wanted (new channel, lower power, antenna moved), the alert stays open until the new level has become usual. It cannot be closed by hand: *suppress* the problem in Zabbix, or raise the macro.
- No added load on the device.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with the SNMP walks of a simulated device that has the tables of a real one. The same scenario has a shower of 20 minutes, which opens nothing.
- Also played: a station end without the optional values, busy and restarting; and both ends of a bridge that is cut, set up as above, which raises one alert.
- **This version was not linked to a real device yet.** What this leaves open is listed [here](COMPARISON.md#not-verified-on-a-real-device).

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
