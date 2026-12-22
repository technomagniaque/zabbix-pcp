# Changelog

## Unreleased
- Docs: every trigger and trigger prototype now has a description (what it signals, the real condition, what to check); no UUID, key, name or expression changed. Descriptions live in `tools/generate_template.py`.

## 7.0-2 (2026-12-06)
- Fix: `mtxrLTEModemTable` OIDs were shifted by one column (the table has no name column):
  RSRP read `mtxrLTEModemCellId`, RSRQ read RSRP. RSRQ/RSRP now read `.3`/`.4`, a RSSI item (`.2`) is added,
  LTE items are named by ifIndex. Item keys and UUIDs unchanged.
- Fix: `IPsec: Active IKE SAs` (`mikrotik.ipsec.tunnels`) read the non-existent OID `.20.1.1.0`; it now reads
  `mtxrIkeSACount` (`.20.1.0`). Key and UUID unchanged.
- Fix: `mikrotik.hotspot.total` is `mtxrHotspotHostCount`, renamed `Hotspot: Hosts`.
- Value map `MIKROTIK-MIB::mtxrPOEStatus`: add states 8-15 from the MIB.
- Perf: the `mtxrInterfaceStatsTable` walk no longer fetches the four unused driver byte/packet columns.
- Cleanup: dead trigger code and unused `{#GAUGE.MULT}` removed from the gauge discovery.
- Test: `tools/test_mib_oids.py` checks every MIKROTIK-MIB OID against the MIB file (`MIKROTIK_MIB=...`).

## 7.0-1 (2026-12-05)
- Initial release: full generic `MIKROTIK-MIB` (enterprises.14988) + `IF-MIB` 64-bit + `HOST-RESOURCES-MIB` + ICMP template using SNMP bulk walks and dependent items/LLD.
- Verified live on Zabbix 8.0.0 with RouterOS 7.24.7 (`hAP ax^3`).
