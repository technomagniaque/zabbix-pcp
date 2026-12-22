// Pure-Go helpers of the PCP plugin: no libpcp, no CGo.
// Everything here is unit-tested without pmcd (see pure_test.go).
//
// SPDX-License-Identifier: MIT
package main

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"strconv"
	"strings"
	"time"
)

type metricMode int

const (
	modeAuto metricMode = iota
	modeRaw
	modeRate
)

type metricReq struct {
	Name string
	Mode metricMode
}

type samplePoint struct {
	ts  float64
	val float64
}

// FetchResponse is the JSON payload returned by pcp.fetch[...].
type FetchResponse struct {
	PMCDok    int                    `json:"pmcd_ok"`
	PMCDError string                 `json:"pmcd_error"`
	FetchMs   float64                `json:"fetch_ms"`
	Timestamp float64                `json:"timestamp"`
	Metrics   map[string]interface{} `json:"metrics"`
}

// DiscoveryInst is an LLD item for pcp.discovery[<metric>].
type DiscoveryInst struct {
	Inst   string `json:"{#PCP.INST}"`
	InstID int    `json:"{#PCP.INST_ID}"`
	Metric string `json:"{#PCP.METRIC}"`
}

// DiscoveryMetric is an LLD item for pcp.discovery[<prefix>.].
type DiscoveryMetric struct {
	Metric string `json:"{#PCP.METRIC}"`
	InDom  string `json:"{#PCP.INDOM}"`
	Sem    string `json:"{#PCP.SEM}"`
}

// DiscoveryPMDA is an LLD item for pcp.pmda.list.
type DiscoveryPMDA struct {
	Name   string `json:"{#PMDA.NAME}"`
	Status int    `json:"{#PMDA.STATUS}"`
}

const (
	defaultHost        = "local:"
	defaultProfilesDir = "/etc/zabbix/pcp-profiles"
	defaultTimeoutSec  = 5
)

// parseMetricToken splits "name[:raw|:rate]" into a metricReq.
func parseMetricToken(tok string) metricReq {
	tok = strings.TrimSpace(tok)
	mode := modeAuto
	if strings.HasSuffix(tok, ":raw") {
		mode = modeRaw
		tok = strings.TrimSuffix(tok, ":raw")
	} else if strings.HasSuffix(tok, ":rate") {
		mode = modeRate
		tok = strings.TrimSuffix(tok, ":rate")
	}
	return metricReq{Name: strings.TrimSpace(tok), Mode: mode}
}

// isSafeProfileName accepts only [A-Za-z0-9_-]+ so a profile name can never
// escape ProfilesDir (no '/', '.', ':', ',', spaces).
func isSafeProfileName(spec string) bool {
	if spec == "" {
		return false
	}
	for _, r := range spec {
		if !((r >= 'a' && r <= 'z') || (r >= 'A' && r <= 'Z') ||
			(r >= '0' && r <= '9') || r == '-' || r == '_') {
			return false
		}
	}
	return true
}

// parseProfile reads a *.metrics profile: one metric per line, '#' starts a
// comment, optional ":raw"/":rate" suffix. A very long line is an error
// (bufio.ErrTooLong is reported, never silently truncated).
func parseProfile(r io.Reader) ([]metricReq, error) {
	var reqs []metricReq
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 0, 4096), 1<<20)
	for sc.Scan() {
		line := sc.Text()
		if idx := strings.IndexByte(line, '#'); idx >= 0 {
			line = line[:idx]
		}
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		req := parseMetricToken(line)
		if req.Name == "" {
			continue
		}
		reqs = append(reqs, req)
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	return reqs, nil
}

// parseSpecList parses an inline "m1,m2:raw,prefix." list (not a profile name).
func parseSpecList(spec string) []metricReq {
	var out []metricReq
	for _, part := range strings.Split(spec, ",") {
		part = strings.TrimSpace(part)
		if part == "" {
			continue
		}
		if r := parseMetricToken(part); r.Name != "" {
			out = append(out, r)
		}
	}
	return out
}

// dedupeRequests removes duplicate metric names (first occurrence wins).
func dedupeRequests(in []metricReq) []metricReq {
	seen := make(map[string]bool, len(in))
	out := make([]metricReq, 0, len(in))
	for _, r := range in {
		if seen[r.Name] {
			continue
		}
		seen[r.Name] = true
		out = append(out, r)
	}
	return out
}

// parseModeString converts the third pcp.get parameter.
func parseModeString(s string) (metricMode, error) {
	switch strings.ToLower(strings.TrimSpace(s)) {
	case "", "auto":
		return modeAuto, nil
	case "raw":
		return modeRaw, nil
	case "rate":
		return modeRate, nil
	default:
		return modeAuto, fmt.Errorf("invalid mode %q (expected auto|raw|rate)", s)
	}
}

