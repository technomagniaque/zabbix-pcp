// Persistent Zabbix Agent 2 external plugin replacing linux-telemetry.sh and nas-telemetry.sh.
// Pure Go (CGO_ENABLED=0): 0 forks/s for /proc and /sys fast metrics, ~5 MB RAM, <0.5 ms latency.
// Exposes:
//   - linux.telemetry[fast|slow]  (compatible with Linux Kernel and Hardware Telemetry template)
//   - nas.telemetry[fast|slow]    (compatible with Linux ZFS Storage and File Services template)
//
// SPDX-License-Identifier: MIT
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"time"
)

type linuxFast struct {
	VMPswpin           uint64 `json:"vm_pswpin"`
	VMPswpout          uint64 `json:"vm_pswpout"`
	VMPgfault          uint64 `json:"vm_pgfault"`
	VMPgmajfault       uint64 `json:"vm_pgmajfault"`
	TCPCurrEstab       uint64 `json:"tcp_curr_estab"`
	TCPInSegs          uint64 `json:"tcp_in_segs"`
	TCPOutSegs         uint64 `json:"tcp_out_segs"`
	TCPRetransSegs     uint64 `json:"tcp_retrans_segs"`
	UDPInDgrams        uint64 `json:"udp_in_dgrams"`
	UDPOutDgrams       uint64 `json:"udp_out_dgrams"`
	UDPRcvbufErrs      uint64 `json:"udp_rcvbuf_errs"`
	SoftnetPackets     uint64 `json:"softnet_packets"`
	SoftnetDropped     uint64 `json:"softnet_dropped"`
	SoftnetTimeSqueeze uint64 `json:"softnet_time_squeeze"`
	EntropyAvail       uint64 `json:"entropy_avail"`
	FileNrAlloc        uint64 `json:"file_nr_alloc"`
	CPUFreqAvgHz       uint64 `json:"cpu_freq_avg_hz"`
}

type linuxSlow struct {
	SystemdFailed int                `json:"systemd_failed"`
	SystemdActive int                `json:"systemd_active"`
	HwmonCPUMaxC  *float64           `json:"hwmon_cpu_max_c,omitempty"`
	HwmonCPU1MaxC *float64           `json:"hwmon_cpu1_max_c,omitempty"`
	HwmonCPU2MaxC *float64           `json:"hwmon_cpu2_max_c,omitempty"`
	HwmonNVMeMaxC *float64           `json:"hwmon_nvme_max_c,omitempty"`
	Temps         map[string]float64 `json:"temps,omitempty"`
}

type tempDiscoveryEntry struct {
	ID    string `json:"{#TEMP.ID}"`
	Chip  string `json:"{#TEMP.CHIP}"`
	Label string `json:"{#TEMP.LABEL}"`
}

type nasFast struct {
	ArcSizeB             uint64  `json:"arc_size_b"`
	ArcCMaxB             uint64  `json:"arc_c_max_b"`
	ArcHits              uint64  `json:"arc_hits"`
	ArcMisses            uint64  `json:"arc_misses"`
	ArcHitPct            float64 `json:"arc_hit_pct"`
	L2Hits               uint64  `json:"l2_hits"`
	L2Misses             uint64  `json:"l2_misses"`
	PoolArcReadOps       uint64  `json:"pool_arc_read_ops"`
	PoolArcReadBytes     uint64  `json:"pool_arc_read_bytes"`
	PoolArcWriteOps      uint64  `json:"pool_arc_write_ops"`
	PoolArcWriteBytes    uint64  `json:"pool_arc_write_bytes"`
	PoolDirectReadBytes  uint64  `json:"pool_direct_read_bytes"`
	PoolDirectWriteBytes uint64  `json:"pool_direct_write_bytes"`
	SMBConns             uint64  `json:"smb_conns"`
	AppWebUIConns        uint64  `json:"app_webui_conns"`
	NFSRDMAConns         uint64  `json:"nfs_rdma_conns"`
}

type nasSlow struct {
	PoolSizeB   uint64 `json:"pool_size_b"`
	PoolAllocB  uint64 `json:"pool_alloc_b"`
	PoolFreeB   uint64 `json:"pool_free_b"`
	PoolFragPct uint64 `json:"pool_frag_pct"`
	PoolCapPct  uint64 `json:"pool_cap_pct"`
	PoolHealthy int    `json:"pool_healthy"`
	RDMAUp      int    `json:"rdma_up"`
	SvcSMB      int    `json:"svc_smb"`
	SvcNFS      int    `json:"svc_nfs"`
	SvcApp      int    `json:"svc_app"`
}

