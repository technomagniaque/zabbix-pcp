# Changelog

## 7.0-2 (2026-12-25)

- Generated from the standard version 7.0-3, which now has these corrections of version 7.0-1: paused and restarting containers, no unsupported item,
  the alert about frozen values with its item and its macro, deletion after 1 day. So 15 added alerts instead of 16, and the same alerts in the end.
- The item `pcp.docker.stats.fresh` and its alert keep their key and their name, but have a new UUID.

## 7.0-1 (2026-12-24)

- First extended alerts version, generated from the standard version 7.0-2: same items and keys, 16 added alerts, 3 added items on the host.
- Paused and restarting containers are recognised: the PMDA answers 2 and 4, not 1.
- No item becomes unsupported while pmcd or the PMDA does not work.
- The items of a removed container are deleted after 1 day instead of 7: disabled items still use the configuration cache.