// parseGetParams validates the parameters of pcp.get[metric[,instance[,mode]]].
func parseGetParams(params []string) (metric, inst, mode string, err error) {
	if len(params) < 1 || strings.TrimSpace(params[0]) == "" {
		return "", "", "", errors.New("missing metric name parameter")
	}
	if len(params) > 3 {
		return "", "", "", errors.New("too many parameters (expected metric[,instance[,mode]])")
	}
	metric = strings.TrimSpace(params[0])
	mode = "auto"
	if len(params) >= 2 {
		inst = strings.TrimSpace(params[1])
	}
	if len(params) >= 3 && strings.TrimSpace(params[2]) != "" {
		mode = strings.TrimSpace(params[2])
	}
	if _, merr := parseModeString(mode); merr != nil {
		return "", "", "", merr
	}
	return metric, inst, mode, nil
}

// parseFetchParams validates the parameters of pcp.fetch[...] and returns the spec.
func parseFetchParams(params []string) (string, error) {
	if len(params) < 1 || strings.TrimSpace(params[0]) == "" {
		return "", errors.New("missing parameter: expected profile name or comma-separated metric list")
	}
	return strings.Join(params, ","), nil
}

// cleanFloat removes binary noise (0.30000000000000004) by rounding to 12
// significant digits, without flattening very small values to 0.
func cleanFloat(v float64) float64 {
	if v == 0 || math.IsNaN(v) || math.IsInf(v, 0) {
		return v
	}
	digits, bits := 12, 64
	if v != math.Trunc(v) && float64(float32(v)) == v {
		// PM_TYPE_FLOAT widened to double: 4.86, not 4.86000013351
		digits, bits = -1, 32
	}
	r, err := strconv.ParseFloat(strconv.FormatFloat(v, 'g', digits, bits), 64)
	if err != nil {
		return v
	}
	return r
}

// numericValue turns a float read from PCP into the JSON value: exact
// integers stay int64, others are cleaned floats.
func numericValue(v float64) interface{} {
	if v == math.Trunc(v) && math.Abs(v) < 9e15 {
		return int64(v)
	}
	return cleanFloat(v)
}

// rateValue computes a per-second rate from the previous sample. A missing
// baseline, a non-positive interval or a counter reset yields 0.
func rateValue(prev samplePoint, hasPrev bool, ts, v float64) float64 {
	if !hasPrev {
		return 0
	}
	dt := ts - prev.ts
	if dt <= 0 || v < prev.val {
		return 0
	}
	return cleanFloat((v - prev.val) / dt)
}

// pruneSamples drops baselines not refreshed for maxAge seconds (instances
// that disappeared: processes, containers, disks) so the map cannot grow forever.
func pruneSamples(m map[string]samplePoint, now, maxAge float64) int {
	n := 0
	for k, s := range m {
		if now-s.ts > maxAge {
			delete(m, k)
			n++
		}
	}
	return n
}

// formatScalar renders a value for pcp.get; floats never use an exponent
// (Zabbix unsigned numeric items reject "1e+06").
func formatScalar(v interface{}) string {
	switch x := v.(type) {
	case string:
		return x
	case int64:
		return strconv.FormatInt(x, 10)
	case float64:
		return strconv.FormatFloat(x, 'f', -1, 64)
	default:
		b, _ := json.Marshal(x)
		return string(b)
	}
}

// elapsedMs returns d in milliseconds with 2 decimals.
func elapsedMs(d time.Duration) float64 {
	return math.Round(float64(d.Microseconds())/10.0) / 100.0
}

// marshalFetchResponse never returns an empty string: if encoding fails, a
// valid JSON error object is produced instead.
func marshalFetchResponse(resp FetchResponse) string {
	b, err := json.Marshal(resp)
	if err != nil {
		fb, _ := json.Marshal(FetchResponse{
			PMCDok:    0,
			PMCDError: "json encoding failed: " + err.Error(),
			Metrics:   map[string]interface{}{},
		})
		return string(fb)
	}
	return string(b)
}

// requestTimeoutEnv returns the libpcp environment variables that bound the
// time spent in pmNewContext (connect) and in each request to pmcd.
func requestTimeoutEnv(sec int) map[string]string {
	if sec < 1 {
		sec = defaultTimeoutSec
	}
	s := strconv.Itoa(sec)
	return map[string]string{
		"PMCD_CONNECT_TIMEOUT": s,
		"PMCD_REQUEST_TIMEOUT": s,
	}
}

// splitTestCmd splits the --test argument "kind[:arg]".
func splitTestCmd(cmd string) (kind, arg string, hasArg bool) {
	return strings.Cut(cmd, ":")
}
