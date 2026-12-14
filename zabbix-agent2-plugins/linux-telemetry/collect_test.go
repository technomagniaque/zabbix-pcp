package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestReadHwmonMaxAbsentOmittedInJSON(t *testing.T) {
	dir := t.TempDir()
	cpu, _, _, nvme, _ := readHwmonAll(dir)
	if cpu != nil || nvme != nil {
		t.Fatalf("expected nil sensors on empty hwmon dir, got cpu=%v nvme=%v", cpu, nvme)
	}
	raw, err := json.Marshal(linuxSlow{
		SystemdFailed: 0,
		SystemdActive: 42,
		HwmonCPUMaxC:  cpu,
		HwmonNVMeMaxC: nvme,
	})
	if err != nil {
		t.Fatalf("json.Marshal failed: %v", err)
	}
	var m map[string]any
	if err := json.Unmarshal(raw, &m); err != nil {
		t.Fatalf("json.Unmarshal failed: %v", err)
	}
	if _, exists := m["hwmon_cpu_max_c"]; exists {
		t.Fatalf("hwmon_cpu_max_c must be omitted when no CPU sensor exists, got %s", string(raw))
	}
	if _, exists := m["hwmon_nvme_max_c"]; exists {
		t.Fatalf("hwmon_nvme_max_c must be omitted when no NVMe sensor exists, got %s", string(raw))
	}
}

func TestReadHwmonMaxPresentValues(t *testing.T) {
	dir := t.TempDir()

	hw0 := filepath.Join(dir, "hwmon0")
	if err := os.MkdirAll(hw0, 0o755); err != nil {
		t.Fatal(err)
	}
	_ = os.WriteFile(filepath.Join(hw0, "name"), []byte("coretemp\n"), 0o644)
	_ = os.WriteFile(filepath.Join(hw0, "temp1_input"), []byte("54250\n"), 0o644)
	_ = os.WriteFile(filepath.Join(hw0, "temp2_input"), []byte("61840\n"), 0o644)

	hw1 := filepath.Join(dir, "hwmon1")
	if err := os.MkdirAll(hw1, 0o755); err != nil {
		t.Fatal(err)
	}
	_ = os.WriteFile(filepath.Join(hw1, "name"), []byte("nvme\n"), 0o644)
	_ = os.WriteFile(filepath.Join(hw1, "temp1_input"), []byte("39760\n"), 0o644)

	cpu, _, _, nvme, _ := readHwmonAll(dir)
	if cpu == nil || *cpu != 61.8 {
		t.Fatalf("expected cpu=61.8, got %v", cpu)
	}
	if nvme == nil || *nvme != 39.8 {
		t.Fatalf("expected nvme=39.8, got %v", nvme)
	}
}
