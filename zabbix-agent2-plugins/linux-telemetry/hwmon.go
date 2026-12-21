// hwmon temperature scanning shared by linux.telemetry[slow], [temp.discovery],
// [cpu1_temp], [cpu2_temp] and [temp,<id>].
//
// One scanner feeds every mode so that the sensor IDs, the CPU classification
// and the socket numbering are always identical between the discovery and the
// readings.
//
// SPDX-License-Identifier: MIT
package main

import (
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
)

// defaultSysRoot is the sysfs mount point; tests point the functions at a fake tree.
const defaultSysRoot = "/sys"

// cpuSocketDrivers are hwmon drivers that report one CPU package (or die) per
// hwmon chip. acpitz is deliberately NOT here: it is an ACPI thermal zone
// (motherboard), not a CPU socket. It still contributes to hwmon_cpu_max_c for
// compatibility with the original linux-telemetry.sh / template contract.
var cpuSocketDrivers = map[string]bool{"coretemp": true, "k10temp": true, "zenpower": true}

// cpuMaxDrivers are the drivers aggregated into hwmon_cpu_max_c (template contract).
var cpuMaxDrivers = map[string]bool{"coretemp": true, "k10temp": true, "zenpower": true, "acpitz": true}

// Characters that would break a Zabbix item key parameter or the JSONPath
// $.temps['<id>'] used by the template are replaced in sensor IDs.
var (
	labelReplacer = strings.NewReplacer(" ", "_", "/", "_", ":", "_",
		",", "_", "[", "_", "]", "_", "'", "_", `"`, "_", `\`, "_")
	nameReplacer = strings.NewReplacer(",", "_", "[", "_", "]", "_", "'", "_", `"`, "_", `\`, "_")
)

type hwmonSensor struct {
	ID    string
	Label string
	Milli int64
	Err   error // read error of tempN_input (sensor present but unreadable)
}

type hwmonChip struct {
	Dir     string
	Name    string
	Index   int  // per-driver index used in sensor IDs (CPU chips: socket order)
	CPU     bool // one CPU package/die per chip (coretemp, k10temp, zenpower)
	Socket  int  // 0-based CPU socket rank, -1 when not a CPU chip or unidentified
	Read    bool // sensors were read (false when filtered out by the caller)
	Sensors []hwmonSensor

	socketKey int // physical package id (or die id) before ranking, -1 unknown
	orderKey  string
}

// hwmonFilter tells the scanner which chips need their sensors read.
// nil means all chips.
type hwmonFilter func(name string) bool

// numSuffix returns the integer that follows prefix in s (hwmon12 -> 12,
// temp3_input -> 3). Unparsable names sort last.
func numSuffix(s, prefix, suffix string) int {
	s = strings.TrimSuffix(strings.TrimPrefix(s, prefix), suffix)
	n, err := strconv.Atoi(s)
	if err != nil {
		return math.MaxInt32
	}
	return n
}

func sortNumeric(paths []string, prefix, suffix string) {
	sort.SliceStable(paths, func(i, j int) bool {
		a := numSuffix(filepath.Base(paths[i]), prefix, suffix)
		b := numSuffix(filepath.Base(paths[j]), prefix, suffix)
		if a != b {
			return a < b
		}
		return paths[i] < paths[j]
	})
}

func readTrim(path string) (string, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return strings.TrimSpace(string(b)), nil
}

func readMilli(path string) (int64, error) {
	s, err := readTrim(path)
	if err != nil {
		return 0, err
	}
	v, err := strconv.ParseInt(s, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("%s: invalid value %q", path, s)
	}
	return v, nil
}

func milliToC(v int64) float64 { return math.Round(float64(v)/100.0) / 10.0 }

// chipName reads hwmonN/name, falling back to hwmonN/device/name for drivers
// registered with the deprecated hwmon_device_register() API.
func chipName(dir string) (string, error) {
	n, err := readTrim(filepath.Join(dir, "name"))
	if err == nil && n != "" {
		return n, nil
	}
	if n2, err2 := readTrim(filepath.Join(dir, "device", "name")); err2 == nil && n2 != "" {
		return n2, nil
	}
	if err == nil {
		err = errors.New("empty name")
	}
	return "", err
}

// coretempSocket returns the package (die) id of a coretemp chip, from the
// "Package id N" label (or "Physical id N" on old kernels), else from the
// platform device name coretemp.N. Both are set from the same id by the kernel.
func coretempSocket(dir string, labels []string) int {
	for _, l := range labels {
		for _, p := range []string{"Package id ", "Physical id "} {
			if strings.HasPrefix(l, p) {
				if n, err := strconv.Atoi(strings.TrimSpace(strings.TrimPrefix(l, p))); err == nil && n >= 0 {
					return n
				}
			}
		}
	}
	if dev, err := filepath.EvalSymlinks(filepath.Join(dir, "device")); err == nil {
		base := filepath.Base(dev)
		if strings.HasPrefix(base, "coretemp.") {
			if n, err := strconv.Atoi(strings.TrimPrefix(base, "coretemp.")); err == nil && n >= 0 {
				return n
			}
		}
	}
	return -1
}

// pciSocket maps a PCI-attached CPU sensor (k10temp, zenpower: one per data
// fabric node) to its physical package through
// device/numa_node -> node<N>/cpulist -> cpu<M>/topology/physical_package_id.
// It returns -1 when the chain is unavailable (NUMA disabled, no device link).
func pciSocket(sysRoot, dir string) (int, string) {
	dev, err := filepath.EvalSymlinks(filepath.Join(dir, "device"))
	if err != nil {
		return -1, ""
	}
	order := filepath.Base(dev) // PCI address: stable, sorts in node order
	nodeStr, err := readTrim(filepath.Join(dev, "numa_node"))
	if err != nil {
		return -1, order
	}
	node, err := strconv.Atoi(nodeStr)
	if err != nil || node < 0 {
		return -1, order
	}
	cpulist, err := readTrim(filepath.Join(sysRoot, "devices", "system", "node", fmt.Sprintf("node%d", node), "cpulist"))
	if err != nil || cpulist == "" {
		return -1, order
	}
	first := cpulist
	if i := strings.IndexAny(first, ",-"); i >= 0 {
		first = first[:i]
	}
	pkg, err := readTrim(filepath.Join(sysRoot, "devices", "system", "cpu", "cpu"+first, "topology", "physical_package_id"))
	if err != nil {
		return -1, order
	}
	n, err := strconv.Atoi(pkg)
	if err != nil || n < 0 {
		return -1, order
	}
	return n, order
}

// singlePackage reports whether every online CPU belongs to one physical
// package: then a CPU chip whose socket cannot be read is necessarily socket 0.
func singlePackage(sysRoot string) bool {
	files, _ := filepath.Glob(filepath.Join(sysRoot, "devices", "system", "cpu", "cpu[0-9]*", "topology", "physical_package_id"))
	if len(files) == 0 {
		return false
	}
	seen := ""
	for _, f := range files {
		v, err := readTrim(f)
		if err != nil {
			return false
		}
		if seen == "" {
			seen = v
		} else if v != seen {
			return false
		}
	}
	return true
}

// scanHwmon walks <sysRoot>/class/hwmon once and returns every chip in a
// stable order. Chip names are always read (they define the per-driver
// indexes); temperatures and labels are read only for chips accepted by want.
func scanHwmon(sysRoot string, want hwmonFilter) ([]hwmonChip, error) {
	dirs, err := filepath.Glob(filepath.Join(sysRoot, "class", "hwmon", "hwmon*"))
	if err != nil {
		return nil, err
	}
	sortNumeric(dirs, "hwmon", "")

	chips := make([]hwmonChip, 0, len(dirs))
	for _, d := range dirs {
		name, err := chipName(d)
		if err != nil {
			// A hwmon directory without a readable name cannot be identified
			// (and gets no stable ID): skip it rather than invent one.
			continue
		}
		c := hwmonChip{Dir: d, Name: name, CPU: cpuSocketDrivers[name], Socket: -1, socketKey: -1, orderKey: d}
		read := want == nil || want(name)
		var labels []string
		if read || c.CPU {
			// CPU chips always need their labels to find the socket.
			inputs, _ := filepath.Glob(filepath.Join(d, "temp*_input"))
			sortNumeric(inputs, "temp", "_input")
			used := make(map[string]bool, len(inputs))
			safeName := nameReplacer.Replace(name)
			for _, in := range inputs {
				base := strings.TrimSuffix(filepath.Base(in), "_input")
				lbl := base
				if s, err := readTrim(strings.TrimSuffix(in, "_input") + "_label"); err == nil && s != "" {
					lbl = s
				}
				labels = append(labels, lbl)
				if !read {
					continue
				}
				s := hwmonSensor{Label: lbl}
				s.Milli, s.Err = readMilli(in)
				// ID is completed once the chip index is known.
				s.ID = safeName + "\x00" + labelReplacer.Replace(lbl)
				if used[s.ID] {
					// Two inputs with the same label: disambiguate with tempN.
					s.ID += "_" + base
				}
				used[s.ID] = true
				c.Sensors = append(c.Sensors, s)
			}
		}
		c.Read = read
		if c.CPU {
			switch name {
			case "coretemp":
				c.socketKey = coretempSocket(d, labels)
				if dev, err := filepath.EvalSymlinks(filepath.Join(d, "device")); err == nil {
					c.orderKey = filepath.Base(dev)
				}
			default:
				c.socketKey, c.orderKey = pciSocket(sysRoot, d)
				if c.orderKey == "" {
					c.orderKey = d
				}
			}
		}
		chips = append(chips, c)
	}

	// Unidentified CPU chips on a single-package machine are socket 0.
	var single *bool
	for i := range chips {
		if chips[i].CPU && chips[i].socketKey < 0 {
			if single == nil {
				v := singlePackage(sysRoot)
				single = &v
			}
			if *single {
				chips[i].socketKey = 0
			}
		}
	}

	// Rank distinct physical socket ids: CPU 1 = lowest id, CPU 2 = next...
	ids := make([]int, 0, 2)
	seen := make(map[int]bool)
	for _, c := range chips {
		if c.CPU && c.socketKey >= 0 && !seen[c.socketKey] {
			seen[c.socketKey] = true
			ids = append(ids, c.socketKey)
		}
	}
	sort.Ints(ids)
	rank := make(map[int]int, len(ids))
	for i, id := range ids {
		rank[id] = i
	}
	for i := range chips {
		if chips[i].CPU && chips[i].socketKey >= 0 {
			chips[i].Socket = rank[chips[i].socketKey]
		}
	}

	// Per-driver index used in sensor IDs. CPU chips are numbered in socket
	// order (identified sockets first, then by device), so coretemp_0_* is
	// always package 0 whatever the hwmonN probe order; other chips keep the
	// hwmonN order. The comparator is a strict weak ordering (name first),
	// which a stable sort needs: comparing only same-name chips would be
	// non-transitive when other chips sit between them.
	order := make([]int, len(chips))
	for i := range order {
		order[i] = i
	}
	sort.SliceStable(order, func(a, b int) bool {
		ca, cb := chips[order[a]], chips[order[b]]
		if ca.Name != cb.Name {
			return ca.Name < cb.Name
		}
		if !ca.CPU {
			return false
		}
		ka, kb := ca.Socket, cb.Socket
		if ka < 0 {
			ka = math.MaxInt32
		}
		if kb < 0 {
			kb = math.MaxInt32
		}
		if ka != kb {
			return ka < kb
		}
		return ca.orderKey < cb.orderKey
	})
	counts := make(map[string]int)
	for _, i := range order {
		chips[i].Index = counts[chips[i].Name]
		counts[chips[i].Name]++
	}
	for i := range chips {
		prefix := fmt.Sprintf("%s_%d_", nameReplacer.Replace(chips[i].Name), chips[i].Index)
		for j := range chips[i].Sensors {
			_, lbl, _ := strings.Cut(chips[i].Sensors[j].ID, "\x00")
			chips[i].Sensors[j].ID = prefix + lbl
		}
	}
	return chips, nil
}

// chipLabel is the {#TEMP.CHIP} shown in Zabbix.
func (c hwmonChip) chipLabel() string {
	if c.CPU && c.Socket >= 0 {
		return fmt.Sprintf("CPU %d", c.Socket+1)
	}
	return fmt.Sprintf("%s #%d", c.Name, c.Index)
}

type hwmonSummary struct {
	CPUMax   *float64
	Sockets  []*float64 // index = socket rank; nil when the socket has no readable sensor
	NVMeMax  *float64
	Temps    map[string]float64
	ReadErrs map[string]error // sensor ID -> read error
}

func summarize(chips []hwmonChip) hwmonSummary {
	s := hwmonSummary{Temps: make(map[string]float64), ReadErrs: make(map[string]error)}
	var cpuMax, nvmeMax int64
	var hasCPU, hasNVMe bool
	sockMax := map[int]int64{}
	maxSock := -1
	for _, c := range chips {
		for _, t := range c.Sensors {
			if t.Err != nil {
				s.ReadErrs[t.ID] = t.Err
				continue
			}
			s.Temps[t.ID] = milliToC(t.Milli)
			if cpuMaxDrivers[c.Name] && (!hasCPU || t.Milli > cpuMax) {
				cpuMax, hasCPU = t.Milli, true
			}
			if c.Name == "nvme" && (!hasNVMe || t.Milli > nvmeMax) {
				nvmeMax, hasNVMe = t.Milli, true
			}
			if c.CPU && c.Socket >= 0 {
				if v, ok := sockMax[c.Socket]; !ok || t.Milli > v {
					sockMax[c.Socket] = t.Milli
				}
				if c.Socket > maxSock {
					maxSock = c.Socket
				}
			}
		}
	}
	if hasCPU {
		v := milliToC(cpuMax)
		s.CPUMax = &v
	}
	if hasNVMe {
		v := milliToC(nvmeMax)
		s.NVMeMax = &v
	}
	if maxSock >= 0 {
		s.Sockets = make([]*float64, maxSock+1)
		for k, m := range sockMax {
			v := milliToC(m)
			s.Sockets[k] = &v
		}
	}
	return s
}

func (s hwmonSummary) socket(i int) *float64 {
	if i >= 0 && i < len(s.Sockets) {
		return s.Sockets[i]
	}
	return nil
}

func discoverTemps(sysRoot string) ([]tempDiscoveryEntry, error) {
	chips, err := scanHwmon(sysRoot, nil)
	if err != nil {
		return nil, err
	}
	list := make([]tempDiscoveryEntry, 0)
	for _, c := range chips {
		for _, t := range c.Sensors {
			if t.Err != nil {
				// Inputs that cannot be read at discovery time (unwired
				// channels, absent probes) would only create unsupported items.
				continue
			}
			list = append(list, tempDiscoveryEntry{ID: t.ID, Chip: c.chipLabel(), Label: t.Label})
		}
	}
	return list, nil
}

func formatC(v float64) string { return strconv.FormatFloat(v, 'f', -1, 64) }

// readCPUSocketTemp returns the hottest sensor of CPU socket rank sock (0-based).
// A missing socket is an error (Zabbix marks the item unsupported) rather than
// a fake 0 or a copy of another socket.
func readCPUSocketTemp(sysRoot string, sock int) (string, error) {
	chips, err := scanHwmon(sysRoot, func(name string) bool { return cpuSocketDrivers[name] })
	if err != nil {
		return "", err
	}
	sum := summarize(chips)
	if v := sum.socket(sock); v != nil {
		return formatC(*v), nil
	}
	nCPU, nSock := 0, len(sum.Sockets)
	var errs []string
	for _, c := range chips {
		if c.CPU {
			nCPU++
			if c.Socket == sock {
				for _, t := range c.Sensors {
					if t.Err != nil {
						errs = append(errs, t.Err.Error())
					}
				}
			}
		}
	}
	switch {
	case nCPU == 0:
		return "", errors.New("no CPU temperature sensor (coretemp, k10temp or zenpower) under /sys/class/hwmon")
	case len(errs) > 0:
		return "", fmt.Errorf("CPU socket %d sensors unreadable: %s", sock+1, strings.Join(errs, "; "))
	case sock >= nSock:
		return "", fmt.Errorf("CPU socket %d not present (%d socket(s) identified)", sock+1, nSock)
	default:
		return "", fmt.Errorf("CPU socket %d could not be identified from hwmon", sock+1)
	}
}

func readTempByID(sysRoot, id string) (string, error) {
	chips, err := scanHwmon(sysRoot, func(name string) bool {
		return strings.HasPrefix(id, nameReplacer.Replace(name)+"_")
	})
	if err != nil {
		return "", err
	}
	for _, c := range chips {
		for _, t := range c.Sensors {
			if t.ID == id {
				if t.Err != nil {
					return "", fmt.Errorf("temperature sensor %q: %w", id, t.Err)
				}
				return formatC(milliToC(t.Milli)), nil
			}
		}
	}
	return "", fmt.Errorf("temperature sensor %q not found", id)
}
