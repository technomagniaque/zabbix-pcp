package main

import (
	"encoding/json"
	"math"
	"reflect"
	"strings"
	"testing"
	"time"
)

func TestParseMetricToken(t *testing.T) {
	cases := []struct {
		in   string
		want metricReq
	}{
		{"kernel.all.load", metricReq{"kernel.all.load", modeAuto}},
		{"  disk.dev.read:raw ", metricReq{"disk.dev.read", modeRaw}},
		{"network.interface.in.bytes:rate", metricReq{"network.interface.in.bytes", modeRate}},
		{"x:raw:rate", metricReq{"x:raw", modeRate}},
		{"", metricReq{"", modeAuto}},
	}
	for _, c := range cases {
		if got := parseMetricToken(c.in); got != c.want {
			t.Errorf("parseMetricToken(%q) = %+v, want %+v", c.in, got, c.want)
		}
	}
}

func TestIsSafeProfileName(t *testing.T) {
	good := []string{"zfs", "linux-fast", "a_b", "X9"}
	bad := []string{"", "../etc/passwd", "a/b", "a.b", "a b", "a,b", "a:raw", "kernel.all.load", "é", "a\tb", "a\\b"}
	for _, s := range good {
		if !isSafeProfileName(s) {
			t.Errorf("%q should be a safe profile name", s)
		}
	}
	for _, s := range bad {
		if isSafeProfileName(s) {
			t.Errorf("%q must NOT be a safe profile name", s)
		}
	}
}

func TestParseProfile(t *testing.T) {
	src := "# header\n\nkernel.all.load\n  disk.dev.read:raw  # inline comment\n#only comment\n\tnetwork.interface.in.bytes:rate\n   \n:raw\nzfs.\n"
	got, err := parseProfile(strings.NewReader(src))
	if err != nil {
		t.Fatal(err)
	}
	want := []metricReq{
		{"kernel.all.load", modeAuto},
		{"disk.dev.read", modeRaw},
		{"network.interface.in.bytes", modeRate},
		{"zfs.", modeAuto},
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %+v want %+v", got, want)
	}
}

func TestParseProfileEmptyAndLongLine(t *testing.T) {
	got, err := parseProfile(strings.NewReader(""))
	if err != nil || len(got) != 0 {
		t.Fatalf("empty profile: %v %v", got, err)
	}
	_, err = parseProfile(strings.NewReader(strings.Repeat("a", 2<<20)))
	if err == nil {
		t.Fatal("a line over 1 MiB must be an error, not silently truncated")
	}
}

func TestParseSpecListAndDedupe(t *testing.T) {
	got := dedupeRequests(parseSpecList(" a.b , c.d:raw,,a.b:rate, e. "))
	want := []metricReq{{"a.b", modeAuto}, {"c.d", modeRaw}, {"e.", modeAuto}}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("got %+v want %+v", got, want)
	}
	if len(parseSpecList(" , ,")) != 0 {
		t.Fatal("only separators must give an empty list")
	}
}

func TestParseModeString(t *testing.T) {
	for in, want := range map[string]metricMode{"": modeAuto, "auto": modeAuto, " RAW ": modeRaw, "Rate": modeRate} {
		got, err := parseModeString(in)
		if err != nil || got != want {
			t.Errorf("parseModeString(%q) = %v,%v", in, got, err)
		}
	}
	if _, err := parseModeString("fast"); err == nil {
		t.Error("invalid mode must fail")
	}
}

func TestParseGetParams(t *testing.T) {
	m, i, mode, err := parseGetParams([]string{" kernel.all.load ", "1 minute"})
	if err != nil || m != "kernel.all.load" || i != "1 minute" || mode != "auto" {
		t.Fatalf("got %q %q %q %v", m, i, mode, err)
	}
	m, i, mode, err = parseGetParams([]string{"x", "", "rate"})
	if err != nil || m != "x" || i != "" || mode != "rate" {
		t.Fatalf("got %q %q %q %v", m, i, mode, err)
	}
	for _, bad := range [][]string{nil, {}, {" "}, {"a", "b", "c", "d"}, {"a", "b", "nope"}} {
		if _, _, _, err := parseGetParams(bad); err == nil {
			t.Errorf("parseGetParams(%q) should fail", bad)
		}
	}
}

