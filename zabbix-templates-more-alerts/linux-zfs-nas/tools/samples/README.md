`zpool-status-healthy.json` follows a real answer of `zpool status -j --json-int` (OpenZFS 2.4), with names, identifiers and serial
numbers replaced. The failures used by the tests are built from it in `../zpool_samples.py`, after the source code of
`zpool status` (`cmd/zpool/zpool_main.c`, OpenZFS 2.4.0): they were not recorded on a broken pool.
