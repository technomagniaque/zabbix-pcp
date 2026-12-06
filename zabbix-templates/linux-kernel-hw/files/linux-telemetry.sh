#!/bin/sh
# Lightweight POSIX sh + awk telemetry collector (1s / 30s) for Zabbix agent / agent 2.
# Usage: linux-telemetry.sh [fast|slow]
# A source that cannot be read makes the script exit non-zero (item unsupported with the
# error message) instead of reporting invented zeros. cpu_freq_avg_hz is 0 when the kernel
# exposes no cpufreq policy (typical in VMs).
# SPDX-License-Identifier: MIT
set -eu

MODE="${1:-fast}"

if [ "$MODE" = "fast" ]; then
  vm_json=$(awk '
    $1=="pswpin"     { pswpin=$2 }
    $1=="pswpout"    { pswpout=$2 }
    $1=="pgfault"    { pgfault=$2 }
    $1=="pgmajfault" { pgmajfault=$2 }
    END { printf "\"vm_pswpin\":%d,\"vm_pswpout\":%d,\"vm_pgfault\":%d,\"vm_pgmajfault\":%d", pswpin+0, pswpout+0, pgfault+0, pgmajfault+0 }
  ' /proc/vmstat)

  snmp_json=$(awk '
    $1=="Tcp:" && $2!="RtoAlgorithm" { tcpe=$10; tcpi=$11; tcpo=$12; tcpr=$13 }
    $1=="Udp:" && $2!="InDatagrams"  { udpi=$2; udpo=$5; udpe=$6 }
    END { printf "\"tcp_curr_estab\":%d,\"tcp_in_segs\":%d,\"tcp_out_segs\":%d,\"tcp_retrans_segs\":%d,\"udp_in_dgrams\":%d,\"udp_out_dgrams\":%d,\"udp_rcvbuf_errs\":%d", tcpe+0, tcpi+0, tcpo+0, tcpr+0, udpi+0, udpo+0, udpe+0 }
  ' /proc/net/snmp)

  softnet_json=$(awk '
    function hex2dec(h,    i, c, v, res) {
      h = tolower(h)
      sub(/^0x/, "", h)
      res = 0
      for (i = 1; i <= length(h); i++) {
        c = substr(h, i, 1)
        v = index("0123456789abcdef", c) - 1
        if (v >= 0) res = res * 16 + v
      }
      return res
    }
    {
      pkt += hex2dec($1)
      drp += hex2dec($2)
      sqz += hex2dec($3)
    }
    END { printf "\"softnet_packets\":%.0f,\"softnet_dropped\":%.0f,\"softnet_time_squeeze\":%.0f", pkt+0, drp+0, sqz+0 }
  ' /proc/net/softnet_stat)

  # Note: do NOT replace cat with shell builtin "read": dash reads byte-by-byte
  # and /proc/sys sysctl nodes would return only the first character.
  entropy=$(cat /proc/sys/kernel/random/entropy_avail)
  file_nr=$(awk '{print $1}' /proc/sys/fs/file-nr)

  cpu_freq_avg=0
  set -- /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq
  if [ -r "$1" ]; then
    cpu_freq_avg=$(awk '{ sum += $1 * 1000; n++ } END { printf "%d", (n>0 ? int(sum/n) : 0) }' /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq)
  fi

  printf '{%s,%s,%s,"entropy_avail":%s,"file_nr_alloc":%s,"cpu_freq_avg_hz":%s}\n' \
    "$vm_json" "$snmp_json" "$softnet_json" "$entropy" "$file_nr" "$cpu_freq_avg"
  exit 0
fi

if [ "$MODE" = "slow" ]; then
  # Capture first, count after: a failing systemctl must fail the item, not read as "0 units".
  failed_units=$(systemctl list-units --state=failed --no-legend --plain)
  active_units=$(systemctl list-units --state=active --no-legend --plain)
  sys_failed=$(printf '%s' "$failed_units" | grep -c . || [ $? -eq 1 ])
  sys_active=$(printf '%s' "$active_units" | grep -c . || [ $? -eq 1 ])

  cpu_max_mv=""
  nvme_max_mv=""
  for h in /sys/class/hwmon/hwmon*; do
    [ -r "$h/name" ] || continue
    hname=$(cat "$h/name" 2>/dev/null || true)
    case "$hname" in
      coretemp|k10temp|zenpower|acpitz)
        for t in "$h"/temp*_input; do
          [ -r "$t" ] || continue
          v=$(cat "$t" 2>/dev/null || true)
          [ -n "$v" ] || continue
          if [ -z "$cpu_max_mv" ] || [ "$v" -gt "$cpu_max_mv" ] 2>/dev/null; then
            cpu_max_mv="$v"
          fi
        done
        ;;
      nvme)
        for t in "$h"/temp*_input; do
          [ -r "$t" ] || continue
          v=$(cat "$t" 2>/dev/null || true)
          [ -n "$v" ] || continue
          if [ -z "$nvme_max_mv" ] || [ "$v" -gt "$nvme_max_mv" ] 2>/dev/null; then
            nvme_max_mv="$v"
          fi
        done
        ;;
    esac
  done

  awk -v sf="$sys_failed" -v sa="$sys_active" -v cm="$cpu_max_mv" -v nm="$nvme_max_mv" '
    BEGIN {
      printf "{\"systemd_failed\":%d,\"systemd_active\":%d", sf+0, sa+0
      if (cm != "") printf ",\"hwmon_cpu_max_c\":%.1f", cm/1000.0
      if (nm != "") printf ",\"hwmon_nvme_max_c\":%.1f", nm/1000.0
      printf "}\n"
    }'
  exit 0
fi

echo "Usage: $0 [fast|slow]" >&2
exit 2
