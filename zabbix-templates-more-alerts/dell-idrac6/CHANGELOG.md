# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-0: same items and keys, 34 added alerts.
- The health status is stored at each reading: "warning state" closes just after "critical state", instead of up to 6 hours later.
- 15 added items: refused SNMP requests, and the platform event traps decoded with Dell's DELL-ASF-MIB.
- "Controller has been restarted" reads `snmpEngineTime`: `sysUpTime` jumps when the clock of the iDRAC6 is set.
