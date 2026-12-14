// Generic persistent libpcp (CGo) client for Zabbix Agent 2.
// Works with ANY PCP PMDA (present and future) and ANY derived metric
// without recompiling the plugin.
//
// SPDX-License-Identifier: MIT
package main

/*
#cgo LDFLAGS: -lpcp
#include <stdlib.h>
#include <string.h>
#include <pcp/pmapi.h>

// Helper to avoid Go slice/pointer arithmetic across C arrays.
static pmID pmid_at(pmID *arr, int i) { return arr[i]; }
static void pmid_set(pmID *arr, int i, pmID v) { arr[i] = v; }
static pmDesc desc_at(pmDesc *arr, int i) { return arr[i]; }
// PCP 6 (Debian 13) : résultat à la nanoseconde = pmHighResResult / pmFetchHighRes.
// PCP 7 (PMAPI_VERSION_4, Arch/CachyOS) : pmResult porte lui-même un struct timespec ; les *HighRes* ont disparu.
#ifdef PMAPI_VERSION_4
typedef pmResult apl_result_t;
static int apl_fetch(int n, pmID *ids, apl_result_t **r) { return pmFetch(n, ids, r); }
static void apl_free(apl_result_t *r) { pmFreeResult(r); }
#else
typedef pmHighResResult apl_result_t;
static int apl_fetch(int n, pmID *ids, apl_result_t **r) { return pmFetchHighRes(n, ids, r); }
static void apl_free(apl_result_t *r) { pmFreeHighResResult(r); }
#endif
static pmValueSet* vset_at(apl_result_t *res, int i) { return res->vset[i]; }
static pmValue* vlist_at(pmValueSet *vs, int i) { return &vs->vlist[i]; }
static int inst_at(int *arr, int i) { return arr[i]; }
static char* str_at(char **arr, int i) { return arr[i]; }

typedef struct {
    char **items;
    int count;
    int cap;
} str_list_t;

static void traverse_cb(const char *name, void *closure) {
    str_list_t *list = (str_list_t *)closure;
    if (list->count >= list->cap) {
        int ncap = list->cap == 0 ? 64 : list->cap * 2;
        char **nitems = (char **)realloc(list->items, (size_t)ncap * sizeof(char *));
        if (!nitems) return;
        list->items = nitems;
        list->cap = ncap;
    }
    list->items[list->count++] = strdup(name);
}

static int pcp_traverse(const char *prefix, str_list_t *out) {
    memset(out, 0, sizeof(*out));
    return pmTraversePMNS_r(prefix, traverse_cb, out);
}

static void str_list_free(str_list_t *list) {
    for (int i = 0; i < list->count; i++) {
        free(list->items[i]);
    }
    free(list->items);
    list->items = NULL;
    list->count = 0;
    list->cap = 0;
}

static int pcp_extract_atom(int valfmt, const pmValue *val, int mtype,
                            double *out_num, char **out_str, int *is_str) {
    pmAtomValue atom;
    int sts;
    *is_str = 0;
    *out_str = NULL;
    *out_num = 0;

    if (mtype == PM_TYPE_STRING) {
        sts = pmExtractValue(valfmt, val, mtype, &atom, PM_TYPE_STRING);
        if (sts < 0) return sts;
        *is_str = 1;
        *out_str = atom.cp; // caller must free()
        return 0;
    }
    sts = pmExtractValue(valfmt, val, mtype, &atom, PM_TYPE_DOUBLE);
    if (sts < 0) return sts;
    *out_num = atom.d;
    return 0;
}
*/
import "C"

