# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/nvidia-gpu-pcp/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 16 | the same, 15 of them with a [correction](#changed-alerts) |
| Added alerts | — | 13 (6 on the collector, 7 per card) |
| Added items | — | none |
| Changes on the monitored host | — | none |
| Suits | a server that is always on, watched for its graphs | a workstation, a laptop, a computing server whose failures you want to see coming |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

The thresholds were **not compared with the history of a real card**. They are macros: adjust them after a few days.

## A computer that is switched off raises nothing

| Situation | What happens |
|---|---|
| Switched off, asleep, out of the network | nothing. An alert about missing values also needs recent values from another source of the same computer |
| Starting up, waking up | nothing: a duration is counted in values received, so an alert "for 10m" needs 10 minutes of use |
| Laptop that cuts its card, driver not loaded | nothing, unless `{$NVGPU.CARD.ALWAYS.ON}` is 1 |
| Problem already open when the computer is switched off | an alert about missing values closes, the others stay open until the next value |

For a desktop or a server, **set `{$NVGPU.CARD.ALWAYS.ON}` to 1**: otherwise a driver that does not load after an update looks like a card that was cut on purpose.

## Collector

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| NVIDIA GPU: A card has stopped answering its driver | HIGH | the message of nvidia-smi, twice in 2m | The message is stored but not watched. The standard version only says that the collector is down | Card fallen off the PCIe bus (Xid 79): failing card, power cable, power supply |
| NVIDIA GPU: Driver was updated without a restart of the computer | AVERAGE | same, "version mismatch" | No new program can use the card, and the reason is hard to find | Automatic update of the driver |
| NVIDIA GPU: Values are missing although pmcd answers | AVERAGE | 2m, computer running | pmcd still answers, so the standard version does not name the cause | `nvidiasmi` module stopped or not installed again after an update |
| NVIDIA GPU: Slow values stopped arriving (nothing for {$NVGPU.NODATA.SLOW}) | AVERAGE | 5m, computer running | Only the fast profile is watched | Profile file missing: memory errors (ECC) are no longer watched |
| NVIDIA GPU: nvidia-smi keeps stopping (>={$NVGPU.RESTARTS.MAX} times in 1h) | WARNING | 5 in 1h, closes after 30m without any | Each stop is too short for the other alerts | Unstable driver or card |
| NVIDIA GPU: nvidia-smi answers slowly (sample usually older than {$NVGPU.SAMPLE.AGE.WARN}s for 10m) | WARNING | median age over 2s for 10m, closes under 1.5s. Expected: about 0.5s with one reading per second | The age is only watched once everything has stopped | Card that is about to hang |

## Card

| Alert | Severity | Threshold | Why | Outage it would show |
|---|---|---|---|---|
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Fan is stopped although the card is hot (>{$NVGPU.FAN.TEMP.MIN:"{#GPU.INST}"}°C for 3m) | HIGH | 0% and more than 70 °C for 3m, closes when it turns | The temperature alone rises too late | Manual fan control left at 0 |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Card answers but no longer gives its temperature | AVERAGE | 2m, if it was given within a day | The items keep their last value and no temperature alert can open | `ERR!` in nvidia-smi: card that hangs |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Slowed down by heat (>={$NVGPU.HEAT.PCT:"{#GPU.INST}"}% of the last 15m) | WARNING | 80% of 15m, closes under 40% of 5m | The card is slower than it should be | Dust, dried thermal paste |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Power limit holds the card far below its clock (<{$NVGPU.CLOCK.PCT.MIN:"{#GPU.INST}"}% for 10m) | WARNING | over 90% busy, at the power limit and under 40% of the highest clock for 10m | Being at the limit is normal; being that slow is not | Limit left too low, small charger |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Clock stays low although the card is busy (<{$NVGPU.CLOCK.PCT.MIN:"{#GPU.INST}"}% for 10m) | WARNING | same, without heat, power limit or hardware slowdown | Everything looks normal, only slow | Card stuck in a low power state, clocks locked by hand |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): PCIe link is slower than before | WARNING | 30m below the best lanes or generation of 30 days, with 5m over 50% busy | Half the lanes means half the transfers, without any error. An idle link slows down on purpose, so only a card that has worked is judged | Badly seated card, damaged riser |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): ECC memory protection has been switched off | WARNING | protection seen within a day, closes after a day | Without it, a memory error gives wrong results in silence | Protection lost after maintenance |

One cause, one alert: in each group, the lower level waits for the higher one, and the alerts about a card wait for those about the collector.

## Changed alerts

