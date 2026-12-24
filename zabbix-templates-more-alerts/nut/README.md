# NUT UPS by Zabbix agent, extended alerts

Zabbix template (export `7.0`) for every device of one or more [Network UPS Tools](https://networkupstools.org/) servers: UPS, PDU, power
supply units. It tells you when the power fails, when the battery will not hold, and when nothing would shut your hosts down. It is the
[standard template](../../zabbix-templates/nut/) with the same items and keys and **28 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Set the delay of your site first

Two ways of using a UPS are both right, and one macro separates them: `{$NUT.ONBATTERY.TIME.HIGH}`, the time on battery that raises a
*High* alert.

| Your site | What `upsmon` or `upssched` does | `{$NUT.ONBATTERY.TIME.HIGH}` |
|---|---|---|
| **Stop early**: hosts shut down after a short delay, the battery then keeps the network alive for a long time | Shutdown after 30s, for example | `10s` to `20s`, shorter than that delay |
| **Hold on**: hosts run on battery until it is low | Shutdown on "battery low" (LB) | `1m` (default) to `5m` |

Whether the UPS then cuts its output (`POWERDOWNFLAG`, `killpower`) or stays on changes nothing for this template. If your scripts start
the shutdown timer of the UPS without a forced shutdown (FSD), "Output will be cut soon" is raised: this is the intended warning.

**An alert only leaves if Zabbix still runs.** The Zabbix server, the switch, the access point and the internet router must be on a UPS,
and the server must stop **after** the alert is sent. If the Zabbix server is one of the hosts that stop after a few seconds, also let
NUT itself warn you (`NOTIFYCMD` in `upsmon.conf`), or watch the site from another one.

## What works without the new exporter, and what needs it

| | Exporter of the standard version | Exporter of this folder |
|---|---|---|
| Alerts of the standard version | yes | yes |
| Power failures, battery, mains, output | yes | yes |
| Frozen data, unstable driver or server, missing device | yes | yes |
| Power supplies and hardware events of a server | yes | yes |
| **No `upsmon` client is logged in** | no (the item is not created) | yes |

The new exporter sends one more request for each device, `GET NUMLOGINS`, which only reads a number and needs no account.

## Requirements

- Zabbix server 7.0 or later; Zabbix agent or agent 2.
- The [exporter and agent settings](../../zabbix-templates/nut/README.md) of the standard version, or those of `files/` here.
- NUT 2.7 or later on the watched servers.

## Installation

1. Install or update the exporter (this keeps your configuration, and the previous state is saved):

```bash
sudo NUT_SERVERS=127.0.0.1 ./files/install.sh
sudo ./files/install.sh --check
```

2. Import `template_nut_ups_zabbix_agent.yaml` and link it to the host.
3. Set `{$NUT.SERVERS}` if the servers are elsewhere, and `{$NUT.ONBATTERY.TIME.HIGH}` as shown above.

To go back: `sudo ./files/install.sh --rollback`, then link the standard template again.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$NUT.ONBATTERY.HEARTBEAT}` | `10s` | The on battery flag is stored when it changes, and at least once per this period. Keep it well below {$NUT.ONBATTERY.TIME.HIGH}. |
| `{$NUT.ONBATTERY.TIME.HIGH}` | `1m` | High threshold for the time spent on battery. Must be shorter than the delay after which your hosts shut down: 10s to 20s if they stop after 30s, 5m if they ride through long outages. Device context allowed. |
| `{$NUT.ONBATTERY.COUNT.MAX.WARN}` | `3` | Warning threshold for the number of power failures within 24h. |
| `{$NUT.BATTERY.DRAIN.FACTOR}` | `3` | High threshold: how many times faster than the clock the announced runtime decreases on battery. |
| `{$NUT.BATTERY.DRAIN.LEFT}` | `15m` | The fast drain is reported only when the runtime left at the observed pace is under this value. |
| `{$NUT.BATTERY.RECHARGE.TIME}` | `24h` | Average threshold for the time spent on mains without reaching {$NUT.BATTERY.RECHARGE.MIN}. |
| `{$NUT.BATTERY.RECHARGE.MIN}` | `90` | Charge (%) that a healthy battery must reach within {$NUT.BATTERY.RECHARGE.TIME}. Device context allowed. |
| `{$NUT.BATTERY.VOLTAGE.PCT.MIN}` | `100` | Average threshold for the battery voltage on mains, in % of the nominal voltage. A lead-acid battery on charge stays near 108-115%. Device context allowed. |
| `{$NUT.BATTERY.VOLTAGE.PCT.MAX}` | `125` | High threshold for the battery voltage on mains, in % of the nominal voltage. Device context allowed. |
| `{$NUT.BATTERY.RUNTIME.LOSS.MAX}` | `30` | Warning threshold for the loss (%) of the average runtime of the previous day, compared with the 30 days that ended one month before. |
| `{$NUT.BATTERY.TEMP.RISE.MAX}` | `10` | High threshold for the rise of the battery temperature (°C) within 1h. |
| `{$NUT.BATTERY.AGE.MAX}` | `1460d` | Warning threshold for the age of the battery (4 years). Lead-acid batteries last 3 to 5 years. Device context allowed. |
| `{$NUT.SELFTEST.NEVER.MATCHES}` | `^no test initiated` | Case-insensitive regular expression: a ups.test.result that matches means that no self-test was run. Use CHANGE_IF_NEEDED to turn the alert off. |
| `{$NUT.SELFTEST.NEVER.TIME}` | `7d` | Warning threshold for the time without any self-test. Must be shorter than the history storage period (31d). |
| `{$NUT.UPSMON.MIN}` | `1` | Lowest number of upsmon clients that must be logged in to a UPS. 0 turns the alert off. Device context allowed. |
| `{$NUT.AVR.TIME.MAX.WARN}` | `1h` | Warning threshold for the time during which the UPS corrects the voltage without interruption. |
| `{$NUT.AVR.COUNT.MAX.WARN}` | `10` | Warning threshold for the number of voltage corrections within 24h. |
| `{$NUT.INPUT.VOLTAGE.SPREAD.MAX}` | `10` | Warning threshold for the difference between the highest and the lowest input voltage within 1h, in % of the highest. Device context allowed. |
| `{$NUT.INPUT.VOLTAGE.LOST}` | `30` | Input voltage (V) under which the source is considered lost. |
| `{$NUT.OUTPUT.VOLTAGE.DEVIATION.MAX}` | `15` | High threshold for the deviation (%) of the output voltage from the nominal voltage. Device context allowed. |
| `{$NUT.LOAD.DROP.MAX}` | `50` | Warning threshold for the drop (%) of the load, compared with the previous hour. Device context allowed. |
| `{$NUT.LOAD.DROP.MIN}` | `10` | The drop of the load is reported only when the load was above this value (%). |
| `{$NUT.FROZEN.TIME}` | `2h` | Average threshold for the time during which no measurement of a UPS changes at all. Do not go under 2h. |
| `{$NUT.SEEN.TIME}` | `7d` | A device or an input voltage is expected if it was seen within this period. |
| `{$NUT.FLAP.COUNT.MAX}` | `3` | Average threshold for the number of losses of a device, a server or the exporter within 1h. |
| `{$NUT.PSU.FAIL.MATCHES}` | `fail|ac lost|input lost|out.of.range|mismatch` | Case-insensitive regular expression: a power supply status that matches is reported as a failure. |
| `{$NUT.SEL.EVENT.TIME}` | `1h` | How long the alert on a new hardware event stays open. |

"Device context allowed" means that one device can have its own value, for example `{$NUT.UPSMON.MIN:"ups2@192.0.2.10"}` = `0`.

Good to know:

- "Battery was never tested" is raised on a new installation until a self-test has run. Start one when a failure does no harm.
- The runtime is compared with that of one to two months ago: this alert is silent for the first 40 days.
- A battery date in the format day/month/year is read as month/day/year, or ignored. Prefer `YYYY/MM/DD`. Dates before 2010 are ignored: many devices
  ship with a dummy one.
- "Load has suddenly dropped" is also raised when you stop a server on purpose; it closes within about one hour.
- Keep `{$NUT.HEARTBEAT}` at `1m`: several windows count on it.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .
```

## License

MIT — see [`LICENSE`](LICENSE).