import (
	"bufio"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"
	"unsafe"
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

type resolvedMetric struct {
	Name   string
	Mode   metricMode
	PMID   C.pmID
	Desc   C.pmDesc
	HasVal bool
}

type samplePoint struct {
	ts  float64
	val float64
}

type indomCacheEntry struct {
	names     map[int]string
	fetchedAt time.Time
}

type profileCacheEntry struct {
	path  string
	mtime time.Time
	reqs  []metricReq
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

type pcpClient struct {
	mu          sync.Mutex
	hostspec    string
	derivedPath string
	profilesDir string

	derivedLoaded bool
	ctx           C.int
	connected     bool

	// Previous counter samples keyed by "metric\x00inst"
	prevSamples map[string]samplePoint
	// Instance domain name cache (TTL 15s, invalidated on reconnect / unknown inst)
	indomCache map[C.pmInDom]indomCacheEntry
	// Profile file cache (auto-reloaded on mtime change)
	profileCache map[string]profileCacheEntry
	// Warmup tracking per spec/profile key (for derived delta() & counters on first call)
	warmed map[string]bool
}

func newPCPClient(hostspec, derivedPath, profilesDir string) *pcpClient {
	if hostspec == "" {
		hostspec = "local:"
	}
	// libpcp already loads /etc/pcp/derived automatically at context init;
	// only call pmLoadDerivedConfig when a custom extra path is provided.
	if derivedPath == "/etc/pcp/derived" {
		derivedPath = ""
	}
	if profilesDir == "" {
		profilesDir = "/etc/zabbix/pcp-profiles"
	}
	return &pcpClient{
		hostspec:     hostspec,
		derivedPath:  derivedPath,
		profilesDir:  profilesDir,
		ctx:          -1,
		prevSamples:  make(map[string]samplePoint),
		indomCache:   make(map[C.pmInDom]indomCacheEntry),
		profileCache: make(map[string]profileCacheEntry),
		warmed:       make(map[string]bool),
	}
}

func pmErrStr(code C.int) string {
	var buf [256]C.char
	C.pmErrStr_r(code, &buf[0], C.int(len(buf)))
	return C.GoString(&buf[0])
}

func (c *pcpClient) disconnectLocked() {
	if c.connected && c.ctx >= 0 {
		C.pmDestroyContext(c.ctx)
	}
	c.ctx = -1
	c.connected = false
	c.indomCache = make(map[C.pmInDom]indomCacheEntry)
	c.prevSamples = make(map[string]samplePoint)
	c.warmed = make(map[string]bool)
}

func (c *pcpClient) ensureConnectedLocked() error {
	if !c.derivedLoaded && c.derivedPath != "" {
		if _, err := os.Stat(c.derivedPath); err == nil {
			cPath := C.CString(c.derivedPath)
			C.pmLoadDerivedConfig(cPath)
			C.free(unsafe.Pointer(cPath))
		}
		c.derivedLoaded = true
	}

	if c.connected && c.ctx >= 0 {
		if sts := C.pmUseContext(c.ctx); sts >= 0 {
			return nil
		}
		c.disconnectLocked()
	}

	cHost := C.CString(c.hostspec)
	defer C.free(unsafe.Pointer(cHost))

	ctx := C.pmNewContext(C.PM_CONTEXT_HOST, cHost)
	if ctx < 0 {
		return fmt.Errorf("pmNewContext(%s): %s", c.hostspec, pmErrStr(ctx))
	}
	c.ctx = ctx
	c.connected = true
	return nil
}

func isFatalPMCDError(sts C.int) bool {
	switch sts {
	case C.PM_ERR_IPC, C.PM_ERR_TIMEOUT, C.PM_ERR_NOCONTEXT, C.PM_ERR_NOTCONN,
		C.PM_ERR_EOF:
		return true
	default:
		return false
	}
}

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

func isSafeProfileName(spec string) bool {
	if spec == "" || strings.ContainsAny(spec, ",./:\\ \t") {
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

func (c *pcpClient) loadProfileLocked(name string) ([]metricReq, error) {
	path := filepath.Join(c.profilesDir, name+".metrics")
	st, err := os.Stat(path)
	if err != nil {
		return nil, fmt.Errorf("profile %q not found (%s): %w", name, path, err)
	}
	if ent, ok := c.profileCache[name]; ok && ent.mtime.Equal(st.ModTime()) {
		return ent.reqs, nil
	}

	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()

	var reqs []metricReq
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if idx := strings.IndexByte(line, '#'); idx >= 0 {
			line = strings.TrimSpace(line[:idx])
		}
		if line == "" {
			continue
		}
		reqs = append(reqs, parseMetricToken(line))
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	c.profileCache[name] = profileCacheEntry{path: path, mtime: st.ModTime(), reqs: reqs}
	// Reset warmup when a profile changes on disk
	delete(c.warmed, "profile:"+name)
	return reqs, nil
}

func (c *pcpClient) traversePrefixLocked(prefix string) ([]string, error) {
	trimmed := strings.TrimSuffix(prefix, ".")
	cPref := C.CString(trimmed)
	defer C.free(unsafe.Pointer(cPref))

	var list C.str_list_t
	sts := C.pcp_traverse(cPref, &list)
	defer C.str_list_free(&list)
	if sts < 0 {
		return nil, fmt.Errorf("pmTraversePMNS(%s): %s", trimmed, pmErrStr(sts))
	}
	out := make([]string, 0, int(list.count))
	for i := 0; i < int(list.count); i++ {
		out = append(out, C.GoString(C.str_at(list.items, C.int(i))))
	}
	sort.Strings(out)
	return out, nil
}

func (c *pcpClient) expandRequestsLocked(spec string) ([]metricReq, error) {
	spec = strings.TrimSpace(spec)
	if spec == "" {
		return nil, errors.New("empty metric specification")
	}

	var rawReqs []metricReq
	if isSafeProfileName(spec) {
		var err error
		rawReqs, err = c.loadProfileLocked(spec)
		if err != nil {
			return nil, err
		}
	} else {
		for _, part := range strings.Split(spec, ",") {
			part = strings.TrimSpace(part)
			if part == "" {
				continue
			}
			rawReqs = append(rawReqs, parseMetricToken(part))
		}
	}

	seen := make(map[string]bool, len(rawReqs))
	var expanded []metricReq
	for _, r := range rawReqs {
		if strings.HasSuffix(r.Name, ".") {
			names, err := c.traversePrefixLocked(r.Name)
			if err != nil {
				// Prefix might belong to an optional PMDA not installed on this host
				continue
			}
			for _, nm := range names {
				if !seen[nm] {
					seen[nm] = true
					expanded = append(expanded, metricReq{Name: nm, Mode: r.Mode})
				}
			}
		} else {
			if !seen[r.Name] {
				seen[r.Name] = true
				expanded = append(expanded, r)
			}
		}
	}
	return expanded, nil
}

func (c *pcpClient) lookupInDomLocked(indom C.pmInDom, forceRefresh bool) map[int]string {
	if !forceRefresh {
		if ent, ok := c.indomCache[indom]; ok && time.Since(ent.fetchedAt) < 15*time.Second {
			return ent.names
		}
	}

	var insts *C.int
	var names **C.char
	n := C.pmGetInDom(indom, &insts, &names)
	res := make(map[int]string)
	if n > 0 {
		for i := 0; i < int(n); i++ {
			id := int(C.inst_at(insts, C.int(i)))
			nm := C.GoString(C.str_at(names, C.int(i)))
			res[id] = nm
		}
		if insts != nil {
			C.free(unsafe.Pointer(insts))
		}
		if names != nil {
			C.free(unsafe.Pointer(names))
		}
	}
	c.indomCache[indom] = indomCacheEntry{names: res, fetchedAt: time.Now()}
	return res
}

func (c *pcpClient) resolveMetricsLocked(reqs []metricReq) ([]resolvedMetric, error) {
	if len(reqs) == 0 {
		return nil, nil
	}
	n := len(reqs)
	cNames := make([]*C.char, n)
	for i, r := range reqs {
		cNames[i] = C.CString(r.Name)
	}
	defer func() {
		for _, p := range cNames {
			C.free(unsafe.Pointer(p))
		}
	}()

	pmids := make([]C.pmID, n)
	sts := C.pmLookupName(C.int(n), &cNames[0], &pmids[0])
	if sts < 0 && isFatalPMCDError(sts) {
		return nil, fmt.Errorf("pmLookupName: %s", pmErrStr(sts))
	}

	// Keep only metrics that exist in PMNS on this host (PM_ID_NULL skipped cleanly)
	var valid []resolvedMetric
	var validPMIDs []C.pmID
	for i, r := range reqs {
		if pmids[i] == C.PM_ID_NULL {
			continue
		}
		valid = append(valid, resolvedMetric{
			Name: r.Name,
			Mode: r.Mode,
			PMID: pmids[i],
		})
		validPMIDs = append(validPMIDs, pmids[i])
	}
	if len(valid) == 0 {
		return nil, nil
	}

	descs := make([]C.pmDesc, len(valid))
	sts = C.pmLookupDescs(C.int(len(valid)), &validPMIDs[0], &descs[0])
	if sts < 0 && isFatalPMCDError(sts) {
		return nil, fmt.Errorf("pmLookupDescs: %s", pmErrStr(sts))
	}
	var out []resolvedMetric
	for i := range valid {
		if descs[i].pmid == C.PM_ID_NULL || descs[i]._type == C.PM_TYPE_NOSUPPORT {
			continue
		}
		valid[i].Desc = descs[i]
		out = append(out, valid[i])
	}
	return out, nil
}

func (c *pcpClient) fetchOnceLocked(resolved []resolvedMetric) (float64, map[string]interface{}, C.int, error) {
	if c.ctx >= 0 {
		C.pmUseContext(c.ctx)
	}
	n := len(resolved)
	if n == 0 {
		return float64(time.Now().UnixNano()) / 1e9, map[string]interface{}{}, 0, nil
	}

	pmids := make([]C.pmID, n)
	for i, rm := range resolved {
		pmids[i] = rm.PMID
	}

	var res *C.apl_result_t
	sts := C.apl_fetch(C.int(n), &pmids[0], &res)
	if sts < 0 {
		return 0, nil, sts, fmt.Errorf("pmFetch: %s", pmErrStr(sts))
	}
	defer C.apl_free(res)
	if sts > 0 && (sts&(C.PMCD_ADD_AGENT|C.PMCD_DROP_AGENT|C.PMCD_NAMES_CHANGE)) != 0 {
		c.indomCache = make(map[C.pmInDom]indomCacheEntry)
	}

	ts := float64(res.timestamp.tv_sec) + float64(res.timestamp.tv_nsec)/1e9
	metrics := make(map[string]interface{}, n)

	for i, rm := range resolved {
		vs := C.vset_at(res, C.int(i))
		numval := int(vs.numval)
		if numval <= 0 {
			continue
		}

		isCounter := rm.Desc.sem == C.PM_SEM_COUNTER
		computeRate := (rm.Mode == modeRate) || (rm.Mode == modeAuto && isCounter)
		isIndom := rm.Desc.indom != C.PM_INDOM_NULL

		var instMap map[int]string
		if isIndom {
			instMap = c.lookupInDomLocked(rm.Desc.indom, false)
		}

		var obj map[string]interface{}
		if isIndom {
			obj = make(map[string]interface{}, numval)
		}

		for j := 0; j < numval; j++ {
			vl := C.vlist_at(vs, C.int(j))
			var num C.double
			var cstr *C.char
			var isStr C.int
			ests := C.pcp_extract_atom(vs.valfmt, vl, rm.Desc._type, &num, &cstr, &isStr)
			if ests < 0 {
				continue
			}

			var instName string
			if isIndom {
				instID := int(vl.inst)
				var ok bool
				instName, ok = instMap[instID]
				if !ok {
					// Instance might be newly added (hot-plugged disk, new pool, etc.): refresh InDom once
					instMap = c.lookupInDomLocked(rm.Desc.indom, true)
					instName, ok = instMap[instID]
					if !ok {
						instName = fmt.Sprintf("%d", instID)
					}
				}
			}

			var val interface{}
			if isStr != 0 {
				if cstr != nil {
					val = C.GoString(cstr)
					C.free(unsafe.Pointer(cstr))
				} else {
					val = ""
				}
			} else {
				fval := float64(num)
				if math.IsNaN(fval) || math.IsInf(fval, 0) {
					continue
				}
				if computeRate {
					key := rm.Name + "\x00" + instName
					prev, hasPrev := c.prevSamples[key]
					c.prevSamples[key] = samplePoint{ts: ts, val: fval}
					if !hasPrev {
						val = 0.0
					} else {
						dt := ts - prev.ts
						if dt <= 0 {
							val = 0.0
						} else if fval < prev.val {
							// Counter wrap or PMDA restart
							val = 0.0
						} else {
							rate := (fval - prev.val) / dt
							val = math.Round(rate*1e6) / 1e6
						}
					}
				} else {
					// Preserve clean integers when value is exact integer within safe range
					if fval == math.Trunc(fval) && math.Abs(fval) < 9e15 {
						val = int64(fval)
					} else {
						val = math.Round(fval*1e6) / 1e6
					}
				}
			}

			if isIndom {
				obj[instName] = val
			} else {
				metrics[rm.Name] = val
			}
		}

		if isIndom && len(obj) > 0 {
			metrics[rm.Name] = obj
		}
	}

	return ts, metrics, 0, nil
}

// Fetch retrieves all metrics in spec (profile name or comma-separated list/prefixes)
// in a single atomic pmFetch (PCP 7) or pmFetchHighRes (PCP 6) call.
func (c *pcpClient) Fetch(spec string) string {
	start := time.Now()
	c.mu.Lock()
	defer c.mu.Unlock()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	resp := FetchResponse{
		Metrics: map[string]interface{}{},
	}

	var lastErr error
	for attempt := 0; attempt < 2; attempt++ {
		if err := c.ensureConnectedLocked(); err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}

		reqs, err := c.expandRequestsLocked(spec)
		if err != nil {
			lastErr = err
			break
		}
		resolved, err := c.resolveMetricsLocked(reqs)
		if err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}

		// One-time 50ms warm-up on first call for this spec so counters and
		// libpcp delta()/rate() derived metrics have a valid baseline immediately.
		warmKey := "spec:" + spec
		if isSafeProfileName(spec) {
			warmKey = "profile:" + spec
		}
		if !c.warmed[warmKey] && len(resolved) > 0 {
			_, _, sts, werr := c.fetchOnceLocked(resolved)
			if werr != nil {
				lastErr = werr
				if isFatalPMCDError(sts) {
					c.disconnectLocked()
					continue
				}
				break
			}
			c.warmed[warmKey] = true
			time.Sleep(50 * time.Millisecond)
		}

		ts, metrics, sts, err := c.fetchOnceLocked(resolved)
		if err != nil {
			lastErr = err
			if isFatalPMCDError(sts) {
				c.disconnectLocked()
				continue
			}
			break
		}

		resp.PMCDok = 1
		resp.Timestamp = math.Round(ts*1e3) / 1e3
		resp.Metrics = metrics
		resp.FetchMs = math.Round(float64(time.Since(start).Microseconds())/10.0) / 100.0
		b, _ := json.Marshal(resp)
		return string(b)
	}

	resp.PMCDok = 0
	if lastErr != nil {
		resp.PMCDError = lastErr.Error()
	}
	resp.FetchMs = math.Round(float64(time.Since(start).Microseconds())/10.0) / 100.0
	b, _ := json.Marshal(resp)
	return string(b)
}

// Get reads a single metric (optionally a specific instance and mode: auto|raw|rate).
func (c *pcpClient) Get(metric, instance, modeStr string) (string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	mode := modeAuto
	switch strings.ToLower(strings.TrimSpace(modeStr)) {
	case "raw":
		mode = modeRaw
	case "rate":
		mode = modeRate
	case "", "auto":
		mode = modeAuto
	default:
		return "", fmt.Errorf("invalid mode %q (expected auto|raw|rate)", modeStr)
	}

	var lastErr error
	for attempt := 0; attempt < 2; attempt++ {
		if err := c.ensureConnectedLocked(); err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}

		resolved, err := c.resolveMetricsLocked([]metricReq{{Name: metric, Mode: mode}})
		if err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}
		if len(resolved) == 0 {
			return "", fmt.Errorf("metric %q not found in PMNS", metric)
		}

		_, metrics, sts, err := c.fetchOnceLocked(resolved)
		if err != nil {
			lastErr = err
			if isFatalPMCDError(sts) {
				c.disconnectLocked()
				continue
			}
			return "", err
		}

		val, ok := metrics[metric]
		if !ok {
			return "", fmt.Errorf("no value returned for metric %q", metric)
		}

		if instance != "" {
			if obj, isMap := val.(map[string]interface{}); isMap {
				iv, iok := obj[instance]
				if !iok {
					return "", fmt.Errorf("instance %q not found for metric %q", instance, metric)
				}
				return formatScalar(iv), nil
			}
		}
		return formatScalar(val), nil
	}
	return "", lastErr
}

