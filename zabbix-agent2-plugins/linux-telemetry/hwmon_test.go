// Tests for hwmon.go on a fake sysfs tree. Not compiled in the session that
// wrote them (no Go toolchain): to be validated in the Docker build queue.
//
// SPDX-License-Identifier: MIT
package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func writeFile(t *testing.T, path, content string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(content+"\n"), 0o644); err != nil {
		t.Fatal(err)
	}
}

// addChip creates <root>/class/hwmon/<dir> with name, tempN_input and
// optional tempN_label. If device != "", device is a symlink to
// <root>/devices/<device> (e.g. "platform/coretemp.1").
func addChip(t *testing.T, root, dir, name string, inputs, labels map[string]string, device string) string {
	t.Helper()
	d := filepath.Join(root, "class", "hwmon", dir)
	writeFile(t, filepath.Join(d, "name"), name)
	for k, v := range inputs {
		writeFile(t, filepath.Join(d, k+"_input"), v)
	}
	for k, v := range labels {
		writeFile(t, filepath.Join(d, k+"_label"), v)
	}
	if device != "" {
		target := filepath.Join(root, "devices", device)
		if err := os.MkdirAll(target, 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.Symlink(target, filepath.Join(d, "device")); err != nil {
			t.Fatal(err)
		}
	}
	return d
}

func TestCPUTempAbsentIsError(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "nvme", map[string]string{"temp1": "40000"}, nil, "")
	for _, mode := range []string{"cpu1_temp", "cpu2_temp"} {
		if v, err := readSingleTempAt(root, mode, ""); err == nil {
			t.Fatalf("%s: expected error without CPU sensor, got %q", mode, v)
		}
	}
}

func TestSingleSocketCPU2IsErrorNotCopy(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "coretemp", map[string]string{"temp1": "55000", "temp2": "50000"},
		map[string]string{"temp1": "Package id 0", "temp2": "Core 0"}, "platform/coretemp.0")
	v, err := readSingleTempAt(root, "cpu1_temp", "")
	if err != nil || v != "55" {
		t.Fatalf("cpu1_temp = %q, %v; want 55", v, err)
	}
	if v, err := readSingleTempAt(root, "cpu2_temp", ""); err == nil {
		t.Fatalf("cpu2_temp must fail on a single socket, got %q", v)
	}
	chips, _ := scanHwmon(root, nil)
	if got := summarize(chips).socket(1); got != nil {
		t.Fatalf("socket(1) must be nil, got %v", *got)
	}
}

func TestAcpitzIsNotASocketButCountsInCPUMax(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "acpitz", map[string]string{"temp1": "90000"}, nil, "")
	addChip(t, root, "hwmon1", "coretemp", map[string]string{"temp1": "55000"},
		map[string]string{"temp1": "Package id 0"}, "platform/coretemp.0")
	chips, _ := scanHwmon(root, nil)
	sum := summarize(chips)
	if sum.CPUMax == nil || *sum.CPUMax != 90 {
		t.Fatalf("hwmon_cpu_max_c must include acpitz (90), got %v", sum.CPUMax)
	}
	if got := sum.socket(0); got == nil || *got != 55 {
		t.Fatalf("CPU 1 must be coretemp (55), not acpitz; got %v", got)
	}
	if sum.socket(1) != nil {
		t.Fatal("acpitz must not create a second socket")
	}
}

func TestSocketOrderFollowsPackageIDNotHwmonN(t *testing.T) {
	root := t.TempDir()
	// hwmon0 is package 1 (hot), hwmon1 is package 0: probe order is reversed.
	addChip(t, root, "hwmon0", "coretemp", map[string]string{"temp1": "70000"},
		map[string]string{"temp1": "Package id 1"}, "platform/coretemp.1")
	addChip(t, root, "hwmon1", "coretemp", map[string]string{"temp1": "40000"},
		map[string]string{"temp1": "Package id 0"}, "platform/coretemp.0")
	if v, err := readSingleTempAt(root, "cpu1_temp", ""); err != nil || v != "40" {
		t.Fatalf("cpu1_temp = %q, %v; want 40 (package 0)", v, err)
	}
	if v, err := readSingleTempAt(root, "cpu2_temp", ""); err != nil || v != "70" {
		t.Fatalf("cpu2_temp = %q, %v; want 70 (package 1)", v, err)
	}
	// IDs follow the socket: coretemp_0_* is package 0.
	if v, err := readTempByID(root, "coretemp_0_Package_id_0"); err != nil || v != "40" {
		t.Fatalf("coretemp_0_Package_id_0 = %q, %v; want 40", v, err)
	}
}

func TestSocketFromDeviceNameWithoutLabels(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "coretemp", map[string]string{"temp1": "70000"}, nil, "platform/coretemp.1")
	addChip(t, root, "hwmon1", "coretemp", map[string]string{"temp1": "40000"}, nil, "platform/coretemp.0")
	if v, err := readSingleTempAt(root, "cpu1_temp", ""); err != nil || v != "40" {
		t.Fatalf("cpu1_temp = %q, %v; want 40", v, err)
	}
}

