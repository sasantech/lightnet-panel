// Lightnet Agent reports Linux metrics with optional local SSH access.
package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptrace"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"syscall"
	"time"
)

const version = "1.3.5"

type config struct {
	Panel, Token string
	LocalSSH     int
	Tunnels      bool
}
type sample struct {
	CPU     float64   `json:"cpu"`
	RAM     [2]uint64 `json:"ram"`
	Disk    [2]uint64 `json:"disk"`
	Uptime  int64     `json:"uptime"`
	Ping    int64     `json:"ping"`
	Version string    `json:"version"`
}

var client = &http.Client{
	Timeout:       10 * time.Second,
	Transport:     &http.Transport{IdleConnTimeout: 30 * time.Second},
	CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
}

type beforeSendTimeout struct{ error }

// Only retry before HTTP obtains a connection. After that the one-use
// invitation may already have been consumed even if no reply arrived.
func pair(c config, tunnels bool, pause func(time.Duration)) ([]byte, int, error) {
	body := map[string]any{"localSSH": c.LocalSSH, "tunnels": tunnels}
	for attempt := 1; ; attempt++ {
		reply, status, err := post(c, "pair", body)
		var timeout beforeSendTimeout
		if attempt >= 3 || !errors.As(err, &timeout) {
			return reply, status, err
		}
		fmt.Fprintf(os.Stderr, "Connection timed out before sending pairing request. Retrying (%d/3).\n", attempt+1)
		pause(time.Duration(attempt) * time.Second)
	}
}

func post(c config, path string, body any) ([]byte, int, error) {
	u, err := url.Parse(c.Panel)
	if err != nil || u.Scheme != "https" || u.Hostname() == "" || u.User != nil || u.Path != "" || u.RawQuery != "" || u.Fragment != "" {
		return nil, 0, fmt.Errorf("invalid panel URL")
	}
	data, err := json.Marshal(body)
	if err != nil {
		return nil, 0, err
	}
	req, err := http.NewRequest("POST", c.Panel+"/agent/"+path, bytes.NewReader(data))
	if err != nil {
		return nil, 0, err
	}
	if c.Token != "" {
		req.Header.Set("Authorization", "Bearer "+c.Token)
	}
	var stage atomic.Int32
	var connected atomic.Bool
	trace := &httptrace.ClientTrace{
		ConnectStart:      func(string, string) { stage.Store(1) },
		TLSHandshakeStart: func() { stage.Store(2) },
		GotConn:           func(httptrace.GotConnInfo) { connected.Store(true); stage.Store(3) },
		WroteRequest:      func(httptrace.WroteRequestInfo) { stage.Store(4) },
	}
	req = req.WithContext(httptrace.WithClientTrace(req.Context(), trace))
	req.Header.Set("Content-Type", "application/json")
	r, err := client.Do(req)
	if err != nil {
		step := []string{"DNS/connection", "TCP", "TLS handshake or certificate", "HTTP request", "HTTP response"}[stage.Load()]
		failure := fmt.Errorf("%s: %w", step, err)
		var timeout net.Error
		if path == "pair" && !connected.Load() && errors.As(err, &timeout) && timeout.Timeout() {
			return nil, 0, beforeSendTimeout{failure}
		}
		return nil, 0, failure
	}
	defer r.Body.Close()
	reply, err := io.ReadAll(io.LimitReader(r.Body, 1024))
	return reply, r.StatusCode, err
}

type counters struct{ total, idle uint64 }

func cpu() (c counters, err error) {
	f, err := os.Open("/proc/stat")
	if err != nil {
		return c, err
	}
	defer f.Close()
	var v [8]uint64
	_, err = fmt.Fscanf(f, "cpu %d %d %d %d %d %d %d %d", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5], &v[6], &v[7])
	for _, n := range v {
		c.total += n
	}
	c.idle = v[3] + v[4]
	return c, err
}

func collect(before, after counters, ping int64) (m sample, err error) {
	m.Version = version
	m.Ping = ping
	if after.total <= before.total || after.idle < before.idle || after.idle-before.idle > after.total-before.total {
		return m, fmt.Errorf("invalid CPU counters")
	}
	m.CPU = 100 - 100*float64(after.idle-before.idle)/float64(after.total-before.total)
	mem, err := os.Open("/proc/meminfo")
	if err != nil {
		return m, err
	}
	defer mem.Close()
	var total, avail uint64
	scanner := bufio.NewScanner(mem)
	for scanner.Scan() {
		line := scanner.Text()
		if strings.HasPrefix(line, "MemTotal:") {
			_, err = fmt.Sscanf(line, "MemTotal: %d", &total)
		}
		if strings.HasPrefix(line, "MemAvailable:") {
			_, err = fmt.Sscanf(line, "MemAvailable: %d", &avail)
		}
		if err != nil {
			return m, err
		}
	}
	if total == 0 || avail > total {
		return m, fmt.Errorf("invalid RAM")
	}
	m.RAM = [2]uint64{total - avail, total}
	var fs syscall.Statfs_t
	if err = syscall.Statfs("/", &fs); err != nil {
		return m, err
	}
	m.Disk = [2]uint64{(fs.Blocks - fs.Bfree) * uint64(fs.Bsize) / 1024, fs.Blocks * uint64(fs.Bsize) / 1024}
	raw, err := os.ReadFile("/proc/uptime")
	if err != nil {
		return m, err
	}
	var up float64
	_, err = fmt.Sscan(string(raw), &up)
	m.Uptime = int64(up)
	return m, err
}