func formatScalar(v interface{}) string {
	switch x := v.(type) {
	case string:
		return x
	case int64:
		return fmt.Sprintf("%d", x)
	case float64:
		return fmt.Sprintf("%g", x)
	default:
		b, _ := json.Marshal(x)
		return string(b)
	}
}

func semToString(sem C.int) string {
	switch sem {
	case C.PM_SEM_COUNTER:
		return "counter"
	case C.PM_SEM_INSTANT:
		return "instant"
	case C.PM_SEM_DISCRETE:
		return "discrete"
	default:
		return "unknown"
	}
}

// Discovery returns a Zabbix LLD JSON array.
// - If target ends with ".", discovers all PMNS metrics under that prefix (any PMDA).
// - Otherwise discovers all current instances of that metric's instance domain.
func (c *pcpClient) Discovery(target string) (string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	target = strings.TrimSpace(target)
	if target == "" {
		return "[]", errors.New("empty discovery target")
	}

	var lastErr error
	for attempt := 0; attempt < 2; attempt++ {
		if err := c.ensureConnectedLocked(); err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}

		if strings.HasSuffix(target, ".") {
			names, err := c.traversePrefixLocked(target)
			if err != nil {
				return "[]", nil
			}
			reqs := make([]metricReq, len(names))
			for i, nm := range names {
				reqs[i] = metricReq{Name: nm, Mode: modeRaw}
			}
			resolved, err := c.resolveMetricsLocked(reqs)
			if err != nil {
				lastErr = err
				c.disconnectLocked()
				continue
			}
			out := make([]DiscoveryMetric, 0, len(resolved))
			for _, rm := range resolved {
				indomStr := "none"
				if rm.Desc.indom != C.PM_INDOM_NULL {
					indomStr = fmt.Sprintf("%d.%d", uint32(rm.Desc.indom)>>22, uint32(rm.Desc.indom)&0x3fffff)
				}
				out = append(out, DiscoveryMetric{
					Metric: rm.Name,
					InDom:  indomStr,
					Sem:    semToString(rm.Desc.sem),
				})
			}
			b, _ := json.Marshal(out)
			return string(b), nil
		}

		resolved, err := c.resolveMetricsLocked([]metricReq{{Name: target, Mode: modeRaw}})
		if err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}
		if len(resolved) == 0 || resolved[0].Desc.indom == C.PM_INDOM_NULL {
			return "[]", nil
		}

		// Force refresh InDom to discover newly added disks/pools/PMDAs immediately
		instMap := c.lookupInDomLocked(resolved[0].Desc.indom, true)
		out := make([]DiscoveryInst, 0, len(instMap))
		for id, nm := range instMap {
			out = append(out, DiscoveryInst{
				Inst:   nm,
				InstID: id,
				Metric: target,
			})
		}
		sort.Slice(out, func(i, j int) bool {
			return out[i].Inst < out[j].Inst
		})
		b, _ := json.Marshal(out)
		return string(b), nil
	}
	return "[]", lastErr
}

