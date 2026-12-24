# MikroTik RouterOS by SNMP, extended alerts

Zabbix template (export `7.0`, for Zabbix 7.0, 7.4 and 8.0) for MikroTik routers and switches under RouterOS 7. It tells you that the
Internet access, a port, a cable, a module, a power supply or the router itself has a problem, and what to do about it. It is the
[standard template](../../zabbix-templates/mikrotik-mib/) with the same items and keys and **43 more alerts**.

> Link this version **or** the standard one to a host, never both. To choose, and to move from one to the other without losing the
> history, read the [guide](../README.md). Every added alert, its threshold and its reason: [COMPARISON.md](COMPARISON.md).

## Installation

1. On the router, enable SNMP for the address of the Zabbix server only.
2. Import `template_mikrotik_mib_snmp.yaml`.
3. On the host, add an SNMP interface (SNMPv2, port 161, its community) and link the template.
4. Tell it which ports matter, as below.

## Tell it which ports matter

A port unplugged on purpose must not wake you up. So no *High* alert about a lost link exists until a port is declared, with a macro on the host
and the interface name as context:

| Macro on the host | Value | Effect |
| --- | --- | --- |
| `{$MIKROTIK.IF.WAN:"ether1"}` | `1` | Internet access: down, silent or unstable. Interfaces named `pppoe-out…` and `lte…` are already declared |
| `{$MIKROTIK.IF.CRITICAL:"sfp-sfpplus1"}` | `1` | Port that must never go down: uplink, server, access point |
| `{$MIKROTIK.IF.TUNNEL:"wg-site2"}` | `1` | VPN tunnel that always has traffic, for example with a keepalive |
| `{$MIKROTIK.IF.BANDWIDTH:"pppoe-out1"}` | `500M` | Real bandwidth of the line. Without it, a PPPoE interface has no speed and no saturation alert |
| `{$MIKROTIK.IF.SPEEDCONTROL:"ether8"}` | `0` | Computer that lowers its speed when it sleeps |
| `{$MIKROTIK.IFCONTROL:"ether8"}` | `0` | No alert at all when this link goes down or keeps changing |

Several ports at once: `{$MIKROTIK.IF.CRITICAL:regex:"^(ether2|ether3)$"}`. An interface **disabled** in RouterOS never raises the *High* alerts.

## Macros

The macros of the standard version are unchanged. Added ones:

