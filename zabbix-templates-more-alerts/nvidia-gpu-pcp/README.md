# NVIDIA GPU through PCP and Zabbix agent 2, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for NVIDIA graphics cards watched through the
[`nvidiasmi` module of PCP](../../pcp-pmdas/nvidiasmi/) and [`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). It tells you that a card has
fallen off the bus, that its fan does not turn, that it is slower than before, that the driver needs a restart, and what to do about it. It is the
[standard template](../../zabbix-templates/nvidia-gpu-pcp/) with the same items and keys, **13 more alerts** and 15 corrected ones.

**A computer that is switched off, asleep, starting up, or that cuts its card to save energy raises nothing.**
See [how](COMPARISON.md#a-computer-that-is-switched-off-raises-nothing).

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. Install the module, the plugin and the two profiles as for the [standard version](../../zabbix-templates/nvidia-gpu-pcp/README.md#deployment--validation). The files are the same in both versions.
2. Import one of the two templates and link it to the host:
   - `template_nvidia_gpu_pcp_agent2.yaml`: Zabbix connects to the computer (passive checks);
   - `template_nvidia_gpu_pcp_agent2_active.yaml`: the computer connects to Zabbix (active checks), for a laptop that changes network.
3. On a desktop or a server, set `{$NVGPU.CARD.ALWAYS.ON}` to 1 on the host: a card that is missing, or a driver that does not load, then raises a *High* alert.

The module reads the card every second, which can keep the card of a laptop awake and use its battery. If this matters, set a longer `loop_ms` in
`nvidiasmi.conf` together with `{$NVGPU.FAST.INTERVAL}` and `{$NVGPU.SAMPLE.AGE.WARN}`, or do not install the module on this laptop.

## Limits to adjust first

| Case | Macro |
|---|---|
| Laptop that reaches 85 °C in games | `{$NVGPU.TEMP.WARN}`, `{$NVGPU.HEAT.PCT}` |
| Laptop used for games on battery | `{$NVGPU.CLOCK.PCT.MIN}`, lower; `{$NVGPU.BRAKE.TIME}`, longer |
| Card that starts its fan late | `{$NVGPU.FAN.TEMP.MIN}` |
| Video memory filled on purpose by a language model | `{$NVGPU.VRAM.WARN}`, `{$NVGPU.VRAM.CRIT}` |
| External card that you unplug | disable "GPU disappeared from nvidia-smi" for it |

If you change an interval, keep a unit (`1s`, `30s`): the alerts use it to count the values.

## Macros

The macros of the standard version are unchanged. Added ones, where the context is the UUID of the card (`GPU-...`):

| Macro | Default | Description |
| --- | --- | --- |
| `{$NVGPU.CARD.ALWAYS.ON}` | `0` | 0 - the computer may cut its card to save energy: a card that is not there raises nothing. 1 - desktop or server: no card at all raises a High alert. |
| `{$NVGPU.DOWN.TIME}` | `2m` | Time without any fresh sample of nvidia-smi before the alert. |
| `{$NVGPU.NODATA.VALUES}` | `2m` | Time without the values of the module, or without the temperature of a card, while the rest still answers, before the alert. |
| `{$NVGPU.NODATA.SLOW}` | `5m` | Time without slow values, while the fast ones arrive, before the alert. |
| `{$NVGPU.RESTARTS.MAX}` | `5` | Warning threshold for the number of times nvidia-smi was started again within 1 hour. |
| `{$NVGPU.SAMPLE.AGE.WARN}` | `2` | Warning threshold for the usual age of a sample, in seconds. It is about half a second with one reading per second; raise it if loop_ms is longer than 1000. |
| `{$NVGPU.FAN.TEMP.MIN}` | `70` | Core temperature (°C) above which the fan must turn. Many cards stop it on purpose below 50-60 °C. Accepts the GPU UUID as context. |
| `{$NVGPU.HEAT.PCT}` | `80` | Warning threshold for the share of the last 15 minutes during which heat has slowed the card down, in %. Accepts the GPU UUID as context. |
| `{$NVGPU.BRAKE.TIME}` | `2m` | Period of which the hardware power brake or slowdown must take at least half before the alert. Accepts the GPU UUID as context. |
| `{$NVGPU.BUSY.MIN}` | `90` | The clock of a card is judged only when the card is busier than this, in %. |
| `{$NVGPU.CLOCK.PCT.MIN}` | `40` | Warning threshold for the clock of a busy card, in % of its highest clock. Accepts the GPU UUID as context. |

## Tested

- Imported by the import code of Zabbix 7.0, 7.4 and 8.0.
- Live test on a disposable Zabbix 8.0 server, passive and active versions: each of the 13 added alerts and the 15 corrected ones fired once and recovered.
- With the default macros, on a new host without any value and then with 26 hours of history, and with unreadable values: no trigger in the unknown state, no unsupported item, no problem. One of the simulated cards is hot, busy, and gives neither fan, clock limit, PCIe link nor ECC.
- An ordinary day of a computer (busy card, switched off, started again, card cut to save energy, card back): nothing fired.
- The live tests found that five alerts stayed in the unknown state for a card that does not give every value: Zabbix also evaluates the recovery expression while the alert is closed. This is corrected.
- **Not tested on a real card or a real host.** The thresholds were not compared with a real history, and the failures themselves were only simulated.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of the common
`live_test.py`. `tools/live_quiet.py` plays the ordinary life of a computer, which must raise nothing. Use a new server for each of them:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .      # about 45 minutes for the two templates
../tools/disposable-zabbix.sh run python3 -u -B tools/live_quiet.py      # about 1 hour
```

## License

MIT, see [`LICENSE`](LICENSE).