// ListPMDAs returns all active/configured PMDAs via pmcd.agent.status.
func (c *pcpClient) ListPMDAs() (string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	var lastErr error
	for attempt := 0; attempt < 2; attempt++ {
		if err := c.ensureConnectedLocked(); err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}

		resolved, err := c.resolveMetricsLocked([]metricReq{{Name: "pmcd.agent.status", Mode: modeRaw}})
		if err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}
		if len(resolved) == 0 {
			return "[]", nil
		}

		_, metrics, sts, err := c.fetchOnceLocked(resolved)
		if err != nil {
			lastErr = err
			if isFatalPMCDError(sts) {
				c.disconnectLocked()
				continue
			}
			return "[]", err
		}

		raw, ok := metrics["pmcd.agent.status"].(map[string]interface{})
		if !ok {
			return "[]", nil
		}

		out := make([]DiscoveryPMDA, 0, len(raw))
		for name, v := range raw {
			st := 0
			switch x := v.(type) {
			case int64:
				st = int(x)
			case float64:
				st = int(x)
			}
			out = append(out, DiscoveryPMDA{Name: name, Status: st})
		}
		sort.Slice(out, func(i, j int) bool {
			return out[i].Name < out[j].Name
		})
		b, _ := json.Marshal(out)
		return string(b), nil
	}
	return "[]", lastErr
}