type nasConfig struct {
	Pool        string
	RDMADev     string
	NFSRDMAPort string
	SMBPort     int
	AppPort     int
	SMBUnit     string
	NFSUnit     string
	AppUnit     string
}

func loadNASConfig(path string) nasConfig {
	cfg := nasConfig{
		Pool:        "tank",
		RDMADev:     "rdma0",
		NFSRDMAPort: "20049",
		SMBPort:     445,
		AppPort:     8080,
		SMBUnit:     "smbd",
		NFSUnit:     "nfs-server",
		AppUnit:     "",
	}
	f, err := os.Open(path)
	if err != nil {
		return cfg
	}
	defer f.Close()

	sc := bufio.NewScanner(f)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		k, v, ok := strings.Cut(line, "=")
		if !ok {
			continue
		}
		k = strings.TrimSpace(k)
		v = strings.Trim(strings.TrimSpace(v), `"'`)
		switch k {
		case "POOL":
			if v != "" {
				cfg.Pool = v
			}
		case "RDMA_DEV":
			if v != "" {
				cfg.RDMADev = v
			}
		case "NFS_RDMA_PORT":
			if v != "" {
				cfg.NFSRDMAPort = v
			}
		case "SMB_PORT":
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				cfg.SMBPort = n
			}
		case "APP_PORT":
			if n, err := strconv.Atoi(v); err == nil && n > 0 {
				cfg.AppPort = n
			}
		case "SMB_UNIT":
			if v != "" {
				cfg.SMBUnit = v
			}
		case "NFS_UNIT":
			if v != "" {
				cfg.NFSUnit = v
			}
		case "APP_UNIT", "QBT_UNIT":
			if v != "" {
				cfg.AppUnit = v
			}
		}
	}
	return cfg
}

func readUintFile(path string) uint64 {
	b, err := os.ReadFile(path)
	if err != nil {
		return 0
	}
	fields := strings.Fields(string(b))
	if len(fields) == 0 {
		return 0
	}
	v, _ := strconv.ParseUint(fields[0], 10, 64)
	return v
}

func collectLinuxFast() (string, error) {
	var out linuxFast

	// /proc/vmstat
	if f, err := os.Open("/proc/vmstat"); err == nil {
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) < 2 {
				continue
			}
			switch fields[0] {
			case "pswpin":
				out.VMPswpin, _ = strconv.ParseUint(fields[1], 10, 64)
			case "pswpout":
				out.VMPswpout, _ = strconv.ParseUint(fields[1], 10, 64)
			case "pgfault":
				out.VMPgfault, _ = strconv.ParseUint(fields[1], 10, 64)
			case "pgmajfault":
				out.VMPgmajfault, _ = strconv.ParseUint(fields[1], 10, 64)
			}
		}
		f.Close()
	}

	// /proc/net/snmp
	if b, err := os.ReadFile("/proc/net/snmp"); err == nil {
		lines := strings.Split(string(b), "\n")
		for i := 0; i+1 < len(lines); i += 2 {
			hdr := strings.Fields(lines[i])
			val := strings.Fields(lines[i+1])
			if len(hdr) == 0 || len(hdr) != len(val) {
				continue
			}
			switch hdr[0] {
			case "Tcp:":
				for j := 1; j < len(hdr); j++ {
					switch hdr[j] {
					case "CurrEstab":
						out.TCPCurrEstab, _ = strconv.ParseUint(val[j], 10, 64)
					case "InSegs":
						out.TCPInSegs, _ = strconv.ParseUint(val[j], 10, 64)
					case "OutSegs":
						out.TCPOutSegs, _ = strconv.ParseUint(val[j], 10, 64)
					case "RetransSegs":
						out.TCPRetransSegs, _ = strconv.ParseUint(val[j], 10, 64)
					}
				}
			case "Udp:":
				for j := 1; j < len(hdr); j++ {
					switch hdr[j] {
					case "InDatagrams":
						out.UDPInDgrams, _ = strconv.ParseUint(val[j], 10, 64)
					case "OutDatagrams":
						out.UDPOutDgrams, _ = strconv.ParseUint(val[j], 10, 64)
					case "RcvbufErrors":
						out.UDPRcvbufErrs, _ = strconv.ParseUint(val[j], 10, 64)
					}
				}
			}
		}
	}

	// /proc/net/softnet_stat (hex columns 0=packets, 1=dropped, 2=time_squeeze)
	if f, err := os.Open("/proc/net/softnet_stat"); err == nil {
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) < 3 {
				continue
			}
			if v, err := strconv.ParseUint(fields[0], 16, 64); err == nil {
				out.SoftnetPackets += v
			}
			if v, err := strconv.ParseUint(fields[1], 16, 64); err == nil {
				out.SoftnetDropped += v
			}
			if v, err := strconv.ParseUint(fields[2], 16, 64); err == nil {
				out.SoftnetTimeSqueeze += v
			}
		}
		f.Close()
	}

	out.EntropyAvail = readUintFile("/proc/sys/kernel/random/entropy_avail")
	out.FileNrAlloc = readUintFile("/proc/sys/fs/file-nr")

	// CPU average frequency
	policies, _ := filepath.Glob("/sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq")
	var sumHz, cnt uint64
	for _, p := range policies {
		khz := readUintFile(p)
		if khz > 0 {
			sumHz += khz * 1000
			cnt++
		}
	}
	if cnt > 0 {
		out.CPUFreqAvgHz = sumHz / cnt
	}

	data, err := json.Marshal(out)
	return string(data), err
}

