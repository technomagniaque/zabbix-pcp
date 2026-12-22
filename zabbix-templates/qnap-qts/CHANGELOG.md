# Changelog

## Unreleased
- Docs: every trigger and trigger prototype now has a description (what it signals, the real condition, what to check); no UUID, key, name or expression changed. Descriptions live in `tools/generate_template.py`.

## 7.0-2 (2026-12-06)
- Fix: `qnap.volume.status` read `volumeSSDCache` (0/1), not a status: the `Volume ...: Faulty state` DISASTER
  trigger fired when SSD cache was enabled and never on a real fault. The item is renamed
  `SSD cache enabled` (key and UUID kept) and the wrong trigger prototype is removed.
- Fix: `qnap.app.status` read `appDisplayPermission`; renamed `Display permission` with the MIB value map.
- Fix: fan, PSU, LUN and storage pool states are signed in the MIB (fail/offline/error < 0): these items are now
  `FLOAT`, otherwise a failure made the item unsupported and the trigger silent.
- Fix: storage pool trigger fires on negative states only (`<0`); positive values are normal transitions
  (Qtier, scrubbing, resilvering). New value map `QNAP Storage pool status`.
- Value maps aligned on the MIB: `QNAP Alarm state` (-1 Fail), `QNAP LUN Status` (-1 Offline, 0 Ready, 1 Connected).
- Test: `tools/test_template.py` (value types, column meaning against `NAS.mib` with `QNAP_MIB=...`).

## 7.0-1 (2026-12-05)
- Initial release: full generic `QTS-MIB` (`NAS.mib`, enterprises.55062) + `24681` + `HOST-RESOURCES-MIB` + `IF-MIB` 64-bit + ICMP template using SNMP bulk walks and dependent items/LLD.
- Verified live on Zabbix 8.0.0 with QNAP QTS 5.2.11 (`146` active items, `13` LLD rules, `0` unsupported).
