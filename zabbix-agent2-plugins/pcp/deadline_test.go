// SPDX-License-Identifier: MIT
package main

import (
	"encoding/json"
	"errors"
	"math"
	"testing"
	"time"
)

func TestCallReturnsResultAndError(t *testing.T) {
	c := newCaller()
	if out, err := c.call(time.Second, func() (string, error) { return "ok", nil }); out != "ok" || err != nil {
		t.Fatalf("got %q, %v", out, err)
	}
	if _, err := c.call(time.Second, func() (string, error) { return "", errors.New("boom") }); err == nil || err.Error() != "boom" {
		t.Fatalf("error lost: %v", err)
	}
}

func TestFrozenCallIsBoundedThenRecovers(t *testing.T) {
	c := newCaller()
	release := make(chan struct{})
	start := time.Now()
	if _, err := c.call(50*time.Millisecond, func() (string, error) { <-release; return "late", nil }); err == nil {
		t.Fatal("a frozen call must fail")
	}
	// the slot is still held: the next call must not run concurrently, nor hang
	ran := false
	if _, err := c.call(50*time.Millisecond, func() (string, error) { ran = true; return "", nil }); err == nil || ran {
		t.Fatalf("second call: err=%v ran=%v", err, ran)
	}
	if d := time.Since(start); d > 2*time.Second {
		t.Fatalf("not bounded: %s", d)
	}
	close(release) // pmcd answers again
	if out, err := c.call(2*time.Second, func() (string, error) { return "back", nil }); out != "back" || err != nil {
		t.Fatalf("no recovery: %q, %v", out, err)
	}
}

func TestFetchErrorShape(t *testing.T) {
	var m map[string]interface{}
	if err := json.Unmarshal([]byte(fetchError(errors.New("frozen"))), &m); err != nil {
		t.Fatal(err)
	}
	if m["pmcd_ok"] != float64(0) || m["pmcd_error"] != "frozen" {
		t.Fatalf("unexpected: %v", m)
	}
}

func TestCallLimitDefault(t *testing.T) {
	if callLimit(0) != defaultTimeoutSec*time.Second || callLimit(7) != 7*time.Second {
		t.Fatal("wrong limit")
	}
}

func TestCleanFloatSinglePrecision(t *testing.T) {
	for in, want := range map[float64]float64{
		float64(float32(4.86)): 4.86, float64(float32(-0.1)): -0.1, // PM_TYPE_FLOAT
		0.1 + 0.2: 0.3, 789.178093146: 789.178093146, 123456792: 123456792, 0.5: 0.5,
	} {
		if got := cleanFloat(in); math.Abs(got-want) > 1e-12*math.Abs(want) {
			t.Errorf("cleanFloat(%v) = %v, want %v", in, got, want)
		}
	}
}
