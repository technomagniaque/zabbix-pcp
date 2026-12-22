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
#include <errno.h>
#include <pcp/pmapi.h>

// libpcp returns -errno for some broken-socket failures (pmcd restarted or gone).
static int apl_is_conn_errno(int sts) {
    return sts == -EPIPE || sts == -ECONNRESET || sts == -ECONNABORTED ||
           sts == -ECONNREFUSED || sts == -ETIMEDOUT || sts == -EHOSTDOWN ||
           sts == -ENOTCONN;
}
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

type resolvedMetric struct {
	Name string
	Mode metricMode
	PMID C.pmID
	Desc C.pmDesc
}

type indomCacheEntry struct {
	names     map[int]string
	fetchedAt time.Time
}

// profileCacheEntry is reloaded when the mtime OR the size of the file changes.
type profileCacheEntry struct {
	path  string
	mtime time.Time
	size  int64
	reqs  []metricReq
}

// pmError carries the libpcp status code so callers can tell a broken pmcd
// connection (reconnect) from a semantic error (unknown metric...).
type pmError struct {
	Code C.int
	Msg  string
}

func (e *pmError) Error() string { return e.Msg }

func isFatalErr(err error) bool {
	var pe *pmError
	return errors.As(err, &pe) && isFatalPMCDError(pe.Code)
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

// applyRequestTimeout passes the timeout to libpcp for ordinary requests. It is
// not enough when pmcd is frozen (see deadline.go, which bounds every answer).
func applyRequestTimeout(sec int) {
	for k, v := range requestTimeoutEnv(sec) {
		_ = os.Setenv(k, v)
	}
}

// Close destroys the pmcd context (called when the configuration is reloaded).
func (c *pcpClient) Close() {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.disconnectLocked()
}

func newPCPClient(hostspec, derivedPath, profilesDir string) *pcpClient {
	if hostspec == "" {
		hostspec = defaultHost
	}
	// libpcp already loads /etc/pcp/derived automatically at context init;
	// only call pmLoadDerivedConfig when a custom extra path is provided.
	if derivedPath == "/etc/pcp/derived" {
		derivedPath = ""
	}
	if profilesDir == "" {
		profilesDir = defaultProfilesDir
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
		return C.apl_is_conn_errno(sts) != 0
	}
}

func newPMError(op string, sts C.int) *pmError {
	return &pmError{Code: sts, Msg: fmt.Sprintf("%s: %s", op, pmErrStr(sts))}
}

// loadProfileLocked reads <ProfilesDir>/<name>.metrics, reloading it whenever
// its mtime or size changed (no agent restart needed).
func (c *pcpClient) loadProfileLocked(name string) ([]metricReq, error) {
	path := filepath.Join(c.profilesDir, name+".metrics")
	st, err := os.Stat(path)
	if err != nil {
		return nil, fmt.Errorf("profile %q not found (%s): %w", name, path, err)
	}
	if ent, ok := c.profileCache[name]; ok && ent.mtime.Equal(st.ModTime()) && ent.size == st.Size() {
		return ent.reqs, nil
	}

	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()

	reqs, err := parseProfile(f)
	if err != nil {
		return nil, fmt.Errorf("profile %q (%s): %w", name, path, err)
	}
	c.profileCache[name] = profileCacheEntry{path: path, mtime: st.ModTime(), size: st.Size(), reqs: reqs}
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
		return nil, newPMError("pmTraversePMNS("+trimmed+")", sts)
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
		rawReqs = parseSpecList(spec)
	}

	seen := make(map[string]bool, len(rawReqs))
	var expanded []metricReq
	for _, r := range rawReqs {
		if strings.HasSuffix(r.Name, ".") {
			names, err := c.traversePrefixLocked(r.Name)
			if err != nil {
				// A broken pmcd connection must not look like "no metrics".
				if isFatalErr(err) {
					return nil, err
				}
				// Otherwise the prefix belongs to an optional PMDA not installed here.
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

// lookupInDomLocked returns the instance names of a domain. An error is never
// reported as "no instance": Zabbix would drop the discovered items.
func (c *pcpClient) lookupInDomLocked(indom C.pmInDom, forceRefresh bool) (map[int]string, error) {
	if !forceRefresh {
		if ent, ok := c.indomCache[indom]; ok && time.Since(ent.fetchedAt) < 15*time.Second {
			return ent.names, nil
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
	} else if n < 0 {
		// Error (e.g. pmcd restarting): do NOT cache the empty answer for 15 s.
		return res, newPMError("pmGetInDom", n)
	}
	c.indomCache[indom] = indomCacheEntry{names: res, fetchedAt: time.Now()}
	return res, nil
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

	// Pre-fill with PM_ID_NULL: on a non-fatal error libpcp may leave entries
	// untouched, and a zero PMID must never be mistaken for a real metric.
	pmids := make([]C.pmID, n)
	for i := range pmids {
		pmids[i] = C.PM_ID_NULL
	}
	sts := C.pmLookupName(C.int(n), &cNames[0], &pmids[0])
	if sts < 0 && isFatalPMCDError(sts) {
		return nil, newPMError("pmLookupName", sts)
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
	okDesc := make([]bool, len(valid))
	sts = C.pmLookupDescs(C.int(len(valid)), &validPMIDs[0], &descs[0])
	if sts < 0 {
		if isFatalPMCDError(sts) {
			return nil, newPMError("pmLookupDescs", sts)
		}
		// Bulk lookup failed for at least one PMID: the other descriptors may be
		// uninitialised, so ask one by one and keep only those that succeeded.
		for i := range valid {
			var d C.pmDesc
			dsts := C.pmLookupDesc(validPMIDs[i], &d)
			if dsts < 0 {
				if isFatalPMCDError(dsts) {
					return nil, newPMError("pmLookupDesc", dsts)
				}
				continue
			}
			descs[i] = d
			okDesc[i] = true
		}
	} else {
		for i := range okDesc {
			okDesc[i] = true
		}
	}
	var out []resolvedMetric
	for i := range valid {
		if !okDesc[i] || descs[i].pmid == C.PM_ID_NULL || descs[i]._type == C.PM_TYPE_NOSUPPORT {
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
		return 0, nil, sts, newPMError("pmFetch", sts)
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
			instMap, _ = c.lookupInDomLocked(rm.Desc.indom, false) // an error is handled below, per instance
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
					var ierr error
					instMap, ierr = c.lookupInDomLocked(rm.Desc.indom, true)
					if ierr != nil {
						// Name unknown (pmcd restarting): no value rather than "3" instead of "sda".
						if isStr != 0 && cstr != nil {
							C.free(unsafe.Pointer(cstr))
						}
						continue
					}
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
					// Counter reset / PMDA restart / no baseline yet: rateValue gives 0.
					val = rateValue(prev, hasPrev, ts, fval)
				} else {
					// Exact integers stay integers; floats lose only binary noise.
					val = numericValue(fval)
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

	// Forget baselines of instances that vanished (bounded memory).
	if len(c.prevSamples) > 256 {
		pruneSamples(c.prevSamples, ts, 900)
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
			if isFatalErr(err) {
				c.disconnectLocked()
				continue
			}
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
		resp.FetchMs = elapsedMs(time.Since(start))
		return marshalFetchResponse(resp)
	}

	resp.PMCDok = 0
	if lastErr != nil {
		resp.PMCDError = lastErr.Error()
	}
	resp.FetchMs = elapsedMs(time.Since(start))
	return marshalFetchResponse(resp)
}

// Get reads a single metric (optionally a specific instance and mode: auto|raw|rate).
func (c *pcpClient) Get(metric, instance, modeStr string) (string, error) {
	c.mu.Lock()
	defer c.mu.Unlock()
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()

	mode, merr := parseModeString(modeStr)
	if merr != nil {
		return "", merr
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

		// Rate/counter metrics need a baseline: take one silent sample first so
		// the first answer is a real rate over ~50 ms instead of a made-up 0.
		warmKey := "get:" + metric
		if !c.warmed[warmKey] && (mode == modeRate || (mode == modeAuto && resolved[0].Desc.sem == C.PM_SEM_COUNTER)) {
			_, _, wsts, werr := c.fetchOnceLocked(resolved)
			if werr != nil {
				lastErr = werr
				if isFatalPMCDError(wsts) {
					c.disconnectLocked()
					continue
				}
				return "", werr
			}
			c.warmed[warmKey] = true
			time.Sleep(50 * time.Millisecond)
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
			if isFatalErr(err) {
				lastErr = err
				c.disconnectLocked()
				continue
			}
			if err != nil { // prefix unknown to pmcd (PMDA not installed)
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
		instMap, err := c.lookupInDomLocked(resolved[0].Desc.indom, true)
		if err != nil {
			lastErr = err
			c.disconnectLocked()
			continue
		}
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
