# Changelog

## 7.0-1 (2026-12-24)

- "Controller has been restarted" reads `snmpEngineTime` instead of `sysUpTime`. `sysUpTime` follows the clock of the iDRAC6 and jumps
  when that clock is set after a start (seen 409 days ahead), so the alert could stay silent after a real restart. Same trigger UUID and same
  item keys: the history is kept when the template is imported again.
- `tools/run_checks.sh`: strings to refuse that belong to one site are now given by the environment (`LAB_STRINGS`).

## 7.0-0 (2026-11-21)

- Initial release generated deterministically from real iDRAC6 `Dell-RAC-MIB` (`1.3.6.1.4.1.674.10892.2.*`) and `SNMPv2-MIB` OIDs.
