package main

import (
	"context"
	"crypto/x509"
	"io"
	"net/http"
	"net/http/httptrace"
	"strings"
	"testing"
	"time"
)

type testTransport func(*http.Request) (*http.Response, error)

func (f testTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestPair(t *testing.T) {
	old := client
	defer func() { client = old }()
	for _, tc := range []struct {
		name          string
		tries, status int
	}{
		{"recover", 2, 200}, {"timeout", 3, 0}, {"sent", 1, 0}, {"certificate", 1, 0}, {"invalid", 1, 401}, {"conflict", 1, 409},
	} {
		t.Run(tc.name, func(t *testing.T) {
			calls, pauses := 0, 0
			client = &http.Client{Transport: testTransport(func(r *http.Request) (*http.Response, error) {
				calls++
				trace := httptrace.ContextClientTrace(r.Context())
				trace.TLSHandshakeStart()
				if tc.name == "certificate" {
					return nil, x509.UnknownAuthorityError{}
				}
				if tc.name == "timeout" || tc.name == "recover" && calls == 1 {
					return nil, context.DeadlineExceeded
				}
				trace.GotConn(httptrace.GotConnInfo{})
				if tc.name == "sent" {
					return nil, context.DeadlineExceeded
				}
				return &http.Response{StatusCode: tc.status, Body: io.NopCloser(strings.NewReader("{}"))}, nil
			})}
			_, status, err := pair(config{Panel: "https://panel.test"}, false, func(d time.Duration) {
				pauses++
				if d != time.Duration(pauses)*time.Second {
					t.Fatal(d)
				}
			})
			if calls != tc.tries || pauses != calls-1 || status != tc.status || (err != nil) != (status == 0) {
				t.Fatalf("calls=%d waits=%d status=%d err=%v", calls, pauses, status, err)
			}
		})
	}
}
