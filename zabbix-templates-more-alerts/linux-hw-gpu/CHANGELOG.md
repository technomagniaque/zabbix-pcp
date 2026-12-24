# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-1: same items and keys, 35 added alerts.
- Corrected: a stopped collector put about 100 items in error, and some stayed there after its return.
- `{$LHW.ALWAYS.ON}`: a workstation that is switched off raises nothing; a server that does not answer raises a *High* alert.
- Corrected: "No data from collector" never fired (it read an item without history); "Collector sequence stalled" fired at every start.
- `files/linux-hw-gpu-exporter` 1.1.0: slowdowns, highest clock, PCIe link, driver resets and memory errors of the cards, speed of the interfaces, rate and errors of the RDMA ports. Optional, and accepted by the standard template.
- `files/linux-hw-gpu-exporter.service`: runs as the user of the agent, because `systemctl` failed with a made-up user and failed units were never counted.
