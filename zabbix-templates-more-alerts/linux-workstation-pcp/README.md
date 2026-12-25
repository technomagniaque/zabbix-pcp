# Linux workstation telemetry through PCP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for a Linux workstation watched through Performance Co-Pilot (PCP) and
[`zabbix-agent2-plugin-pcp`](../../zabbix-agent2-plugins/). It tells you that a disk is failing, that an NFS share refuses your files or has become
slow, that the collection itself has stopped, and what to do about it. It is the [standard template](../../zabbix-templates/linux-workstation-pcp/)
with the same items and keys and **20 more alerts**.

**A computer that is switched off, asleep or starting up raises nothing.** See [how](COMPARISON.md#a-computer-that-is-switched-off-raises-nothing).

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. Install the plugin and its two profiles as for the [standard version](../../zabbix-templates/linux-workstation-pcp/README.md#deployment). The files are the same in both versions.
2. Import one of the two templates and link it to the host:
   - `template_linux_workstation_pcp_agent2.yaml`: Zabbix connects to the computer (passive checks);
   - `template_linux_workstation_pcp_agent2_active.yaml`: the computer connects to Zabbix (active checks), for a laptop that changes network.
3. The alerts about disks need the `smart` module of PCP, and those about NFS shares the `nfsclient` module: run `./Install` as root in
   `/var/lib/pcp/pmdas/smart/` and `/var/lib/pcp/pmdas/nfsclient/`. Without them, these alerts do not exist and nothing is in error.

To watch the memory, the services, the graphics card and the network as well, add [`linux-kernel-hw`](../linux-kernel-hw/) and
[`linux-hw-gpu`](../linux-hw-gpu/). Nothing is announced twice, except a process killed for lack of memory.

## Limits to adjust first

| Case | Macro |
|---|---|
| SSD that accepts 70 °C | `{$PCPWS.SMART.TEMP.WARN:"sda"}`, `{$PCPWS.SMART.TEMP.HIGH:"sda"}` |
| Old disk whose replaced sectors no longer increase | `{$PCPWS.SMART.REALLOC.WARN:"sda"}`, just above the present number |
| USB disk that you unplug often | disable "Disk no longer gives any value" for it, or close the problem by hand |
| Share behind a slow link or a VPN | `{$PCPWS.NFS.READ.MS.MAX:"/mount/point"}`, `{$PCPWS.NFS.WRITE.MS.MAX:"/mount/point"}` |

If you change an interval, keep a unit (`1s`, `30s`): the alerts use it to count the values.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$PCPWS.NODATA.SLOW}` | `5m` | Time without slow values, while the computer is running, before the alert. |
| `{$PCPWS.NODATA.KERNEL}` | `2m` | Time without kernel values, while pmcd answers, before the alert. |
| `{$PCPWS.FAST.VALUES.MIN}` | `90` | Warning threshold for the share of the expected fast values received, in %. |
| `{$PCPWS.FAST.VALUES.OFF}` | `50` | Share of the expected fast values, in %, under which the computer is taken as switched off or asleep during a part of the time. |
| `{$PCPWS.FETCH.SLOW.MS}` | `1000` | A fast reading that takes longer than this, in ms, means that pmcd was blocked. |
| `{$PCPWS.FETCH.SLOW.COUNT}` | `5` | Warning threshold for the number of blocked readings within 10 minutes. |
| `{$PCPWS.PMCD.LOST.MAX}` | `5` | Warning threshold for the number of times pmcd was lost and came back within 1 hour. |
| `{$PCPWS.PMDA.FAILS.MAX}` | `3` | Warning threshold for the number of times a module of pmcd was seen stopped within 1 hour. Accepts the module name as context. |
| `{$PCPWS.NFS.ERRORS.MIN}` | `10` | Number of failed NFS requests within 10 minutes under which nothing is said. Accepts the mount point as context. |
| `{$PCPWS.NFS.ERRORS.PCT}` | `10` | Threshold for the share of failed NFS requests within 10 minutes, in %. Accepts the mount point as context. |
| `{$PCPWS.NFS.OPS.MIN}` | `1` | NFS requests per second, averaged over 5 minutes, under which the response time is not judged. |
| `{$PCPWS.NFS.READ.MS.MAX}` | `500` | Warning threshold for the average response time of the NFS reads, in ms. Accepts the mount point as context. |
| `{$PCPWS.NFS.WRITE.MS.MAX}` | `3000` | Warning threshold for the average response time of the NFS writes, in ms. Many writes wait together, so it is normally longer than for the reads. Accepts the mount point as context. |
| `{$PCPWS.SMART.TEMP.WARN}` | `55` | Warning threshold for the temperature of a disk, in °C. Accepts the disk name as context. |
| `{$PCPWS.SMART.TEMP.HIGH}` | `65` | High threshold for the temperature of a disk, in °C. Accepts the disk name as context. |
| `{$PCPWS.SMART.PENDING.AVG}` | `1` | Average threshold for the number of sectors that a disk cannot read. Accepts the disk name as context. |
| `{$PCPWS.SMART.PENDING.HIGH}` | `10` | High threshold for the number of sectors that a disk cannot read. Accepts the disk name as context. |
| `{$PCPWS.SMART.REALLOC.WARN}` | `1` | Warning threshold for the total number of replaced sectors. Once the disk is accepted as it is, set a higher value with the disk name as context. |
| `{$PCPWS.SMART.REALLOC.NEW.AVG}` | `1` | Average threshold for the number of sectors replaced within {$PCPWS.SMART.REALLOC.WINDOW}. |
| `{$PCPWS.SMART.REALLOC.NEW.HIGH}` | `10` | High threshold for the number of sectors replaced within {$PCPWS.SMART.REALLOC.WINDOW}. |
| `{$PCPWS.SMART.REALLOC.WINDOW}` | `1h` | Period in which newly replaced sectors are looked for. The computer must have been running during the whole period. |
| `{$PCPWS.SMART.NODATA}` | `15m` | Time without values of a disk, while the computer is running, before the alert. Accepts the disk name as context. |

## Tested

- Imported by the import code of Zabbix 7.0, 7.4 and 8.0.
- Live test on a disposable Zabbix 8.0 server, passive and active versions: each of the 20 added alerts and "pmcd unreachable" fired once and recovered. Nothing fired while the computer was switched off or starting.
- With the default macros, on a new host without any value and then with normal values: no trigger in the unknown state, no unsupported item, no problem.
- The live test found that "Slow values stopped arriving" could fire when the linux module of pmcd came back. This is corrected.
- The meaning of the NFS, SMART and module status values was checked in the source code of PCP.
- **Not tested on a real host.** The thresholds were not compared with a real history, and the failures themselves were only simulated.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` (and `tools/live_defaults.py` for the default macros) instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 45 minutes for the two templates
```

## License

MIT, see [`LICENSE`](LICENSE).