// The local administrator selects the SSH service at installation. The panel
// cannot supply a dial address, change the local port or run a command here.
func management(c config, tunnels bool) {
	protocol := "lightnet-ssh"
	if tunnels {
		protocol = "lightnet-tunnels"
	}
	transport := &http.Transport{ResponseHeaderTimeout: 30 * time.Second, TLSHandshakeTimeout: 10 * time.Second,
		DialContext: (&net.Dialer{Timeout: 10 * time.Second}).DialContext}
	defer transport.CloseIdleConnections()
	slots := make(chan struct{}, 16)
	port := strconv.Itoa(c.LocalSSH)
	for {
		slots <- struct{}{}
		req, err := http.NewRequest("GET", c.Panel+"/agent/ssh", nil)
		if err != nil {
			return
		}
		req.Header.Set("Authorization", "Bearer "+c.Token)
		req.Header.Set("Connection", "Upgrade")
		req.Header.Set("Upgrade", protocol)
		req.Header.Set("Lightnet-Port", port)
		response, err := transport.RoundTrip(req)
		if err != nil {
			<-slots
			time.Sleep(5 * time.Second)
			continue
		}
		stream, ok := response.Body.(io.ReadWriteCloser)
		if !ok || response.StatusCode != 101 || response.Header.Get("Upgrade") != protocol {
			response.Body.Close()
			<-slots
			if response.StatusCode != 204 {
				time.Sleep(5 * time.Second)
			}
			continue
		}
		go func() {
			defer func() { <-slots }()
			defer stream.Close()
			network, address := "tcp4", "127.0.0.1:"+port
			if tunnels {
				network, address = "unix", "/run/lightnet-agent-tunnels.sock"
			}
			local, err := net.DialTimeout(network, address, 3*time.Second)
			if err != nil {
				return
			}
			defer local.Close()
			reader := bufio.NewReader(local)
			if !tunnels {
				local.SetReadDeadline(time.Now().Add(4 * time.Second))
				banner, err := reader.Peek(8)
				if err != nil || string(banner) != "SSH-2.0-" {
					return
				}
				local.SetReadDeadline(time.Time{})
			}
			go func() { io.Copy(local, stream); local.Close() }()
			io.Copy(stream, reader)
		}()
	}
}

func run() int {
	if len(os.Args) == 3 && os.Args[1] == "diagnose" {
		start := time.Now()
		reply, status, err := post(config{Panel: os.Args[2]}, "check", struct{}{})
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		if status != 200 || string(reply) != "lightnet-agent-ok" {
			fmt.Fprintf(os.Stderr, "Unexpected panel response (HTTP %d)\n", status)
			return 1
		}
		fmt.Printf("Panel HTTPS OK (%d ms)\n", time.Since(start).Milliseconds())
		return 0
	}
	tunnels := len(os.Args) >= 4 && os.Args[len(os.Args)-1] == "--tunnels"
	if tunnels {
		os.Args = os.Args[:len(os.Args)-1]
	}
	if (len(os.Args) == 3 || len(os.Args) == 4) && os.Args[1] == "pair" {
		code, err := io.ReadAll(io.LimitReader(os.Stdin, 128))
		if err != nil {
			return 1
		}
		c := config{Tunnels: tunnels, Panel: os.Args[2], Token: strings.TrimSpace(string(code))}
		if len(os.Args) == 4 {
			c.LocalSSH, err = strconv.Atoi(os.Args[3])
			if err != nil || c.LocalSSH < 1 || c.LocalSSH > 65535 {
				return 1
			}
		}
		reply, status, err := pair(c, tunnels, time.Sleep)
		var answer struct{ Token string }
		if err != nil || status != 200 || json.Unmarshal(reply, &answer) != nil || len(answer.Token) != 64 {
			switch {
			case err != nil:
				fmt.Fprintln(os.Stderr, "Panel pairing failed:", err)
			case status == 401:
				fmt.Fprintln(os.Stderr, "Pairing code expired, invalid or used. Generate a new command.")
			case status == 409:
				fmt.Fprintln(os.Stderr, "Agent permissions changed. Generate a new command.")
			default:
				fmt.Fprintf(os.Stderr, "Unexpected pairing response (HTTP %d)\n", status)
			}
			return 1
		}
		c.Token = answer.Token
		if json.NewEncoder(os.Stdout).Encode(c) != nil {
			return 1
		}
		return 0
	}
	dir := os.Getenv("CREDENTIALS_DIRECTORY")
	if dir == "" {
		return 1
	}
	raw, err := os.ReadFile(filepath.Join(dir, "connection"))
	var c config
	if err != nil || json.Unmarshal(raw, &c) != nil || len(c.Token) != 64 {
		return 1
	}
	if c.LocalSSH > 0 && c.LocalSSH <= 65535 && strings.HasPrefix(c.Panel, "https://") {
		go management(c, false)
	}
	if c.Tunnels && strings.HasPrefix(c.Panel, "https://") {
		go management(c, true)
	}
	prev, err := cpu()
	if err != nil {
		return 1
	}
	time.Sleep(time.Second)
	var ping int64
	delay := 5 * time.Second
	for {
		current, err := cpu()
		if err != nil {
			return 1
		}
		m, err := collect(prev, current, ping)
		prev = current
		if err != nil {
			return 1
		}
		start := time.Now()
		_, status, err := post(c, "metrics", m)
		if status == 401 || status == 403 {
			fmt.Fprintln(os.Stderr, "Agent access revoked. Pair again to resume.")
			return 0
		}
		if err == nil && status == 200 {
			ping = time.Since(start).Milliseconds()
			delay = 5 * time.Second
		} else {
			if delay < 40*time.Second {
				delay *= 2
			}
			fmt.Fprintln(os.Stderr, "Metrics unavailable. Retrying.")
		}
		time.Sleep(delay)
	}
}
func main() { os.Exit(run()) }
