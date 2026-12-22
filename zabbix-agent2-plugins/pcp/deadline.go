// SPDX-License-Identifier: MIT
package main

import (
	"fmt"
	"time"
)

// caller runs one pmcd call at a time and never makes Zabbix wait longer than
// the deadline. libpcp cannot do it: when pmcd is frozen, its connection
// handshake waits 10 s per attempt whatever PMCD_REQUEST_TIMEOUT says
// (measured with PCP 6.3.8), and a C call cannot be interrupted from Go.
// An abandoned call ends in the background and then frees the slot, so at most
// one goroutine is ever stuck.
type caller struct {
	slot chan struct{}
}

func newCaller() *caller {
	return &caller{slot: make(chan struct{}, 1)}
}

type callResult struct {
	out string
	err error
}

func (c *caller) call(limit time.Duration, fn func() (string, error)) (string, error) {
	timer := time.NewTimer(limit)
	defer timer.Stop()

	select {
	case c.slot <- struct{}{}:
	case <-timer.C:
		return "", fmt.Errorf("pmcd busy: a previous request is still pending after %s", limit)
	}

	done := make(chan callResult, 1) // buffered: a late result never blocks
	go func() {
		defer func() { <-c.slot }()
		out, err := fn()
		done <- callResult{out, err}
	}()

	select {
	case r := <-done:
		return r.out, r.err
	case <-timer.C:
		return "", fmt.Errorf("pmcd did not answer within %s", limit)
	}
}

// fetchError is the pcp.fetch answer when no data could be read: same JSON
// shape as a pmcd failure, so the template sees pmcd_ok=0.
func fetchError(err error) string {
	return marshalFetchResponse(FetchResponse{PMCDError: err.Error(), Metrics: map[string]interface{}{}})
}

// callLimit returns the configured timeout, or the default when it is not set.
func callLimit(sec int) time.Duration {
	if sec <= 0 {
		sec = defaultTimeoutSec
	}
	return time.Duration(sec) * time.Second
}
