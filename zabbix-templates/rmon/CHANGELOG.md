# Changelog

All notable changes to this template. Versions are `<Zabbix export version>-<revision>`.

## 7.0-3 — 2026-12-24

### Fixed
- An unreadable value made the item *not supported* (`rmon.ether.errors.rate`; for example a walk without the counters of the port).
  The template asked Zabbix to discard it with `error_handler` on a JavaScript step, but Zabbix ignores that without a word. The script now
  returns a marker that a second step discards.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## 7.0-2 — 2026-12-06

### Changed
- `{$RMON.INTERVAL.FAST}` default: `1s` → `5s`. Measured on a Cisco SG300-10P, one walk of
  `etherStatsTable` takes 2.35 s: at 1 s the management CPU stayed at 95-99 % and the walks overlapped.
  5 s keeps short storms visible and 32-bit wraps harmless up to ~6.8 Gbit/s. Set `1s` per host on
  devices that answer the walk well under a second.

## 7.0-1 — 2026-11-18

First public version, rewritten from an internal Zabbix 8.0 export ("RMON-MIB by SNMP").

### Added
- Export format 7.0: imports in Zabbix 7.0, 7.2, 7.4 and 8.0 (the internal export was 8.0-only).
- Discovery of `etherStatsTable` mapped to IF-MIB interface names, aliases and speeds
  (`etherStatsDataSource` → `ifIndex` → `ifName`/`ifDescr`), LLD filters by name and EntryStatus.
- HC-RMON-MIB (RFC 3273) 64-bit counters for octets, packets and frame-size buckets when present,
  32-bit RMON-MIB counters otherwise, chosen per entry by the discovery script.
- Single statistics walk per interval; every metric is a dependent item.
- Polling intervals, storage periods and every threshold as macros (with interface context).
- Triggers: frame errors (CRC two levels, runts, fragments, jabbers, collisions, oversize, probe
  drops), broadcast and multicast storms in pps and in % of packets with recovery hysteresis, a
  DISASTER trigger for a storm that saturates the link, anomaly triggers against the previous weeks
  (`baselinedev`/`baselinewma`/`trendavg`), no-data and empty-table triggers; dependencies so that
  one problem raises one alert.
- Value maps (EntryStatus, counter width), tags, 4 graph prototypes, a template dashboard.
- Naming, keys, tags, macros, descriptions, opdata, manual close and dashboard aligned with the
  official Zabbix template guidelines (compliance table in the README, deviations justified).
- Generator with deterministic UUIDs, static validator, Duktape tests of the JavaScript steps,
  import check against the Zabbix 7.0/7.4/8.0 frontend import code, GitHub Actions workflow.

### Removed (compared to the internal export)
- The history, alarm, hosts, hostTopN, matrix, filter, capture and event groups: rarely implemented,
  device-configuration dependent, and the hosts/matrix tables expose every MAC address of the
  segment. Only the statistics group (and its HC extension) is kept.
- "Total since up" items computed from Counter32 values (they wrapped every ~4.29 GB).
