#!/bin/sh
# Lightweight POSIX sh + awk telemetry collector (fast 1s / slow 30s)
# for Linux ZFS storage and file services (SMB, NFS/RDMA, application WebUI).
# Usage: nas-telemetry.sh [fast|slow]
#
# A source that cannot be read (kstat file, ss, rdma, zpool) makes the script exit non-zero:
# the master item turns unsupported with the error instead of reporting invented zeros.
#
# SPDX-License-Identifier: MIT
set -eu

export LC_ALL=C

MODE="${1:-fast}"

# Site defaults — override in /etc/default/zabbix-telemetry
POOL="tank"
RDMA_DEV="rdma0"
RDMA_PORT="1"
SMB_PORT="445"
APP_WEBUI_PORT="8080"
NFS_RDMA_PORT="20049"
SMB_UNIT="smbd"
NFS_UNIT="nfs-server"
APP_UNIT="nas-webui"

# Optional path overrides (for testing without root/sysfs)
CONFIG_FILE="${CONFIG_FILE:-/etc/default/zabbix-telemetry}"
ZFS_KSTAT_DIR="${ZFS_KSTAT_DIR:-/proc/spl/kstat/zfs}"
IB_SYSFS_DIR="${IB_SYSFS_DIR:-/sys/class/infiniband}"

# shellcheck disable=SC1090
[ -r "$CONFIG_FILE" ] && . "$CONFIG_FILE"

svc_active() {
  if [ -n "${1:-}" ] && systemctl is-active --quiet "$1" 2>/dev/null; then
    echo 1
  else
    echo 0
  fi
}

if [ "$MODE" = "fast" ]; then
  arc_json=$(awk '
    $1=="size"      { sz=$3 }
    $1=="c_max"     { cmax=$3 }
    $1=="hits"      { hits=$3 }
    $1=="misses"    { misses=$3 }
    $1=="l2_hits"   { l2h=$3 }
    $1=="l2_misses" { l2m=$3 }
    END {
      tot = hits + misses
      pct = (tot > 0) ? (hits * 100.0 / tot) : 0
      printf "\"arc_size_b\":%s,\"arc_c_max_b\":%s,\"arc_hits\":%s,\"arc_misses\":%s,\"arc_hit_pct\":%.2f,\"l2_hits\":%s,\"l2_misses\":%s",
        sz+0, cmax+0, hits+0, misses+0, pct, l2h+0, l2m+0
    }
  ' "$ZFS_KSTAT_DIR/arcstats")

  pool_io_json=$(awk '
    $1=="arc_read_count"     { rc=$3 }
    $1=="arc_read_bytes"     { rb=$3 }
    $1=="arc_write_count"    { wc=$3 }
    $1=="arc_write_bytes"    { wb=$3 }
    $1=="direct_read_bytes"  { drb=$3 }
    $1=="direct_write_bytes" { dwb=$3 }
    END {
      printf "\"pool_arc_read_ops\":%s,\"pool_arc_read_bytes\":%s,\"pool_arc_write_ops\":%s,\"pool_arc_write_bytes\":%s,\"pool_direct_read_bytes\":%s,\"pool_direct_write_bytes\":%s",
        rc+0, rb+0, wc+0, wb+0, drb+0, dwb+0
    }
  ' "$ZFS_KSTAT_DIR/$POOL/iostats")

  # Note: avoid gawk-only regex extensions (e.g. \>) for mawk compatibility
  # Capture each command before parsing: a failing command must fail the item, not read as 0.
  ss_out=$(ss -Htn state established "( sport = :$SMB_PORT or sport = :$APP_WEBUI_PORT )")
  tcp_json=$(printf '%s\n' "$ss_out" | awk -v sp=":$SMB_PORT$" -v ap=":$APP_WEBUI_PORT$" '
    $3 ~ sp { smb++ }
    $3 ~ ap { app++ }
    END { printf "\"smb_conns\":%d,\"app_webui_conns\":%d", smb+0, app+0 }
  ')

  # No RDMA device configured (RDMA_DEV empty): no NFS/RDMA connection is possible.
  nfs_rdma_conns=0
  if [ -n "$RDMA_DEV" ]; then
    rdma_out=$(rdma res show cm_id)
    nfs_rdma_conns=$(printf '%s\n' "$rdma_out" | awk -v port="$NFS_RDMA_PORT" '
      /state CONNECT/ && /\[rpcrdma\]/ && $0 ~ ("src-addr [^ ]*:" port "( |$)") { c++ }
      END { printf "%d", c+0 }
    ')
  fi

  printf '{%s,%s,%s,"nfs_rdma_conns":%d}\n' "$arc_json" "$pool_io_json" "$tcp_json" "$nfs_rdma_conns"
  exit 0
fi

if [ "$MODE" = "slow" ]; then
  zpool_out=$(zpool list -Hp -o size,alloc,free,frag,cap,health "$POOL")
  [ -n "$zpool_out" ] || { echo "zpool list returned nothing for pool $POOL" >&2; exit 1; }
  pool_json=$(printf '%s\n' "$zpool_out" | awk '
    { sz=$1; al=$2; fr=$3; fg=$4; cp=$5; ok=($6 == "ONLINE") ? 1 : 0 }
    END {
      printf "\"pool_size_b\":%.0f,\"pool_alloc_b\":%.0f,\"pool_free_b\":%.0f,\"pool_frag_pct\":%d,\"pool_cap_pct\":%d,\"pool_healthy\":%d",
        sz+0, al+0, fr+0, fg+0, cp+0, ok+0
    }
  ')

  rdma_up=0
  rdma_state_file="$IB_SYSFS_DIR/$RDMA_DEV/ports/$RDMA_PORT/state"
  if [ -n "$RDMA_DEV" ] && [ -r "$rdma_state_file" ] && grep -q "ACTIVE" "$rdma_state_file" 2>/dev/null; then
    rdma_up=1
  fi

  svc_smb=$(svc_active "$SMB_UNIT")
  svc_nfs=$(svc_active "$NFS_UNIT")
  svc_app=$(svc_active "$APP_UNIT")

  printf '{%s,"rdma_up":%d,"svc_smb":%d,"svc_nfs":%d,"svc_app":%d}\n' \
    "$pool_json" "$rdma_up" "$svc_smb" "$svc_nfs" "$svc_app"
  exit 0
fi

echo "Usage: $0 [fast|slow]" >&2
exit 2