func TestParseFetchParams(t *testing.T) {
	spec, err := parseFetchParams([]string{"a.b", "c.d:raw"})
	if err != nil || spec != "a.b,c.d:raw" {
		t.Fatalf("got %q %v", spec, err)
	}
	if _, err := parseFetchParams(nil); err == nil {
		t.Error("no parameter must fail")
	}
	if _, err := parseFetchParams([]string{"  "}); err == nil {
		t.Error("blank parameter must fail")
	}
}

func TestCleanFloat(t *testing.T) {
	if got := cleanFloat(sumFloat(0.1, 0.2)); got != 0.3 {
		t.Errorf("0.1+0.2 -> %v", got)
	}
	if got := cleanFloat(1.5e-9); got != 1.5e-9 {
		t.Errorf("tiny value flattened: %v", got)
	}
	if got := cleanFloat(0); got != 0 {
		t.Errorf("zero: %v", got)
	}
	if !math.IsNaN(cleanFloat(math.NaN())) || !math.IsInf(cleanFloat(math.Inf(1)), 1) {
		t.Error("NaN/Inf must pass through unchanged")
	}
}

func TestNumericValue(t *testing.T) {
	if v, ok := numericValue(42).(int64); !ok || v != 42 {
		t.Errorf("integer: %#v", numericValue(42))
	}
	if v, ok := numericValue(-7).(int64); !ok || v != -7 {
		t.Errorf("negative integer: %#v", numericValue(-7))
	}
	if v, ok := numericValue(0.25).(float64); !ok || v != 0.25 {
		t.Errorf("float: %#v", numericValue(0.25))
	}
	if _, ok := numericValue(1e16).(float64); !ok {
		t.Error("beyond 9e15 must stay float64 (no int64 overflow games)")
	}
}

func TestRateValue(t *testing.T) {
	prev := samplePoint{ts: 100, val: 1000}
	if got := rateValue(prev, true, 102, 1500); got != 250 {
		t.Errorf("rate = %v, want 250", got)
	}
	if got := rateValue(samplePoint{}, false, 102, 1500); got != 0 {
		t.Errorf("no baseline = %v, want 0", got)
	}
	if got := rateValue(prev, true, 100, 1500); got != 0 {
		t.Errorf("dt=0 = %v, want 0", got)
	}
	if got := rateValue(prev, true, 99, 1500); got != 0 {
		t.Errorf("dt<0 = %v, want 0", got)
	}
	if got := rateValue(prev, true, 102, 10); got != 0 {
		t.Errorf("counter reset = %v, want 0", got)
	}
}

func TestPruneSamples(t *testing.T) {
	m := map[string]samplePoint{
		"old":   {ts: 10, val: 1},
		"fresh": {ts: 995, val: 1},
		"edge":  {ts: 100, val: 1},
	}
	if n := pruneSamples(m, 1000, 900); n != 1 {
		t.Fatalf("pruned %d, want 1", n)
	}
	if _, ok := m["old"]; ok {
		t.Error("old not pruned")
	}
	if _, ok := m["fresh"]; !ok {
		t.Error("fresh wrongly pruned")
	}
	if _, ok := m["edge"]; !ok {
		t.Error("exactly maxAge must be kept")
	}
}

func TestFormatScalar(t *testing.T) {
	cases := []struct {
		in   interface{}
		want string
	}{
		{"abc", "abc"},
		{int64(-12), "-12"},
		{float64(1000000), "1000000"},
		{0.000001, "0.000001"},
		{1.5, "1.5"},
		{[]int{1, 2}, "[1,2]"},
	}
	for _, c := range cases {
		if got := formatScalar(c.in); got != c.want {
			t.Errorf("formatScalar(%#v) = %q, want %q", c.in, got, c.want)
		}
	}
}

