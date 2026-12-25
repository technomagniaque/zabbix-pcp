# Changelog

All notable changes to `NUT Energy and Cost by Zabbix agent` are documented in this file.

## [7.0-2] - 2026-12-24

### Fixed
- `nut.energy.power.server`, `nut.energy.power.others` and `nut.energy.power.avg.day` became *not supported* when the contract file gives
  `null`: reference server that cannot be read, and first minute after midnight for the average of the day. The value is now discarded.
- Item keys and UUIDs are unchanged: the history is kept when the template is imported over the previous version.

## [7.0-1]

- First version.
