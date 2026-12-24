# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/linux-hw-gpu/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 14 | the same, with two [corrections](#changed-alerts-and-rules) |
| Added alerts | — | 35 (6 on the host, 17 per graphics card, 2 per NVMe drive, 6 per interface, 4 per RDMA port) |
| Added items | — | 3 on the host, 10 per graphics card, 3 per NVMe drive, 2 per interface, 3 per RDMA port |
| Changes on the monitored host | — | none for 25 of the added alerts; 10 need the collector of this folder |
| Suits | a computer that is looked at every day | a workstation whose failures you want to see coming, a compute server |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

"Measured" values come from 220 hours of use, over five weeks, of one workstation: a small graphics card, one NVMe drive, three
interfaces and one RDMA port. It was started about 60 times in that period. **No graphics card failure happened**: thresholds about resets,
slowdowns, links and memory errors are not based on a real failure.

## A computer that is switched off raises nothing

| Situation | Workstation: `{$LHW.ALWAYS.ON}` = 0 (default) | Server: `{$LHW.ALWAYS.ON}` = 1 |
|---|---|---|
| Switched off, asleep, out of the network | nothing | *High* after 5m |
| Starting up | nothing (the standard version raises a *High* alert each time) | the alert closes |
| Running, but its collector is stopped | *High* after 2m | *High* after 2m |
| Hybrid laptop that puts its graphics card to sleep | nothing | nothing |

## Added alerts

The last column tells what the alert needs: "—" works with the collector of the standard version, "1.1" needs the one of this folder.

