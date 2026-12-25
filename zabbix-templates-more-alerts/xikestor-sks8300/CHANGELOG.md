# Changelog

## 7.0-1

- First version: the standard template 7.0-1 with 24 more alerts, and three items computed from the walks that it already collects (no request added).
- "Link down" is an *Information*; the ports that must never go down are declared with `{$SKS8300.IF.CRITICAL}`.
- A value that is missing from an answer is left out instead of making its item unsupported.
- "In half-duplex mode" no longer opens for a second each time a link comes back.
- The memory utilization is computed from the walk itself: it stops when the walk stops.
