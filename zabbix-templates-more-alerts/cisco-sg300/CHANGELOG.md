# Changelog

## 7.0-1

- First version: the standard template 7.0-1 with 34 more alerts, two more SNMP walks, the state of the configuration and the number of ports with a link.
- "Link down" is an *Information*; the ports that must never go down are declared with `{$SG300.IF.CRITICAL}`.
- A value that is missing from an answer is left out instead of making its item unsupported; models without PoE need no setting.
- The states of the links and of PoE are stored at each reading: an alert that waits for a more serious one closes a minute after it, instead of up to 6 hours.
