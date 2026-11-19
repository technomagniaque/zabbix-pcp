# NUT UPS by Zabbix agent — Zabbix template

Zabbix template for **Network UPS Tools (NUT)**: it discovers **every device of one or more NUT
servers** (`upsd`) — UPS, PDU, ATS and **power supply units** such as the redundant PSUs of a server
read by the `nut-ipmipsu` driver — creates an item for each NUT variable the device publishes, and
alerts on power events (on battery, low battery, forced shutdown, overload, bypass, output off,
battery replacement, failed self-test, PSU failure), thresholds (charge, runtime, load,
temperatures, humidity, input voltage and frequency) and **loss of communication** with the device,
the NUT server or the collector.

- Author: technomagniaque — <https://github.com/technomagniaque/zabbix-template-nut-ups>
- License: MIT (template and every file of `files/`)
- Template version: `7.0-1` (export format 7.0; imports in Zabbix 7.0, 7.2, 7.4 and 8.0)
- Version française : [README.fr.md](https://github.com/technomagniaque/zabbix-template-nut-ups/blob/main/README.fr.md)

## Requirements

| | |
| --- | --- |
| Zabbix | **7.0 or newer** (CI runs the import pipeline of 7.0, 7.4 and 8.0). |
| Agent | Zabbix agent **or** Zabbix agent 2 (≥ 7.0) on a Linux host with systemd and Python ≥ 3.7 (standard library only). The host can be the NUT server itself or any machine that reaches it on TCP 3493. |
| NUT | Any `upsd` (NUT ≥ 2.4, network protocol 1.x). Reading devices and variables needs **no account**. |

## How it works

```
upsd (one or more servers) ──TCP 3493, persistent──► zabbix-nut-exporter ──► /run/zabbix-nut-exporter/nut.json
                                                     (1 poll per second)               │
Zabbix server ◄── agent: vfs.file.contents[...] every {$NUT.INTERVAL.FAST} (1 s) ◄─────┘
               ◄── agent: nut.exporter.config[{$NUT.SERVERS},...] every {$NUT.INTERVAL.SLOW} (30 s)
```

- **No process per poll, persistent connections.** The service `zabbix-nut-exporter` keeps one TCP
  connection per NUT server and sends `LIST UPS` + `LIST VAR <device>` every second (one thread per
  server, so a dead server never delays the others). It writes one JSON document atomically in
  `/run` (tmpfs). The agent reads it with the **native** key `vfs.file.contents`: no `upsc`, no
  script, no fork per poll. Everything else is a dependent item (one master item, then one
  intermediate master item per device and per server, as recommended by the Zabbix guidelines).
- **Configuration from the template.** The only UserParameter, `nut.exporter.config[...]`, runs every
  30 s and hands `{$NUT.SERVERS}`, `{$NUT.USERNAME}` and `{$NUT.PASSWORD}` to the exporter, which
  reconnects when they change. Change the server list in Zabbix, not on the host.
- **Only what exists.** The device discovery passes the list of variables of each device in
  `{#NUT.VARS}`; LLD overrides create only the items (and graphs) of the variables the device
  publishes. A server PSU gets input voltage/current and status, no battery items; an UPS that does
  not report `input.voltage.nominal` gets the absolute-range voltage trigger instead of the
  relative one. Real power is estimated as `ups.load × ups.realpower.nominal / 100` when the device
  does not report `ups.realpower`.
- **Stored on change.** Values are read every second but stored only when they change (and at least
  every `{$NUT.HEARTBEAT}`, 1 min), as NUT drivers refresh most variables every 2–30 s: a power event
  is seen within a second without writing 86 400 identical values per day.
- **One problem, one alert.** Server down → only *Server is unreachable* (device triggers test that
  the server is connected). Driver lost → only *Communication with the device lost*. Exporter or
  agent down → only *No data from the exporter file* / *Exporter is not updating its data*, on
  which every other trigger depends. On battery depends on Low battery, which depends on Forced
  shutdown; warning thresholds depend on the critical ones.

## Setup

1. **Exporter**, on the host of the agent (as root), from the `files/` directory:

   ```bash
   sudo NUT_SERVERS=127.0.0.1 ./install.sh      # installs, starts, restarts the agent, then verifies
   sudo ./install.sh --check                     # read-only verification at any time
   sudo ./install.sh --rollback                  # restores the previous state (nothing is deleted)
   ```

   It installs `/usr/local/sbin/zabbix-nut-exporter`, the systemd unit (runs as user `zabbix`,
   sandboxed, network client only), `/etc/zabbix-nut-exporter.conf` (created once, `root:zabbix
   0640`) and `userparameter_nut_exporter.conf` in the `Include` directory of each agent found
   (`zabbix_agentd.conf` and/or `zabbix_agent2.conf`).
   Manual install: copy the four files to the same places, `systemctl enable --now
   zabbix-nut-exporter`, restart the agent.
2. **Template**: *Data collection → Templates → Import* `template_nut_ups_zabbix_agent.yaml`, link
   **NUT UPS by Zabbix agent** to the host of the agent (a Zabbix agent interface is required).
3. **Macros** on the host: `{$NUT.SERVERS}` (default `127.0.0.1`), for example
   `10.0.0.5, 10.0.0.6:3494`. Credentials are optional — see *Security*.
4. Check *Latest data*: devices appear within a minute (discovery runs as soon as the first document
   is read).

Test without Zabbix: `zabbix-nut-exporter once` prints the document of a single poll;
`zabbix_get -s <host> -k 'vfs.file.contents[/run/zabbix-nut-exporter/nut.json]'` shows what the
server receives.

## Macros

@@MACROS@@

Thresholds marked *device context allowed* accept the device as context, with the notation of
`upsc`: `{$NUT.LOAD.MAX.WARN:"ups1@10.0.0.5"}` = `70` (port added when it is not 3493:
`ups1@10.0.0.5:3494`).

## Items

Template level: *NUT: Get exporter data* (master, `vfs.file.contents`, no history), *Exporter
sequence number* (used for `nodata` and stale detection), *Exporter version*, *Servers polled*,
*Devices known*, *Exporter configuration* (UserParameter).

Per server (`NUT server discovery`): connection state, last error, poll duration, number of devices,
upsd version.

Per device (`NUT device discovery`), created only when the NUT variable exists:

@@ITEMS@@

## Triggers

| Trigger | Severity | Condition (default) | Recovery | Depends on |
| --- | --- | --- | --- | --- |
| NUT: No data from the exporter file | Average | nothing read for `{$NUT.NODATA.TIME}` (1 min) | data again | — |
| NUT: Exporter is not updating its data | Average | sequence number frozen for 30 s | moves again | No data |
| NUT: Exporter configuration rejected | Average | config item returns `ERROR: ...` | `OK: ...` | No data |
| NUT: No device served by the NUT servers | Warning | 0 device | ≥ 1 | Exporter triggers |
| NUT server [s]: Server is unreachable | High | exporter failed `retries` (3) polls in a row | connected | Exporter triggers |
| NUT server [s]: Slow response | Warning | full poll > 1 s for 5 min | below | Server unreachable |
| NUT [d]: Communication with the device lost | High | upsd answers DATA-STALE / DRIVER-NOT-CONNECTED while the server is connected | available | Exporter triggers |
| NUT [d]: Forced shutdown in progress (FSD) | High | `FSD` in ups.status | flag gone | Communication |
| NUT [d]: Battery is low (LB) | High | `LB` | flag gone | FSD |
| NUT [d]: Device is on battery (OB) | Average | `OB` | not OB for `{$NUT.ONBATTERY.RECOVERY.TIME}` (2 min) | LB, FSD |
| NUT [d]: Power supply is not delivering power | High | device.type = psu and status ≠ `OL` | OL | Communication |
| NUT [d]: Output is off (OFF) | High | `OFF` (not for PSUs) | flag gone | FSD |
| NUT [d]: Device is overloaded (OVER) | High | `OVER` | flag gone | Communication |
| NUT [d]: Output is on bypass (BYPASS) | Average | `BYPASS` | flag gone | OVER, OFF |
| NUT [d]: Battery needs replacement (RB) | Average | `RB` | flag gone | Communication |
| NUT [d]: Device alarm | Average | `ALARM` or non-empty ups.alarm | cleared | OVER, RB, FSD |
| NUT [d]: Last self-test failed | Average | ups.test.result matches `fail\|error\|warn\|abort` | new result | RB |
| NUT [d]: Device has been replaced | Info, manual close | device.serial changed | manual | — |
| NUT [d]: Battery charge is low (critical / warning) | High / Warning | max over 5 min < 25 % / 50 % | min over 5 min ≥ threshold + 5 | LB; warning → critical |
| NUT [d]: Battery runtime is low (critical / warning) | High / Warning | max over 5 min < 300 s / 600 s | ≥ threshold + 60 s | LB; warning → critical |
| NUT [d]: Battery / Device / Ambient temperature is high | High / Warning | min over 5 min > 50/40, 55/45, 45/35 °C | ≤ threshold − 3 | warning → critical |
| NUT [d]: Ambient humidity is high | Warning | min over 5 min > 80 % | ≤ 77 % | Communication |
| NUT [d]: Load is high (critical / warning) | High / Warning | min over 5 min > 90 % / 80 % | ≤ threshold − 5 | OVER; warning → critical |
| NUT [d]: Input voltage is out of range | Average | more than 10 % from input.voltage.nominal for 5 min (0 V excluded) | back in range | OB, PSU failure |
| NUT [d]: Input voltage is out of the acceptable range | Average | outside 90–264 V for 5 min, only without nominal value | back in range | OB, PSU failure |
| NUT [d]: Input frequency is out of range | Average | more than 5 % from input.frequency.nominal | back in range | OB, PSU failure |
| NUT [d]: Input frequency is out of the acceptable range | Average | outside 45–65 Hz, only without nominal value | back in range | OB, PSU failure |

Every device trigger also depends on the two exporter triggers. Severities follow the Zabbix
guidelines (no *Disaster* in a host template, no *Not classified*).

## Security

- **Reading needs no account in NUT**: leave `{$NUT.USERNAME}`/`{$NUT.PASSWORD}` empty. If your
  setup requires one, create a dedicated user (for example `zbx_monitor`) in `upsd.users` **without
  `actions` and without `instcmds`**; `{$NUT.PASSWORD}` is a secret macro. The NUT protocol sends it
  in clear text (STARTTLS is not used): keep NUT on a trusted network and restrict `LISTEN` /
  firewall to the hosts that need it.
- The agent passes the macros to the UserParameter: passwords with spaces, quotes or backslashes are
  refused by the exporter, and characters such as `$ & ; | ' "` are refused by the agent unless
  `UnsafeUserParameters=1` (not recommended).
- The exporter runs as user `zabbix` with no capability, a read-only system and only
  `AF_INET/AF_INET6/AF_UNIX` sockets. Its files: `/run/zabbix-nut-exporter/nut.json` (0640) and
  `/var/lib/zabbix-nut-exporter/targets.json` (0600, contains the credentials if any).

## Testing the alerts

Never on the UPS that protects production unless a power cut is acceptable.

1. **Without touching hardware**: NUT ships a simulation driver, `dummy-ups`. Add a test device in
   `ups.conf` (`driver = dummy-ups`, `port = test.dev`, a file with `ups.status: OL`,
   `battery.charge: 100`...), restart NUT, wait for the discovery, then edit the file:
   `ups.status: OB DISCHRG` (on battery), then `OB LB`, `battery.charge: 20`, `ups.load: 95`,
   `ups.status: OL RB`... Each change reaches Zabbix within a second; recoveries follow the
   hysteresis above. Remove the test device afterwards.
2. **Thresholds**: set a context macro to an impossible value for one device (for example
   `{$NUT.BATTERY.CHARGE.MIN.WARN:"ups1@10.0.0.5"}` = `101`), watch the problem, remove the macro.
3. **Communication**: stop the driver of the test device (`upsdrvctl stop <name>`) → *Communication
   with the device lost* after the NUT `MAXAGE` (15 s); stop `upsd` or block TCP 3493 → only *Server
   is unreachable*; stop `zabbix-nut-exporter` → only *Exporter is not updating its data*.
4. **Real mains test** (only if acceptable): unplug the UPS input for less time than your shutdown
   delay.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| *No data from the exporter file* | `systemctl status zabbix-nut-exporter`; `ls -l /run/zabbix-nut-exporter/`; `sudo -u zabbix cat /run/zabbix-nut-exporter/nut.json` |
| *Exporter configuration rejected* | operational data of the problem; `sudo -u zabbix zabbix-nut-exporter config '<servers>'` |
| *Server is unreachable* | `upsc -l <server>`; `LISTEN` in `upsd.conf`; firewall on TCP 3493 |
| *Communication with the device lost* | `upsc <device>@<server>`; `upsdrvctl status`; driver log (`journalctl -u nut-driver@<device>`) |
| Items not supported right after linking | discovery runs on the first document: wait one minute |

## Files

| File | Installed as | Role |
| --- | --- | --- |
| `template_nut_ups_zabbix_agent.yaml` | — | the template (generated, do not edit) |
| `files/zabbix-nut-exporter` | `/usr/local/sbin/zabbix-nut-exporter` | exporter (Python 3, standard library) |
| `files/zabbix-nut-exporter.service` | `/etc/systemd/system/` | systemd unit |
| `files/zabbix-nut-exporter.conf` | `/etc/zabbix-nut-exporter.conf` | fallback settings |
| `files/userparameter_nut_exporter.conf` | agent `Include` directory | the UserParameter |
| `files/install.sh` | — | installer (`--check`, `--rollback`) |
| `tools/` | — | generator, validator, import check, CI script, community layout |

## Development

The YAML file is produced by `tools/generate_template.py` (stable UUIDs): edit the generator, then
run `python3 tools/generate_template.py` and `bash tools/run_checks.sh`. The checks compile the
exporter and the installer (bash -n, ShellCheck), validate the YAML (UUIDs, references, overrides,
macros, guideline tags and descriptions), run an **end-to-end test** (a fake `upsd` speaking the NUT
protocol → the exporter → every JSONPath and JavaScript step of the template, JavaScript in Duktape
like Zabbix), and pass the template through the **real import code of Zabbix 7.0, 7.4 and 8.0**
(`tools/zabbix_import_check.php`). The same checks run in GitHub Actions. `tools/build_community_layout.sh`
copies the template into a clone of `zabbix/community-templates`
(`Power_(UPS)/template_nut_ups_zabbix_agent/7.0/`).

## Compliance with the Zabbix template guidelines

Reference: <https://www.zabbix.com/documentation/guidelines/en/template_guidelines> and the
community template requirements
(<https://www.zabbix.com/documentation/guidelines/en/thosts/community_templates>).

| Guideline | Status | How / justification |
| --- | --- | --- |
| README (.md) + YAML source | OK | this file, `template_nut_ups_zabbix_agent.yaml` |
| Prefer native collection, master + dependent items | OK | native `vfs.file.contents`, one master item, intermediate masters per device/server |
| LLD for dynamic entities | OK | device and server discovery |
| Least-privilege account named in macros/description | OK | none needed; optional `zbx_monitor` without actions/instcmds |
| Trigger dependencies against duplicate alerts | OK | see *Triggers* |
| Tags on template, items, triggers, prototypes | OK | `class: power`, `target: nut`/`ups`; `component` on every item; `scope` on every trigger; `nut-device`/`nut-server` on prototypes |
| Dashboard | Partial | one template dashboard (6 graph prototype widgets, Full HD); no honeycomb/gauge because they need fixed items, devices are discovered |
| Template name "X by Y" | OK | `NUT UPS by Zabbix agent` (also works with agent 2) |
| Description with usage, author | OK | template description |
| Template group `Templates/…` | OK | `Templates/Power` (official UUID) |
| Macros: namespace, upper case, dots, suffixes `.MIN/.MAX/.WARN/.CRIT`, `.MATCHES/.NOT_MATCHES` | OK | all `{$NUT.*}` |
| Description of every macro | OK | checked by the validator |
| Secrets as secret text | OK | `{$NUT.PASSWORD}` is `SECRET_TEXT` |
| Context macros for per-entity thresholds | OK | every device threshold |
| Item names: resource prefix, `Get` for masters, sentence case | OK | `NUT [<device>]: …`, `NUT: Get exporter data`, `… : Get data` |
| Item keys: lower case, namespace.component.metric, `.get` for masters | OK | `nut.<NUT variable>[…]`, `nut.device.get`, `nut.server.get` |
| Type of information | OK | float for measurements, unsigned for states/counts, character for text, text for masters |
| Units, base units | OK | `%`, `s`, `V`, `A`, `Hz`, `W`, `VA`, `°C` |
| Update interval with suffixes | Deviation (justified) | `{$NUT.INTERVAL.FAST}` = 1s instead of 1m: reading a local file costs nothing and power events need second resolution; adjustable |
| History: default, 0 for masters | OK | masters `0`; sequence number and configuration `7d` (technical items) |
| Trends disabled for states | OK | states, availability, text: `trends 0` |
| Value maps for coded values | OK | availability, server connection, power source; ups.status flags listed in the item description |
| Item descriptions | OK | every item, with the NUT variable |
| "Discard unchanged with heartbeat" on items of a frequent master | OK | everything except the sequence number (needed by `nodata`) and the poll duration |
| Coded strings converted to integers | OK | power source decoded from ups.status |
| Trigger names: resource prefix, no `{ITEM.LASTVALUE}` in names, details in event name/opdata | OK | checked by the validator |
| Operational data | OK | every trigger |
| Severities (no Not classified, no Disaster) | OK | Info / Warning / Average / High |
| min() for high thresholds, max() for low thresholds, time window | OK | `{$NUT.TIME.PERIOD}` |
| Thresholds by macros, discrete states without | OK | |
| Hysteresis only where useful | OK | thresholds and on-battery (flickering mains); none on discrete flags |
| Problem event generation single, OK closes all | OK | defaults |
| Manual close only in special cases | OK | only *Device has been replaced* |
| Trigger descriptions (cause, impact, action) | OK | every trigger |
| Graph names with resource prefix | OK | `NUT [<device>]: …` |
| LLD name ends with "discovery", key with `.discovery` | OK | |
| LLD: heartbeat on discovery data | OK | `{$NUT.LLD.HEARTBEAT}` 1h after a JavaScript that keeps only LLD fields |
| LLD filters with user macros | OK | device name, server, device type |
| Delete lost resources 7d | OK | 7d; *disable lost resources: never*, justified: a device whose driver is down must keep its communication trigger |
| Overrides | OK | items/graphs per published variable, PSU-specific triggers |
| Prototype names/keys with LLD macros in brackets | OK | `[{#NUT.ID}]`, `["{#NUT.ID}"]` |
| Community: own folder, `template_` prefix, version folder, one YAML, README, `files/` | OK | `tools/build_community_layout.sh` |
| Community: MIT only, no third-party code | OK | Python standard library only |
| Community: imports on a fresh installation | OK | checked against the 7.0/7.4/8.0 import code |
