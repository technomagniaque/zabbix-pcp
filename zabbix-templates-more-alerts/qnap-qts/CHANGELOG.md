# Changelog

## 7.0-1

- First version: the standard template 7.0-2 with 37 more alerts and two items computed from its own SNMP walks (no more request to the NAS).
- A disk, RAID group, pool, volume, enclosure, fan or power supply that leaves its table keeps its items for 7 days, so that its loss can be told.
- Values of -1, a volume of size 0 and a CPU text without a number no longer make an item unsupported.
