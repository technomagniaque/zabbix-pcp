#!/usr/bin/env bash
# Build script for Zabbix Agent 2 external plugins.
# Run it ONLY in a build environment (Docker/Podman image Debian 13 with
# golang + libpcp3-dev, see /claude-builds or the podman-builds skill),
# NEVER on a critical machine (Proxmox pve1, NAS debian13zfs1, R730, VM 104).
#
# Environment (all optional):
#   GOOS / GOARCH   target (default linux / amd64)
#   BIN_DIR         output directory (default <this dir>/bin)
#   RUN_TESTS=1     run "go vet" and "go test -race" before building
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${BIN_DIR:-$ROOT/bin}"
GOOS="${GOOS:-linux}"
GOARCH="${GOARCH:-amd64}"
export GOOS GOARCH

command -v go >/dev/null || { echo "error: go not found (build in the Docker/Podman build image)" >&2; exit 1; }
if [ ! -f /usr/include/pcp/pmapi.h ]; then
  echo "error: /usr/include/pcp/pmapi.h missing: install libpcp3-dev (Debian) or pcp (Arch) in the build image" >&2
  exit 1
fi

mkdir -p "$BIN_DIR"

if [ "${RUN_TESTS:-0}" = "1" ]; then
  echo "[0/2] go vet + go test -race ..."
  (cd "$ROOT/linux-telemetry" && go vet ./... && go test -race ./...)
  (cd "$ROOT/pcp" && CGO_ENABLED=1 go vet ./... && CGO_ENABLED=1 go test -race ./...)
fi

echo "[1/2] Building zabbix-agent2-plugin-linux-telemetry (pure Go, CGO_ENABLED=0)..."
(
  cd "$ROOT/linux-telemetry"
  CGO_ENABLED=0 \
    go build -trimpath -ldflags="-s -w" -o "$BIN_DIR/zabbix-agent2-plugin-linux-telemetry" .
)

echo "[2/2] Building zabbix-agent2-plugin-pcp (Go + CGo linked against libpcp.so.3)..."
(
  cd "$ROOT/pcp"
  CGO_ENABLED=1 \
    go build -trimpath -ldflags="-s -w" -o "$BIN_DIR/zabbix-agent2-plugin-pcp" .
)

echo "=== Binaries & dynamic dependencies ==="
ls -lh "$BIN_DIR"
sha256sum "$BIN_DIR"/zabbix-agent2-plugin-*
echo "--- ldd zabbix-agent2-plugin-linux-telemetry ---"
ldd "$BIN_DIR/zabbix-agent2-plugin-linux-telemetry" 2>&1 || true
echo "--- ldd zabbix-agent2-plugin-pcp ---"
ldd "$BIN_DIR/zabbix-agent2-plugin-pcp"