func collectLinuxSlow() (string, error) {
	var out linuxSlow

	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()
	if b, err := exec.CommandContext(ctx, "systemctl", "list-units", "--all", "--no-legend", "--plain", "--no-pager").Output(); err == nil {
		sc := bufio.NewScanner(strings.NewReader(string(b)))
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) >= 3 {
				switch fields[2] {
				case "active":
					out.SystemdActive++
				case "failed":
					out.SystemdFailed++
				}
			}
		}
	}

	out.HwmonCPUMaxC, out.HwmonCPU1MaxC, out.HwmonCPU2MaxC, out.HwmonNVMeMaxC, out.Temps = readHwmonAll("/sys/class/hwmon")

	data, err := json.Marshal(out)
	return string(data), err
}

func readHwmonAll(hwmonBase string) (*float64, *float64, *float64, *float64, map[string]float64) {
	var cpuMaxMilli, nvmeMaxMilli int64
	var hasCPU, hasNVMe bool
	var cpuSockets []int64
	tempsMap := make(map[string]float64)
	chipCounts := make(map[string]int)

	hwmons, _ := filepath.Glob(filepath.Join(hwmonBase, "hwmon*"))
	sort.Strings(hwmons)
	for _, h := range hwmons {
		nb, err := os.ReadFile(filepath.Join(h, "name"))
		if err != nil {
			continue
		}
		name := strings.TrimSpace(string(nb))
		if name == "" {
			continue
		}
		chipIdx := chipCounts[name]
		chipCounts[name]++
		isCPU := name == "coretemp" || name == "k10temp" || name == "zenpower" || name == "acpitz"
		isNVMe := name == "nvme"
		var sockMax int64
		var hasSock bool

		temps, _ := filepath.Glob(filepath.Join(h, "temp*_input"))
		sort.Strings(temps)
		for _, tf := range temps {
			tb, err := os.ReadFile(tf)
			if err != nil {
				continue
			}
			v, err := strconv.ParseInt(strings.TrimSpace(string(tb)), 10, 64)
			if err != nil {
				continue
			}
			base := strings.TrimSuffix(filepath.Base(tf), "_input")
			lbl := base
			if lb, err := os.ReadFile(strings.TrimSuffix(tf, "_input") + "_label"); err == nil {
				if s := strings.TrimSpace(string(lb)); s != "" {
					lbl = s
				}
			}
			safeLbl := strings.NewReplacer(" ", "_", "/", "_", ":", "_").Replace(lbl)
			id := fmt.Sprintf("%s_%d_%s", name, chipIdx, safeLbl)
			tempsMap[id] = math.Round(float64(v)/100.0) / 10.0

			if isCPU {
				if !hasCPU || v > cpuMaxMilli {
					cpuMaxMilli = v
					hasCPU = true
				}
				if !hasSock || v > sockMax {
					sockMax = v
					hasSock = true
				}
			}
			if isNVMe && (!hasNVMe || v > nvmeMaxMilli) {
				nvmeMaxMilli = v
				hasNVMe = true
			}
		}
		if isCPU && hasSock {
			cpuSockets = append(cpuSockets, sockMax)
		}
	}
	var cpuOut, cpu1Out, cpu2Out, nvmeOut *float64
	if hasCPU {
		v := math.Round(float64(cpuMaxMilli)/100.0) / 10.0
		cpuOut = &v
	}
	if len(cpuSockets) >= 1 {
		v1 := math.Round(float64(cpuSockets[0])/100.0) / 10.0
		cpu1Out = &v1
	}
	if len(cpuSockets) >= 2 {
		v2 := math.Round(float64(cpuSockets[1])/100.0) / 10.0
		cpu2Out = &v2
	} else if len(cpuSockets) == 1 {
		v2 := *cpu1Out
		cpu2Out = &v2
	}
	if hasNVMe {
		v := math.Round(float64(nvmeMaxMilli)/100.0) / 10.0
		nvmeOut = &v
	}
	return cpuOut, cpu1Out, cpu2Out, nvmeOut, tempsMap
}

