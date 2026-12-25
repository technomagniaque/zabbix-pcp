# Energy and cost behind a UPS (NUT), extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for the power, the energy and the cost of what goes through a UPS, read from a JSON
file by the Zabbix agent. It tells you when the figures are no longer complete or right, and when the consumption changes. It is the
[standard template](../../zabbix-templates/nut-energy/) with the same items and keys and **12 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. The host needs a program that writes the JSON file described in the [contract](../../zabbix-templates/nut-energy/CONTRAT.md) (in French).
   Nothing else is needed than for the standard version.
2. Import `template_nut_energy_zabbix_agent.yaml` and link it to the host.
3. For an alert about your budget, set `{$NUT.ENERGY.COST.PROJECTED.MAX}`.

This template does not protect the UPS. Overload, battery and power failures are watched by [`nut`](../nut/): use both.

## Limits to adjust first

| Situation | Macro |
|---|---|
| Budget for the month | `{$NUT.ENERGY.COST.PROJECTED.MAX}` |
| Server that works hard for hours, for example at night | `{$NUT.ENERGY.POWER.RISE.MAX}` |
| Device behind the UPS that is only used at times | `{$NUT.ENERGY.OTHERS.RISE.MAX}` and `{$NUT.ENERGY.OTHERS.DROP.MAX}` |
| Server whose load is always the same | disable "Figures are not calibrated" on the host |

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$NUT.ENERGY.MISSING.TIME}` | `10m` | Time without a value that the contract file should contain, before the alert. Keep it well above {$NUT.ENERGY.HEARTBEAT}. |
| `{$NUT.ENERGY.GAPS.MAX}` | `15m` | Warning threshold for the time that was not counted within 1 day. |
| `{$NUT.ENERGY.RESET.MIN}` | `1` | Smallest fall of the cumulative energy, in kWh, that counts as a reset. |
| `{$NUT.ENERGY.CALIBRATION.POINTS.MIN}` | `1440` | Number of calibration points (1 per minute) after which the calibration should have succeeded. |
| `{$NUT.ENERGY.UNCERTAINTY.MAX}` | `20` | Information threshold for the uncertainty of the total power once calibrated, in % of this power. |
| `{$NUT.ENERGY.POWER.RISE.MAX}` | `30` | Warning threshold for the total power above its average of 7 days, in %. |
| `{$NUT.ENERGY.OTHERS.RISE.MAX}` | `50` | Warning threshold for the power of the other devices above its average of 7 days, in %. |
| `{$NUT.ENERGY.OTHERS.DROP.MAX}` | `50` | Warning threshold for the power of the other devices under its average of 7 days, in %. |
| `{$NUT.ENERGY.MONTH.RISE.MAX}` | `20` | Warning threshold for the average power of this month above the one of last month, in %. |
| `{$NUT.ENERGY.COST.PROJECTED.MAX}` | `0` | Budget of a month in {$NUT.ENERGY.CURRENCY}, compared with the projected cost at the tier 2 rate. 0 disables the alert. |

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with simulated values and the real windows of the long alerts.
- A new host, and a host without a reference server, raise no alert.
- **Not tested on a real host.** The thresholds about consumption were not compared with a real history.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`. One alert compares two months, so this test cannot pass before the 7th of a month:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 25 minutes
```

## License

MIT — see [`LICENSE`](LICENSE).
