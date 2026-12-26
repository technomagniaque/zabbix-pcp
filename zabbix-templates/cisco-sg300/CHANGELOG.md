# Changelog

All notable changes to this template. Versions are `<Zabbix export version>-<revision>`.

## 7.0-2 — 2026-12-26

### Fixed
- *In half-duplex mode* no longer opens for a second when a link goes down or comes back: a port without link answers half
  duplex, and its new state and its new duplex are not stored at the same instant. The alert now needs 5 minutes of link and half duplex, and the
  duplex is stored at each reading.
- *PoE PSE discovery* finds nothing on a model without PoE, instead of becoming "not supported".

## 7.0-1 — 2026-12-07

First public version.

### Added
- Complement of "RMON by SNMP" for Cisco Small Business SG300 / Sx300 switches (CISCOSB MIBs),
  replacing "Cisco IOS by SNMP", which does not fit these switches. No linked template and no traffic
  or error counter (the validator rejects them).
- ICMP and SNMP availability, system strings and uptime, ENTITY-MIB chassis inventory with a
  software-change notice.
- CPU utilization (CISCOSB-rndMng, 1 s / 1 min / 5 min) from one walk; the dummy value 101
  (measurement disabled) is discarded and reported by its own INFO trigger; *High CPU utilization*
  on the 5-minute average (90 % for 15 minutes, hysteresis), documented for SG300 switches that idle
  around 80 %.
- Fan and power supply discoveries (CISCOSB-HWENVIROMENT) from one walk of
  `rlEnvPhysicalDescription`; notPresent slots skipped; critical and warning state triggers.
- PoE: PSE discovery (nominal and consumed power, usage threshold, status, budget usage computed in
  JavaScript) and PoE port discovery named after `ifName` (JavaScript join on `ifIndex`) with
  detection status, class, output power, voltage and current (RFC 3621 + CISCOSB-POE-MIB); triggers
  for faulty / off PSE, high budget usage, port fault and a port that stops delivering power.
- Interface discovery: operational and admin status, speed, duplex; link down (on change) and
  half-duplex triggers.
- Generator with deterministic UUIDs, static validator (CISCOSB OIDs resolved against the MIB files
  in `mibs-sources/`), JavaScript and preprocessing tests (Node.js or Duktape), check for private
  addresses and MAC addresses, import check against the Zabbix 7.0 / 7.4 / 8.0 import code (php-cli
  or the `php:8.3-cli` container).

### Not included
- Temperature: `rlPhdUnitEnvParamTable` does not match the published MIB on firmware 1.4.11.5.
- Memory utilization: no CISCOSB memory object could be checked against a real device.