| Macro | Default | Description |
| --- | --- | --- |
| `{$MIKROTIK.INTERVAL.IFWATCH}` | `1m` | Polling interval of the walk used only by the added interface and CPU alerts. |
| `{$MIKROTIK.IF.WAN}` | `0` | Set to 1, with the interface name as context, for each interface that gives access to the Internet. |
| `{$MIKROTIK.IF.WAN:regex:"^(pppoe-out\|lte)[0-9]*$"}` | `1` | PPPoE and LTE clients with their default names give access to the Internet. |
| `{$MIKROTIK.IF.CRITICAL}` | `0` | Set to 1, with the interface name as context, for each port that must never go down (uplink, server, access point). |
| `{$MIKROTIK.IF.TUNNEL}` | `0` | Set to 1, with the interface name as context, for each VPN tunnel that always has traffic (site to site, keepalive). |
| `{$MIKROTIK.IF.ERRCONTROL}` | `1` | Set to 0, with the interface name as context, to ignore the errors and discards of an interface. |
| `{$MIKROTIK.IF.ERRCONTROL:regex:"^(wg\|wireguard\|back-to-home)"}` | `0` | WireGuard counts each packet to an absent peer as an error: this is normal. |
| `{$MIKROTIK.IF.SPEEDCONTROL}` | `1` | Set to 0, with the interface name as context, for a port whose speed changes normally (computer asleep). |
| `{$MIKROTIK.IF.BANDWIDTH}` | `0` | Real bandwidth in bps, with the interface name as context (for example 500M for an Internet access). 0: negotiated speed. |
| `{$MIKROTIK.IF.DOWN.TIME}` | `2m` | High threshold for the time that an important or Internet interface may stay down. Must be more than twice `{$MIKROTIK.INTERVAL.FAST}`. |
| `{$MIKROTIK.IF.MUTE.TIME}` | `10m` | Threshold for the time without any received data on an Internet interface or a declared tunnel. |
| `{$MIKROTIK.IF.CHANGES.MAX}` | `20` | Warning threshold for the number of state changes of an interface within 1h (one cut is two changes). |
| `{$MIKROTIK.WAN.CHANGES.MAX}` | `6` | Average threshold for the number of state changes of an Internet interface within 24h (one cut is two changes). |
| `{$MIKROTIK.IF.ERRORS.MINUTES}` | `20` | Warning threshold for the number of minutes with at least one error within 1h. |
| `{$MIKROTIK.IF.DISCARDS.WARN}` | `200` | Warning threshold for the discarded packets per second, over 10 minutes. |
| `{$MIKROTIK.IF.BROADCAST.CRIT}` | `500` | High threshold for the broadcast packets received per second on an interface, over 3 minutes. |
| `{$MIKROTIK.CPU.UTIL.CRIT}` | `90` | High threshold for the average utilization of all CPU cores over 15 minutes, in %. |
| `{$MIKROTIK.CT.MAX}` | `1048576` | Size of the connection tracking table: max-entries in /ip firewall connection tracking print. |
| `{$MIKROTIK.CT.UTIL.CRIT}` | `80` | High threshold for the utilization of the connection tracking table, in %. |
| `{$MIKROTIK.CT.SURGE.RATIO}` | `5` | Warning threshold for the number of connections compared with the average of the last 7 days. |
| `{$MIKROTIK.CT.SURGE.MIN}` | `5000` | Below this number of connections, a surge is ignored. |
| `{$MIKROTIK.DHCP.LEASES.MAX}` | `0` | Number of addresses that the DHCP server can give, for a router that does not list its pools by SNMP. 0: no alert. |
| `{$MIKROTIK.DHCP.LEASES.USUAL.MIN}` | `3` | The alert about leases that all disappeared needs at least this daily average. |
| `{$MIKROTIK.STORAGE.FORECAST.DAYS}` | `7` | Warning threshold for the estimated number of days before a storage or the memory is full. |
| `{$MIKROTIK.TEMP.RISE}` | `12` | Warning threshold for the temperature above the average of the last 7 days, in °C. |
| `{$MIKROTIK.VOLTAGE.DEVIATION}` | `10` | Average threshold for a voltage under its average, or over its highest value, of the last 7 days, in %. |
| `{$MIKROTIK.SFP.DROP}` | `3` | Warning threshold for the loss of optical power compared with the last 7 days, in dB (3 dB is half of the light). |
| `{$MIKROTIK.SFP.RX.HIGH}` | `2` | Warning threshold for a received optical power that is too strong, in dBm. |
| `{$MIKROTIK.SFP.TEMP.CRIT}` | `80` | High threshold for the temperature of an SFP module, in °C. |
| `{$MIKROTIK.RESTART.COUNT.MAX}` | `3` | High threshold for the number of restarts within 24h. |
| `{$MIKROTIK.SILENT.TIME}` | `30m` | Average threshold for the time without SNMP data while the router answers to ping. |
| `{$MIKROTIK.ICMP.LOSS.HOUR}` | `5` | Warning threshold for the average packet loss over 1h, in %. |
| `{$MIKROTIK.NETWATCH.CHANGES.MAX}` | `6` | Warning threshold for the number of state changes of a Netwatch probe within 1h. |
| `{$MIKROTIK.NETWATCH.RTT.WARN}` | `0.2` | Warning threshold for the average response time of a Netwatch probe over 15 minutes, in s. |
| `{$MIKROTIK.VRRP.CHANGES.MAX}` | `4` | Average threshold for the number of state changes of a VRRP router within 1h. |
| `{$MIKROTIK.LTE.RSRP.LOW}` | `-115` | Warning threshold for the LTE signal (RSRP) over 15 minutes, in dBm. |

Good to know:

- The alerts that compare with the last 7 days (temperature, voltage, fan, light, state, connections) need one day of history first.
- After a wanted change (new adapter, new module), they close by themselves within some days, once the new value has become the usual one.
- The added walk runs every minute. It only adds a small load; the fast walk of the standard version is unchanged.

## Tested

- Every added alert was fired and closed on a disposable Zabbix 8.0 server, with SNMP walks of a simulated router.
- The thresholds of the interfaces, processor, temperature, connections and leases were compared with the history of a real router. **The added
  walk was not read from a real router yet**, and fans, power supplies, PoE, fibre modules, VRRP, Netwatch, LTE and pools were only simulated.

## Validation

```bash
python3 -B tools/generate_template.py && bash tools/run_checks.sh --static-only
bash tools/run_checks.sh --versions "7.0 7.4 8.0"   # import checks, needs php-cli and network access
```

To fire every added alert on a disposable server, see the [guide](../README.md#for-maintainers), with `tools/run_live.py` instead of
`tools/live_test.py`:

```bash
../tools/disposable-zabbix.sh run python3 -u -B tools/run_live.py .   # about 15 minutes
```

## License

MIT — see [`LICENSE`](LICENSE).
