# Standard version or extended alerts version

| | [Standard version](../../zabbix-templates/mikrotik-mib/) | Extended alerts version (this folder) |
|---|---|---|
| Items and keys of the standard version | yes | **the same**, checked by `tools/run_checks.sh` |
| Alerts of the standard version | yes, 22 | the same; 6 of them stay silent when a more precise alert applies |
| Added alerts | — | 43 |
| Added items | — | one more SNMP walk per minute, 9 values read from it for each interface, and 3 others |
| To configure | nothing | tell which ports matter: see the [README](README.md#tell-it-which-ports-matter) |
| Suits | a router watched among others, few alerts wanted | the router that everything depends on |

Link **one or the other** to a host, never both: their item keys are the same.
Moving from one to the other keeps the history: see the [guide](../README.md#move-from-one-version-to-the-other).

"Measured" values come from 14 days of one home router (RB5009, RouterOS 7.24), and from 21 days of another template for broadcasts and cuts.
That router has a DAC cable and no fan, PoE, VRRP, Netwatch, LTE or pool visible by SNMP: the other thresholds come from usual values.

## Router and services

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Router keeps restarting (>={$MIKROTIK.RESTART.COUNT.MAX} times in 24h) | HIGH | 3 in 24h | Each restart is only a *Warning*, closed after 10 minutes | Failing power adapter, crash of RouterOS |
| Connection tracking table is almost full (>{$MIKROTIK.CT.UTIL.CRIT}%) | HIGH | 80% of 1048576 for 5m. Measured: 2220 at most | The standard alert says "many", not "about to refuse everybody" | Attack, infected device |
| All CPU cores are saturated (>{$MIKROTIK.CPU.UTIL.CRIT}% for 15m) | HIGH | 90% on average for 15m. Measured: 3% | One busy core and a router without any power left gave the same alert | Attack, routing loop, heavy VPN |
| {#STORAGE.DESCR}: Storage has disappeared | HIGH | absent for 10m, seen within 24h | Nothing told that a disk was lost | USB disk unplugged or dead, with its shares |
| IP pool [{#POOL.NAME}]: No free address left | HIGH | 0 free for 5m | Only one level in the standard version, at 85% | New devices without network |
| DHCP: Almost no free address left | AVERAGE | 90% of a number that you set, off by default. Measured: 14 to 18 leases | Some routers do not list their pools by SNMP | New device without network |
| VRRP [{#VRRP.NAME}]: Master changes again and again | AVERAGE | 4 changes in 1h | Each change closes on its own | Two routers that fight for the address |
| No SNMP data for {$MIKROTIK.SILENT.TIME} although the router answers to ping | AVERAGE | 30m, while the ping answers | The standard alert is a *Warning* and says nothing when the availability is unknown | SNMP service or firewall changed |
| DHCP: All leases have disappeared | AVERAGE | 0 for 10m, 3 or more on average the day before. Measured: 14 to 18 | Nothing told that the DHCP server was stopped | Network lost device after device |
| IPsec: No tunnel is up any more | AVERAGE | 0 for 10m, seen within 24h | No standard alert on IPsec | VPN cut |
| Packets to the router are lost again and again (>{$MIKROTIK.ICMP.LOSS.HOUR}% over 1h) | WARNING | 5% on average over 1h. Measured: 1.7% at most, during restarts | The standard alert needs 5 bad minutes in a row | Loose cable, loop, overloaded router |
| Connections are more than {$MIKROTIK.CT.SURGE.RATIO} times the usual number | WARNING | 5 times the average of 7 days, and 5000 at least. Measured: 1013 on average | 50000 connections are far too many for a small network | Scan, infected device |
| {#STORAGE.DESCR}: Will be full within {$MIKROTIK.STORAGE.FORECAST.DAYS} days | WARNING | less than 7 days, by the growth of the last day **and** of the last week, above 50% used | The standard alerts start at 85% | Log or backups that grow, memory leak |
| Netwatch [{#NW.NAME} / {#NW.HOST}]: Probe goes down again and again | WARNING | 6 changes in 1h | Same | Unstable link or host |
| Netwatch [{#NW.NAME} / {#NW.HOST}]: Slow answers (>{$MIKROTIK.NETWATCH.RTT.WARN}s for 15m) | WARNING | 0.2 s on average for 15m | No standard alert reads the response time | Saturated line |
| LTE [ifIndex {#SNMPINDEX}]: Signal is too weak (<{$MIKROTIK.LTE.RSRP.LOW} dBm for 15m) | WARNING | RSRP below -115 dBm for 15m | No standard alert on LTE | Damaged antenna |
| Router has been replaced (new serial number) | INFO | new value, closes within 24h | Another device answers at this address | Replacement without restored configuration |
| RouterOS version has changed | INFO | new value, closes within 1h | Explains a change of behaviour | Unwanted update |

## Interfaces

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Interface {#IFNAME}: Broadcast storm (>{$MIKROTIK.IF.BROADCAST.CRIT:"{#IFNAME}"}/s for 3m) | HIGH | 500/s for 3m. Measured: 2/s on average, 299/s for one second | No standard alert reads broadcasts | Loop between two ports |
| Interface {#IFNAME}: Internet access is down | HIGH | 2m, interface enabled | The standard alert is the same for a printer and for the Internet | Line cut, PPPoE session refused |
| Interface {#IFNAME}: Important port is down | HIGH | 2m, interface enabled, ports that you declare | Same | Switch, server or access point cut off |
| Interface {#IFNAME}: Internet access is up but receives nothing | HIGH | 0 byte for 10m | The link still looks good | Provider outage behind the modem |
| Interface {#IFNAME}: Internet access is unstable | AVERAGE | 6 changes (3 cuts) in 24h | Each cut closes on its own | Failing line or modem |
| Interface {#IFNAME}: Tunnel receives nothing | AVERAGE | 0 byte for 10m, tunnels that you declare | A WireGuard interface is always up | Dead VPN between two sites |
| Interface {#IFNAME}: Many errors (>{$MIKROTIK.IF.ERRORS.WARN:"{#IFNAME}"}/s for 5m) | AVERAGE | 2/s for 5m. Measured: 0 on every physical port | The standard version has the macro but no alert | Bad cable, dirty connector |
| Interface {#IFNAME}: Link keeps going down and up | WARNING | 20 changes (10 cuts) in 1h. Measured: 14 cuts on a port with a computer | Same | Damaged cable, device that restarts in a loop |
| Interface {#IFNAME}: Link is slower than before | WARNING | less than the best speed of 7 days, for 15m | A slow link still looks up | One damaged pair: 100 Mb/s instead of 1 Gb/s |
| Interface {#IFNAME}: Link is saturated (>{$MIKROTIK.IF.UTIL.WARN:"{#IFNAME}"}% for 15m) | WARNING | 90% of the speed, or of the bandwidth that you set, for 15m | The standard version has the macro but no alert | Backup or download that fills the line |
| Interface {#IFNAME}: Errors come back all the time (>={$MIKROTIK.IF.ERRORS.MINUTES:"{#IFNAME}"} minutes in 1h) | WARNING | 20 minutes with an error in 1h. Measured: 0 | Less than one error per second is stored as 0 by the standard items | Cable or module about to fail |
| Interface {#IFNAME}: Packets are discarded (>{$MIKROTIK.IF.DISCARDS.WARN:"{#IFNAME}"}/s for 10m) | WARNING | 200/s for 10m. Measured: 30/s on average over the worst hour | No standard alert reads discards | Queue full, router overloaded |

## Modules, power and sensors

| Alert | Severity | Threshold | Why | Outage it would have shown |
|---|---|---|---|---|
| Sensor {#GAUGE.NAME}: Fan has stopped | HIGH | 0 rpm for 5m, never stopped in 7 days | No standard alert on fans | Dead fan |
| Sensor {#GAUGE.NAME}: Voltage has disappeared | HIGH | less than 1 V for 5m, always above 5 V in 7 days | No standard alert on voltages | Dead or unplugged power supply |
| Sensor {#GAUGE.NAME}: State has changed | HIGH | 2 readings different from the usual value of 7 days | No standard alert on states. The usual value is learned: a router with one power supply out of two stays silent | Lost power supply |
| PoE [{#POE.NAME}]: Power fault | HIGH | 2 readings: voltage too low or too high, controller error, no valid supply | The standard alert only knows overload and short circuit | Camera or access point without power |
| SFP [{#SFP.NAME}]: Critical temperature (>{$MIKROTIK.SFP.TEMP.CRIT}°C) | HIGH | 80 °C for 5m | Only one level in the standard version, at 65 °C | 10G copper module without air |
| Sensor {#GAUGE.NAME}: Voltage is unusual (>{$MIKROTIK.VOLTAGE.DEVIATION}% away from the last 7 days) | AVERAGE | 10% under the average, or over the highest value, of 7 days, for 10m | Same | Power adapter that fails under load |
| SFP [{#SFP.NAME}]: Module has been removed or is dead | AVERAGE | absent, seen within 24h | The items kept their last values | Dead or removed module |
| Sensor {#GAUGE.NAME}: Fan is slower than ever | WARNING | 30% below the lowest speed of 7 days, for 15m | Same | Worn or dusty fan |
| {#GAUGE.NAME}: Hotter than usual (>{$MIKROTIK.TEMP.RISE}°C above the last 7 days) | WARNING | 12 °C above the average of 7 days, for 30m. Measured: 39 to 47 °C, 42 on average | The standard limit is 70 °C, so a router that heats up is seen late | Air conditioning stopped, blocked air inlet |
| SFP [{#SFP.NAME}]: Received light is fading (>{$MIKROTIK.SFP.DROP} dB below the last 7 days) | WARNING | 3 dB below the average of 7 days, for 30m | The standard limit is absolute: a good link can lose 15 dB first | Dirty or bent fibre |
| SFP [{#SFP.NAME}]: Received light is too strong (>{$MIKROTIK.SFP.RX.HIGH} dBm) | WARNING | 2 dBm for 5m | Too much light blinds the receiver | Long distance module on a short fibre |
| SFP [{#SFP.NAME}]: Sent light is fading (>{$MIKROTIK.SFP.DROP} dB below the last 7 days) | WARNING | 3 dB below the average of 7 days, for 30m | No standard alert reads the sent light | Worn laser |
| SFP [{#SFP.NAME}]: Supply voltage is out of range (3.0 to 3.6 V) | WARNING | outside 3.0 to 3.6 V for 10m | No standard alert reads it | Failing cage or module |

## Changed behaviour

- **A lost disk or module keeps its items for 7 days** (`DISABLE_NEVER` on two discovery rules). Otherwise Zabbix disables them at once, and
  the loss switches off its own alert.
- "Link down" of the standard version still opens at once for any port. For an Internet or important port, the *High* alert comes 2 minutes later.

## Not covered

- Peers of a WireGuard interface one by one: RouterOS does not give their handshakes by SNMP. The template watches the traffic of the interface.
- Real size of the connection table: not readable by SNMP either, hence the macro `{$MIKROTIK.CT.MAX}`.
- Wi-Fi clients with a weak signal, simple queues that drop packets: normal in daily use, an alert would only be noise.
