// One authenticated reverse stream for the panel's short, synthetic transfer test.
// Both loopback ports are chosen by the panel, never by the network peer.
package main

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/coder/websocket"
	"github.com/hashicorp/yamux"
	"github.com/xtaci/smux"
)

type Config struct {
	Source                     bool
	Address, Key, Carrier, Mux string
	Port                       int
}

func check(err error) {
	if err != nil {
		os.Exit(1)
	}
}
func require(ok bool) {
	if !ok {
		os.Exit(1)
	}
}

func connection(ctx context.Context, c Config) net.Conn {
	if !c.Source {
		if c.Carrier == "tcp" {
			conn, err := net.DialTimeout("tcp4", c.Address, 5*time.Second)
			check(err)
			return conn
		}
		ws, _, err := websocket.Dial(ctx, "ws://"+c.Address+"/bench", nil)
		check(err)
		return websocket.NetConn(ctx, ws, websocket.MessageBinary)
	}
	ln, err := net.Listen("tcp4", c.Address)
	check(err)
	defer ln.Close()
	if c.Carrier == "tcp" {
		conn, err := ln.Accept()
		check(err)
		return conn
	}
	accepted := make(chan net.Conn)
	srv := http.Server{ReadHeaderTimeout: 3 * time.Second, MaxHeaderBytes: 4096, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/bench" {
			http.NotFound(w, r)
			return
		}
		ws, err := websocket.Accept(w, r, nil)
		if err == nil {
			accepted <- websocket.NetConn(ctx, ws, websocket.MessageBinary)
		}
	})}
	go srv.Serve(ln)
	return <-accepted
}

// Each side proves possession of a fresh per-test key before opening local sockets.
func authenticate(wire net.Conn, c Config) {
	self, peer := make([]byte, 32), make([]byte, 32)
	_, err := rand.Read(self)
	check(err)
	exchange := func(send, recv []byte) {
		_, err := wire.Write(send)
		check(err)
		_, err = io.ReadFull(wire, recv)
		check(err)
	}
	exchange(self, peer)
	proof := func(source bool, a, b []byte) []byte {
		mac := hmac.New(sha256.New, []byte(c.Key))
		mac.Write([]byte(strconv.FormatBool(source) + ":" + c.Carrier + ":" + c.Mux))
		mac.Write(a)
		mac.Write(b)
		return mac.Sum(nil)
	}
	answer := make([]byte, 32)
	exchange(proof(c.Source, self, peer), answer)
	require(hmac.Equal(answer, proof(!c.Source, peer, self)))
}

func stream(conn net.Conn, c Config) io.ReadWriteCloser {
	switch c.Mux {
	case "none":
		return conn
	case "smux":
		if c.Source {
			session, err := smux.Client(conn, nil)
			check(err)
			s, err := session.OpenStream()
			check(err)
			return s
		}
		session, err := smux.Server(conn, nil)
		check(err)
		s, err := session.AcceptStream()
		check(err)
		return s
	case "yamux":
		opts := yamux.DefaultConfig()
		opts.LogOutput = io.Discard
		if c.Source {
			session, err := yamux.Client(conn, opts)
			check(err)
			s, err := session.Open()
			check(err)
			return s
		}
		session, err := yamux.Server(conn, opts)
		check(err)
		s, err := session.Accept()
		check(err)
		return s
	}
	os.Exit(1)
	return nil
}

func main() {
	file := flag.String("c", "", "path to one-shot test settings")
	flag.Parse()
	data, err := os.ReadFile(*file)
	check(err)
	var cfg Config
	check(json.Unmarshal(data, &cfg))
	require(len(cfg.Key) == 64 && cfg.Port >= 1024 && cfg.Port <= 65535)
	require(cfg.Carrier == "tcp" || cfg.Carrier == "ws")
	ctx, cancel := context.WithTimeout(context.Background(), 22*time.Second)
	defer cancel()
	go func() { <-ctx.Done(); os.Exit(1) }()
	wire := connection(ctx, cfg)
	defer wire.Close()
	authenticate(wire, cfg)
	tunnel := stream(wire, cfg)
	defer tunnel.Close()
	local := "127.0.0.1:" + strconv.Itoa(cfg.Port)
	if cfg.Source {
		ln, err := net.Listen("tcp4", local)
		check(err)
		conn, err := ln.Accept()
		check(err)
		ln.Close()
		defer conn.Close()
		// Fixed probe format: start byte, five RTT requests and one download request.
		go io.CopyN(tunnel, conn, 7)
		_, err = io.CopyN(conn, tunnel, 48+5+(1<<20))
		check(err)
		_, err = tunnel.Write([]byte{1})
		check(err)
	} else {
		start := make([]byte, 1)
		_, err = io.ReadFull(tunnel, start)
		check(err)
		require(start[0] == 'L')
		conn, err := net.DialTimeout("tcp4", local, 2*time.Second)
		check(err)
		defer conn.Close()
		_, err = conn.Write(start)
		check(err)
		go io.CopyN(tunnel, conn, 48+5+(1<<20))
		_, err = io.CopyN(conn, tunnel, 6)
		check(err)
		_, err = io.ReadFull(tunnel, start)
		check(err)
	}
}
