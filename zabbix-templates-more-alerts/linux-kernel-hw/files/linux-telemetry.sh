#!/bin/sh
# Lightweight POSIX sh + awk telemetry collector (1s / 30s) for Zabbix agent / agent 2.
# Usage: linux-telemetry.sh [fast|slow|temp.discovery]
# "Extended alerts" version: same output as the standard collector, plus
#   - slow: systemd_restarts_total (sum of the automatic restarts of all loaded services),
#   - slow: temps, one value per hwmon sensor, and mode temp.discovery to discover them.
# A source that cannot be read makes the script exit non-zero (item unsupported with the
# error message) instead of reporting invented zeros. cpu_freq_avg_hz is 0 when the kernel
# exposes no cpufreq policy (typical in VMs).
# SPDX-License-Identifier: MIT
set -eu

MODE="${1:-fast}"
HWMON_ROOT="${HWMON_ROOT:-/sys/class/hwmon}" # changed by the tests only
LC_ALL=C
export LC_ALL

# read_hwmon values    : ,"hwmon_cpu_max_c":..,"hwmon_nvme_max_c":..,"temps":{..}  (absent when no sensor)
# read_hwmon discovery : [{"{#TEMP.ID}":..,"{#TEMP.CHIP}":..,"{#TEMP.LABEL}":..}]
# A sensor that cannot be read (sleeping device) is skipped.
read_hwmon() {
  out_mode="$1"
  set --
  for h in "$HWMON_ROOT"/hwmon*; do
    [ -r "$h/name" ] && set -- "$@" "$h/name" "$h"/temp*_input
  done
  awk -v mode="$out_mode" '
    function first(f,    v, ok) { ok = (getline v < f); close(f); return ok > 0 ? v : "" }
    BEGIN {
      for (i = 1; i < ARGC; i++) {
        f = ARGV[i]
        if (f ~ /\/name$/) {
          chip = first(f); idx = count[chip]++
          cpu = (chip == "coretemp" || chip == "k10temp" || chip == "zenpower")
          label = cpu ? "CPU " (++cpus) : chip " #" idx
          continue
        }
        v = first(f)
        if (v !~ /^-?[0-9]+$/) continue
        lf = f; sub(/_input$/, "_label", lf)
        lbl = first(lf); gsub(/["\\]/, "", lbl); gsub(/^[ \t]+|[ \t]+$/, "", lbl)
        if (lbl == "") { lbl = f; sub(/^.*\//, "", lbl); sub(/_input$/, "", lbl) }
        safe = lbl; gsub(/[ \/:]/, "_", safe)
        id = chip "_" idx "_" safe
        if ((cpu || chip == "acpitz") && (cmax == "" || v + 0 > cmax)) cmax = v + 0
        if (chip == "nvme" && (nmax == "" || v + 0 > nmax)) nmax = v + 0
        sep = n++ ? "," : ""
        temps = temps sep sprintf("\"%s\":%.1f", id, v / 1000)
        list = list sep sprintf("{\"{#TEMP.ID}\":\"%s\",\"{#TEMP.CHIP}\":\"%s\",\"{#TEMP.LABEL}\":\"%s\"}", id, label, lbl)
      }
      if (mode == "discovery") { print "[" list "]"; exit }
      if (cmax != "") printf ",\"hwmon_cpu_max_c\":%.1f", cmax / 1000
      if (nmax != "") printf ",\"hwmon_nvme_max_c\":%.1f", nmax / 1000
      if (n) printf ",\"temps\":{%s}", temps
    }' "$@"
}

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

  # Automatic restarts counted by systemd (NRestarts, systemd >= 235). The field is left out, not
  # set to 0, when it cannot be read.
  restarts=""
  if out=$(systemctl show '*' --type=service --property=NRestarts 2>/dev/null); then
    restarts=$(printf '%s\n' "$out" | awk -F= '$1=="NRestarts" { s+=$2; n++ } END { if (n) printf "%.0f", s }')
  fi

  hwmon_json=$(read_hwmon values)
  printf '{"systemd_failed":%d,"systemd_active":%d%s%s}\n' "$sys_failed" "$sys_active" \
    "${restarts:+,\"systemd_restarts_total\":$restarts}" "$hwmon_json"
  exit 0
fi

if [ "$MODE" = "temp.discovery" ]; then
  read_hwmon discovery
  exit 0
fi

echo "Usage: $0 [fast|slow|temp.discovery]" >&2
exit 2