func TestIndexingStableWithInterleavedChips(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "coretemp", map[string]string{"temp1": "70000"},
		map[string]string{"temp1": "Package id 1"}, "platform/coretemp.1")
	addChip(t, root, "hwmon1", "nvme", map[string]string{"temp1": "30000"}, nil, "")
	addChip(t, root, "hwmon2", "coretemp", map[string]string{"temp1": "40000"},
		map[string]string{"temp1": "Package id 0"}, "platform/coretemp.0")
	chips, _ := scanHwmon(root, nil)
	for _, c := range chips {
		if c.Name == "coretemp" && c.Socket == 0 && c.Index != 0 {
			t.Fatalf("socket 0 coretemp must have index 0, got %d", c.Index)
		}
		if c.Name == "coretemp" && c.Socket == 1 && c.Index != 1 {
			t.Fatalf("socket 1 coretemp must have index 1, got %d", c.Index)
		}
	}
}

func TestHwmonNumericOrder(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon10", "nvme", map[string]string{"temp1": "30000"}, nil, "")
	addChip(t, root, "hwmon2", "nvme", map[string]string{"temp1": "31000"}, nil, "")
	chips, _ := scanHwmon(root, nil)
	if len(chips) != 2 || filepath.Base(chips[0].Dir) != "hwmon2" || chips[0].Index != 0 {
		t.Fatalf("hwmon2 must come before hwmon10 with index 0: %+v", chips)
	}
}

func TestUnreadableSensorErrorAndSkippedInDiscovery(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "nct6775", map[string]string{"temp1": "35000", "temp2": "garbage"}, nil, "")
	list, err := discoverTemps(root)
	if err != nil || len(list) != 1 {
		t.Fatalf("discovery must list only the readable sensor: %v %v", list, err)
	}
	if _, err := readTempByID(root, "nct6775_0_temp2"); err == nil {
		t.Fatal("unreadable sensor must give an error")
	}
	if v, err := readTempByID(root, "nct6775_0_temp1"); err != nil || v != "35" {
		t.Fatalf("temp1 = %q, %v", v, err)
	}
	if _, err := readTempByID(root, "nct6775_0_absent"); err == nil {
		t.Fatal("absent sensor must give an error")
	}
}

func TestSensorIDSanitizedAndDuplicateLabels(t *testing.T) {
	root := t.TempDir()
	addChip(t, root, "hwmon0", "chip", map[string]string{"temp1": "20000", "temp2": "21000"},
		map[string]string{"temp1": "a b/c:d,e[f]'g", "temp2": "a b/c:d,e[f]'g"}, "")
	list, _ := discoverTemps(root)
	if len(list) != 2 || list[0].ID == list[1].ID {
		t.Fatalf("IDs must be unique: %+v", list)
	}
	for _, e := range list {
		if strings.ContainsAny(e.ID, " /:,[]'\"\\") {
			t.Fatalf("unsafe character in ID %q", e.ID)
		}
	}
}

func TestChipNameFallbackDeviceName(t *testing.T) {
	root := t.TempDir()
	d := filepath.Join(root, "class", "hwmon", "hwmon0")
	writeFile(t, filepath.Join(d, "device", "name"), "legacy")
	writeFile(t, filepath.Join(d, "temp1_input"), "25000")
	chips, _ := scanHwmon(root, nil)
	if len(chips) != 1 || chips[0].Name != "legacy" {
		t.Fatalf("expected chip from device/name: %+v", chips)
	}
}

func TestK10tempSocketFromNUMA(t *testing.T) {
	root := t.TempDir()
	// two k10temp chips on two NUMA nodes, each node mapped to its package
	for n, pkg := range map[string]string{"0": "0", "1": "1"} {
		writeFile(t, filepath.Join(root, "devices", "system", "node", "node"+n, "cpulist"), n+"0-"+n+"3")
		writeFile(t, filepath.Join(root, "devices", "system", "cpu", "cpu"+n+"0", "topology", "physical_package_id"), pkg)
	}
	d0 := addChip(t, root, "hwmon0", "k10temp", map[string]string{"temp1": "60000"}, nil, "pci0000:00/0000:00:18.3")
	d1 := addChip(t, root, "hwmon1", "k10temp", map[string]string{"temp1": "45000"}, nil, "pci0000:80/0000:80:18.3")
	writeFile(t, filepath.Join(d0, "device", "numa_node"), "1") // hwmon0 is on node 1 (package 1)
	writeFile(t, filepath.Join(d1, "device", "numa_node"), "0")
	if v, err := readSingleTempAt(root, "cpu1_temp", ""); err != nil || v != "45" {
		t.Fatalf("cpu1_temp = %q, %v; want 45 (node 0)", v, err)
	}
	if v, err := readSingleTempAt(root, "cpu2_temp", ""); err != nil || v != "60" {
		t.Fatalf("cpu2_temp = %q, %v; want 60 (node 1)", v, err)
	}
}
