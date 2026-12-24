# Linux Workstation Hardware and AMD GPU by Zabbix agent, extended alerts

Zabbix template (export `7.0`) for the hardware of a Linux workstation or compute server: AMD graphics cards, CPU, NVMe drives, network
interfaces, RDMA ports. It is the [standard template](../../zabbix-templates/linux-hw-gpu/) with the same items and keys and **35 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Workstation or server: one setting

| Your computer | `{$LHW.ALWAYS.ON}` | What happens when it stops answering |
|---|---|---|
| **Workstation, laptop**: switched off at night, or asleep | `0` (default) | Nothing: no alert, day or night |
| **Server**: always on | `1` | *High* alert after `{$LHW.SILENT.TIME}` (5m) |

While the computer runs, both raise the same alerts. *Linux by Zabbix agent* has its own alert on an agent that does not answer, whatever
this setting is: on a workstation, disable it on the host.

To be woken up only by what cannot wait, send *High* and above to the phone. Here, *High* means a card, a drive or a server that is lost, wrong
results, a dangerous temperature, or a collector that stopped while the computer runs.

## What works without the new collector, and what needs it

| | Collector of the standard version (1.0) | Collector of this folder (1.1.0) |
|---|---|---|
| Alerts of the standard version | yes, except failed systemd units | yes |
| Card, driver, drive, interface or RDMA port lost | yes | yes |
| Temperatures, stopped fan, video memory, stuck clocks | yes | yes |
| Link lost or unstable, frames in error, NVMe link | yes | yes |
| **Driver resets, slowdown by heat or power, PCIe link of the card, ECC memory of the card** | no | yes |
| **Lower speed of an interface, speed and errors of an RDMA port** | no | yes |

The new collector still starts no process every second, needs no privilege and only reads `/sys` and `/proc`. It runs as the user of the
agent, `zabbix`.

## Requirements

- Zabbix server 7.0 or later; Zabbix agent or agent 2 with passive checks.
- Python 3.9 or later and systemd on the computer.
- For the graphics cards: the `amdgpu` driver of the kernel.

## Installation

1. Install or update the collector (your configuration is kept):

```bash
sudo bash files/install.sh
```

2. Import `template_linux_hw_gpu_zabbix_agent.yaml` and link it to the host.
3. For a server, set `{$LHW.ALWAYS.ON}` to `1` on the host.

To go back: run `files/install.sh` of the standard version, then link the standard template again.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$LHW.ALWAYS.ON}` | `0` | 0 - computer that is switched off or sleeps: its silence raises nothing. 1 - server: its silence raises a High alert. |
| `{$LHW.SILENT.TIME}` | `5m` | Time without any answer of the agent before the alert, when {$LHW.ALWAYS.ON} is 1. |
| `{$LHW.COLLECTOR.TIME}` | `2m` | Time without data from the collector while the agent answers. At least 4 times {$LHW.INTERVAL.SLOW}. |
| `{$LHW.RESTARTS.MAX}` | `5` | Average threshold for the number of collector restarts within 1h. Each start of the computer counts for one. |
| `{$LHW.POLL.MAX.WARN}` | `500` | Warning threshold (ms) for the average time that one reading of the sensors takes. |
| `{$LHW.CPU.FREQ.PCT.MIN}` | `50` | Warning threshold: highest frequency of any core within 30m, in % of the highest one of the last 30 days. |
| `{$LHW.SEEN.TIME}` | `7d` | A graphics card or an RDMA device is expected if it was seen within this period. |
| `{$LHW.GPU.MEM.MAX.WARN}` | `95` | Warning threshold (°C) for the temperature of the video memory. Card context allowed. |
| `{$LHW.GPU.MEM.MAX.CRIT}` | `105` | High threshold (°C) for the temperature of the video memory. Card context allowed. |
| `{$LHW.GPU.EDGE.MAX.CRIT}` | `95` | High threshold (°C) for the edge temperature of cards without a hot spot (junction) sensor. Card context allowed. |
| `{$LHW.GPU.HOTSPOT.GAP.MAX}` | `40` | Warning threshold (°C) for the difference between the hot spot and the edge of the chip. Card context allowed. |
| `{$LHW.GPU.FAN.EDGE.MIN}` | `70` | Edge temperature (°C) above which the fan must turn. Many cards stop it on purpose below 50-60 °C. Card context allowed. |
| `{$LHW.GPU.BUSY.MIN}` | `90` | The clock of the card is judged only when it is busier than this (%). |
| `{$LHW.GPU.CLOCK.PCT.MIN}` | `40` | Warning threshold: clock of a busy card, in % of its highest clock. Card context allowed. |
| `{$LHW.GPU.VRAM.PCT.MAX}` | `95` | Warning threshold (%) for the use of the video memory. Card context allowed. |
| `{$LHW.GPU.GTT.PCT.MAX}` | `90` | Average threshold (%) for the use of the system memory lent to the card, when the video memory is full too. |
| `{$LHW.GPU.RESETS.MAX}` | `3` | High threshold for the number of driver resets within 24h. |
| `{$LHW.GPU.ECC.CE.MAX}` | `10` | Warning threshold for the number of corrected memory errors of a card within 1h. |
| `{$LHW.NIC.REMOVABLE.MATCHES}` | `^(enx\|usb\|wwx\|enp.*u[0-9])` | Interfaces that come and go (USB, docks, phones): no alert when they disappear or lose their link. |
| `{$LHW.NIC.LINK.CHANGES.MAX}` | `6` | Warning threshold for the number of times a link goes down or up within 1h. Interface context allowed. |
| `{$LHW.NIC.ERRORS.MAX}` | `0.1` | Warning threshold for the frames in error per second, received and sent, over 10m. Interface context allowed. |
| `{$LHW.NIC.DROPS.MAX}` | `1` | Warning threshold for the frames per second dropped before being sent, over 10m. Interface context allowed. |
| `{$LHW.RDMA.DROPS.MAX}` | `3` | Warning threshold for the number of times an RDMA port leaves the active state within 1h. |
| `{$LHW.RDMA.ERRORS.MAX}` | `10` | Warning threshold for the link errors of an RDMA port within 1h. Port context allowed. |

"Context allowed" means that one object can have its own value, for example `{$LHW.GPU.FAN.EDGE.MIN:"card1"}` = `80`.

Good to know:

- The alerts that say "than before" compare with the last 30 days, and need at least 24 hours of measurements on previous days. If you
  change something on purpose (slower switch, other slot), they close when the old values are 30 days old; until then, disable the alert.
- Remove a card, a drive or an interface on purpose and its alert stays open for 7 days at most.
- Keep `{$LHW.HEARTBEAT}` at `1m`: several windows count on it.
- The alerts on a missing card or RDMA port look at the number of devices too: a card that becomes `card0` instead of `card1` raises nothing.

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