func discoverLinuxTemps() (string, error) {
	list := make([]tempDiscoveryEntry, 0)
	hwmons, _ := filepath.Glob("/sys/class/hwmon/hwmon*")
	sort.Strings(hwmons)
	chipCounts := make(map[string]int)
	cpuIdx := 0
	for _, h := range hwmons {
		nb, err := os.ReadFile(filepath.Join(h, "name"))
		if err != nil {
			continue
		}
		name := strings.TrimSpace(string(nb))
		if name == "" {
			continue
		}
		chipIdx := chipCounts[name]
		chipCounts[name]++
		isCPU := name == "coretemp" || name == "k10temp" || name == "zenpower"
		chipLabel := fmt.Sprintf("%s #%d", name, chipIdx)
		if isCPU {
			cpuIdx++
			chipLabel = fmt.Sprintf("CPU %d", cpuIdx)
		}
		temps, _ := filepath.Glob(filepath.Join(h, "temp*_input"))
		sort.Strings(temps)
		for _, tf := range temps {
			if _, err := os.ReadFile(tf); err != nil {
				continue
			}
			base := strings.TrimSuffix(filepath.Base(tf), "_input")
			lbl := base
			if lb, err := os.ReadFile(strings.TrimSuffix(tf, "_input") + "_label"); err == nil {
				if s := strings.TrimSpace(string(lb)); s != "" {
					lbl = s
				}
			}
			safeLbl := strings.NewReplacer(" ", "_", "/", "_", ":", "_").Replace(lbl)
			id := fmt.Sprintf("%s_%d_%s", name, chipIdx, safeLbl)
			list = append(list, tempDiscoveryEntry{
				ID:    id,
				Chip:  chipLabel,
				Label: lbl,
			})
		}
	}
	data, err := json.Marshal(list)
	return string(data), err
}

func readSingleTemp(mode, id string) (string, error) {
	_, cpu1, cpu2, _, temps := readHwmonAll("/sys/class/hwmon")
	switch mode {
	case "cpu1_temp":
		if cpu1 == nil {
			return "0", nil
		}
		return strconv.FormatFloat(*cpu1, 'f', -1, 64), nil
	case "cpu2_temp":
		if cpu2 == nil {
			return "0", nil
		}
		return strconv.FormatFloat(*cpu2, 'f', -1, 64), nil
	case "temp":
		v, ok := temps[id]
		if !ok {
			return "", fmt.Errorf("temperature sensor %q not found", id)
		}
		return strconv.FormatFloat(v, 'f', -1, 64), nil
	default:
		return "", fmt.Errorf("unknown temp mode %q", mode)
	}
}

func countTCPEstablished(ports []int) map[int]uint64 {
	want := make(map[int]uint64, len(ports))
	for _, p := range ports {
		want[p] = 0
	}
	for _, path := range []string{"/proc/net/tcp", "/proc/net/tcp6"} {
		f, err := os.Open(path)
		if err != nil {
			continue
		}
		sc := bufio.NewScanner(f)
		sc.Scan() // skip header
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) < 4 || fields[3] != "01" {
				continue
			}
			idx := strings.LastIndexByte(fields[1], ':')
			if idx < 0 {
				continue
			}
			p64, err := strconv.ParseUint(fields[1][idx+1:], 16, 16)
			if err != nil {
				continue
			}
			p := int(p64)
			if _, ok := want[p]; ok {
				want[p]++
			}
		}
		f.Close()
	}
	return want
}

