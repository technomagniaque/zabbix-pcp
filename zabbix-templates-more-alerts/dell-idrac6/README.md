# Dell iDRAC6 by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for the iDRAC6 of the 11th generation of Dell PowerEdge servers. It tells you
that the hardware has a problem, **which part it is**, and when the iDRAC6 itself can no longer be trusted. It is the
[standard template](../../zabbix-templates/dell-idrac6/) with the same items and keys and **34 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## What works without traps, and what needs them

An iDRAC6 answers a single health value for the whole server. The name of the failed part is only in the traps that it sends.

| | Nothing to configure | With traps |
|---|---|---|
| Alerts of the standard version | yes | yes |
| Lasting critical state, unstable, unknown or missing health | yes | yes |
| iDRAC6 silent or restarting, address changed, SNMP requests refused | yes | yes |
| **Fan, power supply, redundancy, temperature, voltage, battery, cover, processor, full log, watchdog, power, SD card** | no, these alerts stay silent | yes |

## Installation

1. Import `template_dell_idrac6_snmp.yaml`.
2. On the host, add an SNMP interface (SNMPv2, address of the iDRAC6, port 161, its community) and link the template.
3. Configure the traps, as below.

## Configure the traps

**On the Zabbix server**, follow the [Zabbix manual](https://www.zabbix.com/documentation/current/en/manual/config/items/itemtypes/snmptrap):
`snmptrapd` with a trap receiver, and `StartSNMPTrapper=1`. The receiver must write the number of the trap, as `zabbix_trap_receiver.pl` does.
The address of the SNMP interface of the host must be the one of the iDRAC6: Zabbix uses it to find the host.

**On the iDRAC6**, in its web page (names of firmware 1.95 and later):

1. *System > Alerts > Platform Events*: tick *Enable Platform Event Filter Alerts*, then *Generate Alert* for each event. Leave the *action*
   on *None*, unless you want the iDRAC6 to stop or restart the server.
2. *System > Alerts > Traps Settings*: enter the address of the Zabbix server, enable it, and enter the community. Dell asks for the same one as for reading.
3. Click *Send* under *Test Trap*. The item "Last platform event" must show `[test] info: Test trap (1001)`. If the raw text only arrives
   in "SNMP traps (fallback)", the test trap of your firmware has another number; if nothing arrives, check the firewall (UDP 162).

A trap travels in clear text, community included: keep it on a management network.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$IDRAC6.CRITICAL.TIME}` | `10m` | High threshold for the time spent in critical state. |
| `{$IDRAC6.STATUS.CHANGES.MAX}` | `4` | Warning threshold for the number of changes of the overall health status within 24h. |
| `{$IDRAC6.STATUS.NODATA}` | `13h` | Average threshold for the time without any health status while SNMP answers. Must be more than twice the heartbeat of the item (6h). |
| `{$IDRAC6.SILENT.TIME}` | `30m` | Average threshold for the time without any SNMP answer. |
| `{$IDRAC6.RESTART.COUNT.MAX}` | `3` | Average threshold for the number of restarts of the iDRAC6 within 24h. |
| `{$IDRAC6.INTERVAL.SNMPSTATS}` | `5m` | Polling interval of the counter of refused SNMP requests. |
| `{$IDRAC6.BADCOMMUNITY.MAX}` | `10` | Warning threshold for the number of SNMP requests refused within 1h because of a wrong community. |
| `{$IDRAC6.TRAP.KEEP}` | `1d` | An alert raised by a trap closes after this time without another trap of the same kind, if the overall health is OK. |

Good to know:

- An alert raised by a trap closes when the "cleared" event has come and the overall health is OK. Otherwise it closes after
  `{$IDRAC6.TRAP.KEEP}` once the health is OK, or by hand (wait 2 minutes, or it opens again once). "System event log is full" waits for the log to be cleared.
- "Platform Events" of the iDRAC6 are described by Dell for a problem that appears. Whether the "cleared" event is sent depends on the
  firmware: this is why the two other ways exist.
- `{$IDRAC6.SILENT.TIME}` must stay above the time that the iDRAC6 needs to restart (a few minutes).
- An iDRAC6 is slow. If yours answers late, raise `{$IDRAC6.INTERVAL.SLOW}` to `1m` or `2m`; no alert depends on 30 seconds.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with traps written in the format of `zabbix_trap_receiver.pl`.
- The values read by polling were checked on a real iDRAC6 (firmware 2.92). **The traps were not**: their numbers come from Dell's
  `DcAsfSrv.mib` (DELL-ASF-MIB) and the list of events from the iDRAC6 user's guide.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 20 minutes
```

## License

MIT — see [`LICENSE`](LICENSE).