### Graphics card: lost or unstable

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| GPU [{#LHW.GPU}]: Card has disappeared | HIGH | 2m, if it was there within 7d | The standard version keeps the last values and says nothing | Card fallen off the bus, power cable | — |
| GPU [{#LHW.GPU}]: Card is unstable (>={$LHW.GPU.RESETS.MAX} resets in 24h) | HIGH | 3 in 24h | One reset can be a bug, several mean a failing card | Failing card or power supply, overclocking | 1.1 |
| GPU [{#LHW.GPU}]: Uncorrected memory error | HIGH | 1, stays open 1h | Results are wrong without any message | Failing memory of a compute card | 1.1 |
| GPU [{#LHW.GPU}]: Driver no longer answers | AVERAGE | 5m, card still on the bus and awake | Same silence as above | Driver not loaded after an update | — |
| GPU [{#LHW.GPU}]: Driver has reset the card | AVERAGE | 1, stays open 1h | The desktop comes back and nobody knows why a program has crashed | Hang of a game or of a computation | 1.1 |
| GPU [{#LHW.GPU}]: Repeated corrected memory errors (>{$LHW.GPU.ECC.CE.MAX} in 1h) | WARNING | 10 in 1h | Comes before the uncorrected ones | Same | 1.1 |
| GPU [{#LHW.GPU}]: PCIe link is slower than before | WARNING | a whole day below the best values of 30 days, with 4h of measurements | A bad contact lowers the performance without any error | Badly seated card, damaged riser | 1.1 |

### Graphics card: heat and clocks

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| GPU [{#LHW.GPU}]: Fan is stopped although the card is hot | HIGH | edge above 70 °C for 3m, 0 RPM. Measured: 0 RPM up to 48 °C, which is normal | The temperature alone rises too late | Failed fan, manual control left at 0 | — |
| GPU [{#LHW.GPU}]: Memory temperature critical | HIGH | 105 °C for 1m. Measured: 58 °C at most | The standard version stores it but only watches the hot spot | Worn thermal pads | — |
| GPU [{#LHW.GPU}]: Temperature critical | HIGH | 95 °C for 1m, cards without a hot spot sensor | Older cards had no temperature alert at all | Dust, failed fan | — |
| GPU [{#LHW.GPU}]: Slowed down by heat for 5m | AVERAGE | 5m | The card says itself that it has reached a limit, voltage regulators included | Same | 1.1 |
| GPU [{#LHW.GPU}]: Memory temperature elevated | WARNING | 95 °C for 1m | Same as the critical level | Same | — |
| GPU [{#LHW.GPU}]: Hot spot is far above the rest of the chip | WARNING | 40 °C for 10m. Measured: 3 °C | Seen long before the critical temperature | Dried thermal paste, loose cooler | — |
| GPU [{#LHW.GPU}]: Power limit holds the card far below its clock | WARNING | busy, limited and under 40% of its highest clock for 10m | Being at the limit is normal; being that slow is not | Limit left too low, missing power cable | 1.1 |
| GPU [{#LHW.GPU}]: Clock stays low although the card is busy | WARNING | over 90% busy, under 40% of the best clock of 30 days, for 10m | Everything looks normal, only slow | Card stuck in a low power state | — |

### Graphics card: memory

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| GPU [{#LHW.GPU}]: Video memory and shared memory are almost full | AVERAGE | 95% and 90% for 5m | The next allocation fails | Crash of a program or of the desktop | — |
| GPU [{#LHW.GPU}]: Video memory is almost full for 10m | WARNING | 95% for 10m. Measured: 27% on average, short peaks at 99% | Explains why everything stutters | Too many windows, model that is too big | — |

### NVMe drives

These two read `/sys` through the agent: they still work when the collector is stopped.

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| NVMe [{#LHW.NVME}] ({#LHW.NVME.MODEL}): Drive is dead or has disappeared | HIGH | 1m | The standard version only watches its temperature, which stays at the last value | Controller failure, loss of the drive | — |
| NVMe [{#LHW.NVME}] ({#LHW.NVME.MODEL}): PCIe link is slower than before | WARNING | 1h below the best values of 30 days | Half the lanes means half the speed, without any error | Bad contact, slot shared with another card | — |

### Network and RDMA

*Linux by Zabbix agent* also has alerts on a link that is down and on a lower speed. If it is linked to the same host, disable those of one
of the two templates.

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| NIC [{#LHW.NIC}]: Interface has disappeared | AVERAGE | 5m, except USB | Same silence as for the card | Driver lost after an update | — |
| NIC [{#LHW.NIC}]: Link is lost | WARNING | 5m, if it was up within 7d, except USB | An interface that was never connected raises nothing | Cable, switch without power | — |
| NIC [{#LHW.NIC}]: Link keeps going down and up | WARNING | 6 changes in 1h | Each cut is too short for the alert above | Failing cable or transceiver | — |
| NIC [{#LHW.NIC}]: Link speed is lower than before | WARNING | 10m below the best speed of 30 days | A damaged pair turns 1 Gb/s into 100 Mb/s without a word | Damaged cable | 1.1 |
| NIC [{#LHW.NIC}]: Frames in error | WARNING | 0.1/s over 10m. Measured: none in 220 h | The standard version stores the errors but does not watch them | Dirty or damaged cable | — |
| NIC [{#LHW.NIC}]: Frames are dropped before being sent | WARNING | 1/s over 10m. Measured: none in 220 h | Same | Link slower than the traffic | — |
| RDMA port [{#LHW.RDMA}]: Port has disappeared | AVERAGE | 5m, if it was there within 7d and no other one replaced it | The standard version keeps "active" for a port that is gone | RDMA driver not loaded | — |
| RDMA port [{#LHW.RDMA}]: Link keeps going down (>={$LHW.RDMA.DROPS.MAX} times in 1h) | WARNING | 3 in 1h | Each cut freezes the mounts for a while | Failing cable or transceiver | — |
| RDMA port [{#LHW.RDMA}]: Speed is lower than before | WARNING | 10m below the best speed of 30 days | Same as for an interface | Wrong or damaged cable | 1.1 |
| RDMA port [{#LHW.RDMA}]: Link errors | WARNING | 10 in 1h | Throughput collapses long before the link goes down | Dirty transceiver | 1.1 |

### Computer and collector

| Alert | Severity | Threshold | Why | Outage it would have shown | Needs |
|---|---|---|---|---|---|
| Host does not answer for {$LHW.SILENT.TIME} | HIGH | 5m, only if `{$LHW.ALWAYS.ON}` is 1 | Setting for a server | Server down | — |
| Linux hardware exporter: Collector keeps restarting (>={$LHW.RESTARTS.MAX} times in 1h) | AVERAGE | 5 in 1h | Each stop is too short for "No data" | Crash loop of the collector or of the computer | — |
| CPU is stuck at a low frequency (<{$LHW.CPU.FREQ.PCT.MIN}% of its best for 30m) | WARNING | 50% for 30m. Measured: 3.6 GHz reached in almost every hour | Everything is slow and no alert tells why | PROCHOT signal, failing power supply | — |
| Linux hardware exporter: Reading the sensors is slow (>{$LHW.POLL.MAX.WARN} ms for 5m) | WARNING | 500 ms for 5m. Measured: 3 ms, one peak at 755 | A driver that hangs answers slowly first | Card or drive about to hang | — |
| Linux hardware exporter: Failed units are not monitored | INFO | 0 active units for 10m | "Systemd has failed units" cannot work in that state | **Seen in production**: 0 active units for five weeks | — |
| Linux hardware exporter: Collector is too old for some alerts | INFO | version 1.0 | Tells that some alerts of this page are silent | — | — |

## Changed alerts and rules

| Alert or rule | Change | Why |
|---|---|---|
| Linux hardware exporter: No data from collector | `nodata()` reads the sequence number instead of the raw document, and the agent must have answered 3 times in the same 2 minutes | The document keeps no history, so Zabbix cannot evaluate the standard expression and **the alert never fires**. The second condition keeps it silent when the computer is off |
| Linux hardware exporter: Collector sequence stalled | Window of 2m, and a value older than 1m is needed | After a start, the first value alone is both the minimum and the maximum: the standard version raises a *High* alert **at every start**. Seen in production, 92 times in 33 days |
| Get raw JSON (item) | A missing file is ignored instead of being an error | The file is missing while the collector is stopped, and for a moment at every start. About 100 items went into error, and those that the computer does not feed stayed there, which can mute an alert. "No data from collector" tells it instead |
| Physical network interfaces discovery | An override removes two alerts from USB interfaces | Docks and phones come and go |

When a host moves from the standard version, its two old alerts stay on it: delete them by hand.

## Changes in the collector (1.1.0)

- The service runs as `zabbix`, the user of the agent. With the made-up user of the standard version, the D-Bus daemon refuses the connection:
  `systemctl` fails and the collector sends 0 failed units.
- More readings, every 30s and without any new process: `gpu_metrics`, `pp_dpm_sclk`, PCIe link, `/sys/class/devcoredump`, `ras/`, speed of the
  interfaces, rate and error counters of the RDMA ports.

## What this template cannot see

- **Resets of cards on a kernel without `CONFIG_DEV_COREDUMP`**, and two resets within 5 minutes, which count for one.
- **Reasons for a slowdown on some cards**: the driver gives a common format since `gpu_metrics` 1.3 (RX 6000 and later) and 2.2 (integrated
  graphics). With other cards, the two alerts stay silent.
- NVIDIA and Intel graphics cards: see `nvidia-gpu-pcp/` in the standard templates.
- Memory pressure, swap, killed processes, restart loops of services, TCP and UDP losses, ECC memory of the computer: `linux-kernel-hw/`, extended
  version. Nothing is repeated here, so both can be linked to the same host.
- Wear and errors of the drives (SMART): *SMART by Zabbix agent 2*.