func collectNASFast(cfgPath string) (string, error) {
	cfg := loadNASConfig(cfgPath)
	var out nasFast

	// /proc/spl/kstat/zfs/arcstats
	if f, err := os.Open("/proc/spl/kstat/zfs/arcstats"); err == nil {
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) < 3 {
				continue
			}
			v, err := strconv.ParseUint(fields[2], 10, 64)
			if err != nil {
				continue
			}
			switch fields[0] {
			case "size":
				out.ArcSizeB = v
			case "c_max":
				out.ArcCMaxB = v
			case "hits":
				out.ArcHits = v
			case "misses":
				out.ArcMisses = v
			case "l2_hits":
				out.L2Hits = v
			case "l2_misses":
				out.L2Misses = v
			}
		}
		f.Close()
	}
	if tot := out.ArcHits + out.ArcMisses; tot > 0 {
		out.ArcHitPct = math.Round(float64(out.ArcHits)*10000.0/float64(tot)) / 100.0
	}

	// /proc/spl/kstat/zfs/<POOL>/iostats
	iostatsPath := fmt.Sprintf("/proc/spl/kstat/zfs/%s/iostats", cfg.Pool)
	if f, err := os.Open(iostatsPath); err == nil {
		sc := bufio.NewScanner(f)
		for sc.Scan() {
			fields := strings.Fields(sc.Text())
			if len(fields) < 3 {
				continue
			}
			v, err := strconv.ParseUint(fields[2], 10, 64)
			if err != nil {
				continue
			}
			switch fields[0] {
			case "arc_read_count":
				out.PoolArcReadOps = v
			case "arc_read_bytes":
				out.PoolArcReadBytes = v
			case "arc_write_count":
				out.PoolArcWriteOps = v
			case "arc_write_bytes":
				out.PoolArcWriteBytes = v
			case "direct_read_bytes":
				out.PoolDirectReadBytes = v
			case "direct_write_bytes":
				out.PoolDirectWriteBytes = v
			}
		}
		f.Close()
	}

	// Pure-Go TCP ESTABLISHED counts (no ss fork)
	tcpCounts := countTCPEstablished([]int{cfg.SMBPort, cfg.AppPort})
	out.SMBConns = tcpCounts[cfg.SMBPort]
	out.AppWebUIConns = tcpCounts[cfg.AppPort]

	// NFS/RDMA iWARP connections (only invoke rdma if infiniband subsystem exists)
	if _, err := os.Stat("/sys/class/infiniband"); err == nil {
		ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
		if b, err := exec.CommandContext(ctx, "rdma", "res", "show", "cm_id").Output(); err == nil {
			needle := ":" + cfg.NFSRDMAPort
			sc := bufio.NewScanner(strings.NewReader(string(b)))
			for sc.Scan() {
				ln := sc.Text()
				if strings.Contains(ln, "state CONNECT") && strings.Contains(ln, "[rpcrdma]") && strings.Contains(ln, needle) {
					out.NFSRDMAConns++
				}
			}
		}
		cancel()
	}

	data, err := json.Marshal(out)
	return string(data), err
}

func collectNASSlow(cfgPath string) (string, error) {
	cfg := loadNASConfig(cfgPath)
	var out nasSlow

	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
	defer cancel()

	if b, err := exec.CommandContext(ctx, "zpool", "list", "-Hp", "-o", "size,alloc,free,frag,cap,health", cfg.Pool).Output(); err == nil {
		fields := strings.Fields(strings.TrimSpace(string(b)))
		if len(fields) >= 6 {
			out.PoolSizeB, _ = strconv.ParseUint(fields[0], 10, 64)
			out.PoolAllocB, _ = strconv.ParseUint(fields[1], 10, 64)
			out.PoolFreeB, _ = strconv.ParseUint(fields[2], 10, 64)
			out.PoolFragPct, _ = strconv.ParseUint(strings.TrimSuffix(fields[3], "%"), 10, 64)
			out.PoolCapPct, _ = strconv.ParseUint(strings.TrimSuffix(fields[4], "%"), 10, 64)
			if fields[5] == "ONLINE" {
				out.PoolHealthy = 1
			}
		}
	}

	rdmaState := fmt.Sprintf("/sys/class/infiniband/%s/ports/1/state", cfg.RDMADev)
	if b, err := os.ReadFile(rdmaState); err == nil && strings.Contains(string(b), "ACTIVE") {
		out.RDMAUp = 1
	}

	// Single systemctl is-active call for all 3 units
	units := []string{cfg.SMBUnit, cfg.NFSUnit}
	if cfg.AppUnit != "" {
		units = append(units, cfg.AppUnit)
	}
	b, _ := exec.CommandContext(ctx, "systemctl", append([]string{"is-active"}, units...)...).Output()
	lines := strings.Split(strings.TrimSpace(string(b)), "\n")
	if len(lines) >= 1 && strings.TrimSpace(lines[0]) == "active" {
		out.SvcSMB = 1
	}
	if len(lines) >= 2 && strings.TrimSpace(lines[1]) == "active" {
		out.SvcNFS = 1
	}
	if cfg.AppUnit != "" && len(lines) >= 3 && strings.TrimSpace(lines[2]) == "active" {
		out.SvcApp = 1
	}

	data, err := json.Marshal(out)
	return string(data), err
}
