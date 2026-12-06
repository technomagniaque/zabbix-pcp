# Changelog

## 7.0-0 (2026-12-06)
- Initial release of `Ubiquiti airMAX AC by SNMP` (export format `7.0`, compatible with Zabbix `7.0`, `7.4` and `8.0`).
- Full `UBNT-AirMAX-MIB` (`1.3.6.1.4.1.41112.1.4.*`) coverage: radio config, per-chain RSSI, signal/noise/SNR, TX/RX modulation rates, associated stations LLD with 64-bit byte counters (`ubntStaTxBytes`/`ubntStaRxBytes`), capacity, airtime, CINR and latency.
- `FROGFOOT-RESOURCES-MIB` (`1.3.6.1.4.1.10002.*`) memory and load averages + `ubntHostCpuLoad`.
- `IF-MIB::ifTable` interface discovery and counters.
- 1s fast / 30s slow polling macros with 60d history and 1095d trends defaults.
