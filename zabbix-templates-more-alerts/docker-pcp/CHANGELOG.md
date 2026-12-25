# Changelog

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-2: same items and keys, 16 added alerts, 3 added items on the host.
- Paused and restarting containers are recognised: the PMDA answers 2 and 4, not 1.
- No item becomes unsupported while pmcd or the PMDA does not work.
- The items of a removed container are deleted after 1 day instead of 7: disabled items still use the configuration cache.