| Alert | Change and reason |
|---|---|
| NVIDIA GPU: pmcd unreachable by Agent 2 plugin | The standard one fires on the first reading alone, so at a start of the computer when the agent is ready before pmcd; this one needs one minute of readings |
| NVIDIA GPU: nvidiasmi PMDA collector down or no GPU present | A laptop that cuts its card to save energy raised a High alert; no card at all now needs {$NVGPU.CARD.ALWAYS.ON} = 1. Two minutes instead of 30 seconds, for the driver to come back after a sleep |
| NVIDIA GPU: nvidiasmi PMDA sample data stale | A late sample also stops the collector state, so the standard version raises two High alerts for one cause; this one is left for a collector that still says it is up |
| NVIDIA GPU: persistent nvidia-smi process restarted | While a card is cut, nvidia-smi is started again every 30 seconds and the alert opened and closed all day |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): GPU disappeared from nvidia-smi | Nodata() is also true when the computer is switched off or asleep: the standard one raised a High alert each time. This one needs another card that still answers, and closes after one day for a card that was removed |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Core temperature critical (>{$NVGPU.TEMP.CRIT} °C) | A first reading, alone in its window, is both its minimum and its maximum: one hot value after a start or a sleep was enough; it now closes 3 °C under its limit, otherwise a card that stays around the limit opens and closes it again and again |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Core temperature elevated (>{$NVGPU.TEMP.WARN} °C) | A first reading, alone in its window, is both its minimum and its maximum: one hot value after a start or a sleep was enough; it now closes 3 °C under its limit, otherwise a card that stays around the limit opens and closes it again and again; it waits for the alert about a stopped fan |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Memory temperature critical (>{$NVGPU.MEM_TEMP.CRIT} °C) | A first reading, alone in its window, is both its minimum and its maximum: one hot value after a start or a sleep was enough; it now closes 3 °C under its limit, otherwise a card that stays around the limit opens and closes it again and again |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Memory temperature elevated (>{$NVGPU.MEM_TEMP.WARN} °C) | A first reading, alone in its window, is both its minimum and its maximum: one hot value after a start or a sleep was enough; it now closes 3 °C under its limit, otherwise a card that stays around the limit opens and closes it again and again |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): VRAM usage critical (>{$NVGPU.VRAM.CRIT}%) | It closes 2% under its limit, otherwise it opens and closes around the limit |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): VRAM usage high (>{$NVGPU.VRAM.WARN}%) | It closes 2% under its limit, otherwise it opens and closes around the limit |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Thermal throttling active | One second of software slowdown raised a High alert, which is normal for a laptop in a game. High is kept for the hardware protection, 15 seconds within a minute; the software slowdown has its own Warning alert |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Hardware power brake / slowdown active | NVIDIA says that this flag may also be reported during a clock change, and one second was enough; it must now take half of {$NVGPU.BRAKE.TIME}. A slowdown by heat no longer raises it too |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Sustained software power-cap throttling | A first reading, alone in its window, is both its minimum and its maximum: one value after a start or a sleep was enough |
| NVIDIA GPU {#GPU.INDEX} ({#GPU.NAME}): Corrected ECC errors increasing | The standard one closes 30 seconds later and nobody sees it, and it misses slow errors; the errors are now counted over one hour |

When a host moves from one version to the other, the previous form of these alerts can stay on it: delete it by hand.

## Cost of the long windows

Zabbix keeps the values read by a trigger in its value cache. Per item, with the default intervals:

| Alerts | Window | Values in the cache |
|---|---|---|
| nvidia-smi keeps stopping (state of the collector) | 1h, every second | about 3600 |
| PCIe link (3 items per card) | 30m, every second | about 1800 |
| Slowed down by heat | 15m, every second | about 900 |
| Clock, power limit (5 items per card), age of the samples | 10m, every second | about 600 |
| ECC switched off, cards with ECC only | 1 day, every 30s | about 2900 |
| Best PCIe link | 30 days, hourly trends | 720 trends |

## Not covered

| Subject | Where |
|---|---|
| Computer that must always be on | `{$LHW.ALWAYS.ON}` in [`linux-hw-gpu`](../linux-hw-gpu/) |
| AMD graphics cards, NVMe drives, network interfaces | [`linux-hw-gpu`](../linux-hw-gpu/) |
| Holes in the values, pmcd that is slow or lost again and again, state of each module of pmcd | [`linux-workstation-pcp`](../linux-workstation-pcp/). If both are linked to the host, a stopped `nvidiasmi` module opens one alert in each |
| Memory of the computer, killed processes, failed services | [`linux-kernel-hw`](../linux-kernel-hw/) |
| Fan that is blocked | No alert: NVIDIA gives the speed that the fan is **asked** to turn at. The temperature alerts show the effect |
| Driver that hides a card at a start of a laptop | No alert: it looks like a card that was cut. Set `{$NVGPU.CARD.ALWAYS.ON}` to 1 if the card must be there |
| Margin before the limit of the card (tlimit) | No alert of its own: the two alerts about a slowdown by heat already follow the limit that NVIDIA gives to each card |
| Lifetime ECC errors, retired memory pages, Xid number | No item for them in this template |
