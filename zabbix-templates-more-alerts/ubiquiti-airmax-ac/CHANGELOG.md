# Changelog

## 7.0-1

- First version: the standard template 7.0-0 with 18 more alerts and the number of interfaces reported.
- "Link down" needs 2 minutes and is *High* on an Ethernet port, *Information* elsewhere; "Ethernet speed degraded" stays open as long as the link is slow; the delay of the ping alert is a macro.
- SNR and memory utilization are computed from the SNMP walk.
- A value that is missing from an answer is left out instead of making its item unsupported.
