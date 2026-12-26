# Changelog

All notable changes to this template. Versions are `<Zabbix export version>-<revision>`.

## 7.0-2 — 2026-12-26

### Fixed
- *In half-duplex mode* no longer opens for a second when a link goes down or comes back: a port without link answers half
  duplex, and its new state and its new duplex are not stored at the same instant. The alert now needs 5 minutes of link and
  half duplex, and the duplex is stored at each reading.
- *Memory utilization* is computed from the walk itself. The calculated item was "not supported" until the first values, and
  went on with the last ones when the walk stopped, as if the memory were still read. Same key, same item, history kept.

## 7.0-1 — 2026-12-07

First public version.

### Added
- Export format 7.0: imports in Zabbix 7.0, 7.4 and 8.0 (checked against the import pipeline of each release).
- Complement of "RMON by SNMP": no traffic, packet or error counter is collected (enforced by
  `tools/validate_template.py`).
- Availability: ICMP ping, loss and response time, SNMP agent availability, with the usual Zabbix
  trigger names (*Unavailable by ICMP ping*, *No SNMP data collection*).
- System: uptime with restart detection, sysName, sysDescr, sysObjectID, sysContact, sysLocation
  (host inventory).
- Chassis discovery from ENTITY-MIB: model, serial number, hardware revision, boot ROM, software
  version, with a notice when the software version changes.
- CPU utilization (5 s, 30 s, 1 min, 5 min averages), total/used memory, memory utilization and flash
  size/used/free/utilization, from one walk of the private UNIPOE subtree `1.3.6.1.4.1.52208.100.1.11`
  (OIDs identified against the CLI, see README).
- Interface discovery (ifType 6): operational and admin status, speed, duplex; *Link down* (on change,
  per-port mute macro) and *half-duplex while link up* triggers.
- Graphs: CPU utilization, memory usage, flash usage.
- Deterministic generator (`--check`, `--macros-md`), static validator, unit tests replaying the
  preprocessing on real device captures, `tools/run_checks.sh`.
