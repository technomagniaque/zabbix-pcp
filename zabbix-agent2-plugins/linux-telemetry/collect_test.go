package main

import (
	"encoding/json"
	"testing"
)

func TestReadHwmonMaxAbsentOmittedInJSON(t *testing.T) {
	root := t.TempDir()
	chips, err := scanHwmon(root, nil)
	if err != nil {
		t.Fatal(err)
	}
	sum := summarize(chips)
	if sum.CPUMax != nil || sum.NVMeMax != nil {
		t.Fatalf("expected nil sensors on empty hwmon dir, got cpu=%v nvme=%v", sum.CPUMax, sum.NVMeMax)
	}
	raw, err := json.Marshal(linuxSlow{
		SystemdFailed: 0,
		SystemdActive: 42,
		HwmonCPUMaxC:  sum.CPUMax,
		HwmonNVMeMaxC: sum.NVMeMax,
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
	root := t.TempDir()
	addChip(t, root, "hwmon0", "coretemp", map[string]string{"temp1": "54250", "temp2": "61840"}, nil, "")
	addChip(t, root, "hwmon1", "nvme", map[string]string{"temp1": "39760"}, nil, "")

	chips, err := scanHwmon(root, nil)
	if err != nil {
		t.Fatal(err)
	}
	sum := summarize(chips)
	if sum.CPUMax == nil || *sum.CPUMax != 61.8 {
		t.Fatalf("expected cpu=61.8, got %v", sum.CPUMax)
	}
	if sum.NVMeMax == nil || *sum.NVMeMax != 39.8 {
		t.Fatalf("expected nvme=39.8, got %v", sum.NVMeMax)
	}
}