func TestElapsedMs(t *testing.T) {
	if got := elapsedMs(1234 * time.Microsecond); got != 1.23 {
		t.Errorf("got %v", got)
	}
}

func TestMarshalFetchResponse(t *testing.T) {
	ok := marshalFetchResponse(FetchResponse{PMCDok: 1, Timestamp: 1.5, Metrics: map[string]interface{}{
		"a": int64(1), "b": map[string]interface{}{"x": 2.5},
	}})
	var back FetchResponse
	if err := json.Unmarshal([]byte(ok), &back); err != nil || back.PMCDok != 1 {
		t.Fatalf("round trip failed: %v / %s", err, ok)
	}
	// NaN cannot be encoded by encoding/json: must fall back to a valid error object.
	bad := marshalFetchResponse(FetchResponse{PMCDok: 1, Metrics: map[string]interface{}{"a": math.NaN()}})
	if err := json.Unmarshal([]byte(bad), &back); err != nil {
		t.Fatalf("fallback not valid JSON: %v / %q", err, bad)
	}
	if back.PMCDok != 0 || back.PMCDError == "" {
		t.Errorf("fallback must report pmcd_ok=0 and an error: %s", bad)
	}
}

func TestFetchResponseJSONKeys(t *testing.T) {
	b, _ := json.Marshal(FetchResponse{Metrics: map[string]interface{}{}})
	for _, k := range []string{`"pmcd_ok"`, `"pmcd_error"`, `"fetch_ms"`, `"timestamp"`, `"metrics"`} {
		if !strings.Contains(string(b), k) {
			t.Errorf("missing key %s in %s (templates depend on it)", k, b)
		}
	}
}

func TestDiscoveryJSONKeys(t *testing.T) {
	b, _ := json.Marshal([]DiscoveryInst{{Inst: "sda", InstID: 3, Metric: "disk.dev.read"}})
	want := `[{"{#PCP.INST}":"sda","{#PCP.INST_ID}":3,"{#PCP.METRIC}":"disk.dev.read"}]`
	if string(b) != want {
		t.Errorf("got %s", b)
	}
	b, _ = json.Marshal([]DiscoveryMetric{{Metric: "m", InDom: "60.1", Sem: "counter"}})
	if want := `[{"{#PCP.METRIC}":"m","{#PCP.INDOM}":"60.1","{#PCP.SEM}":"counter"}]`; string(b) != want {
		t.Errorf("got %s", b)
	}
	b, _ = json.Marshal([]DiscoveryPMDA{{Name: "linux", Status: 0}})
	if want := `[{"{#PMDA.NAME}":"linux","{#PMDA.STATUS}":0}]`; string(b) != want {
		t.Errorf("got %s", b)
	}
}

func TestRequestTimeoutEnv(t *testing.T) {
	e := requestTimeoutEnv(7)
	if e["PMCD_CONNECT_TIMEOUT"] != "7" || e["PMCD_REQUEST_TIMEOUT"] != "7" {
		t.Errorf("got %v", e)
	}
	if e := requestTimeoutEnv(0); e["PMCD_REQUEST_TIMEOUT"] != "5" {
		t.Errorf("invalid timeout must fall back to default: %v", e)
	}
}

func TestSplitTestCmd(t *testing.T) {
	k, a, has := splitTestCmd("get:kernel.all.load,1 minute,raw")
	if k != "get" || a != "kernel.all.load,1 minute,raw" || !has {
		t.Errorf("got %q %q %v", k, a, has)
	}
	k, a, has = splitTestCmd("pmdas")
	if k != "pmdas" || a != "" || has {
		t.Errorf("got %q %q %v", k, a, has)
	}
}

// sumFloat forces a run-time addition (0.1 + 0.2 alone is an exact constant).
func sumFloat(a, b float64) float64 { return a + b }
