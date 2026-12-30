package main

import (
	"context"
	"errors"
	"io"
	"net"
	"strconv"
	"strings"
	"time"

	"github.com/hashicorp/yamux"
	"github.com/quic-go/quic-go"
	"github.com/xtaci/smux"
)

// Reverse changes who initiates the authenticated transport. Only the source
// accepts forwarded connections, and only the destination can dial its fixed target.
func (l *link) acceptLocal() error {
	ports := l.Ports
	if len(ports) == 0 {
		ports = []int{l.Port}
	}
	// Old credentials and temporary tests must remain loopback-only.
	host := l.ForwardIP
	if host == "" {
		host = "127.0.0.1"
	} else if ip := net.ParseIP(host); ip == nil || ip.To4() == nil || ip.IsUnspecified() || ip.IsMulticast() {
		return errors.New("invalid forward address")
	}
	var listeners []net.Listener
	for _, port := range ports {
		ln, err := net.Listen("tcp4", net.JoinHostPort(host, strconv.Itoa(port)))
		if err != nil {
			for _, prev := range listeners {
				prev.Close()
			}
			return err
		}
		listeners = append(listeners, ln)
	}
	l.pending = make(chan net.Conn)
	for _, ln := range listeners {
		go func() {
			defer ln.Close()
			for {
				c, err := ln.Accept()
				if err != nil {
					return
				}
				select {
				case l.pending <- c:
				case <-time.After(7 * time.Second):
					c.Close()
				}
			}
		}()
	}
	return nil
}

// A newly authenticated peer replaces its previous idle connection immediately.
// This also handles QUIC peers whose previous network path has gone away.
func (l *link) newest() <-chan struct{} {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.replaced != nil {
		close(l.replaced)
	}
	l.replaced = make(chan struct{})
	return l.replaced
}

// The listener opens streams to the authenticated destination. A start byte
// also opens a QUIC stream when the target service sends its greeting first.
func (l *link) distribute(done <-chan struct{}, open func() (io.ReadWriteCloser, error)) {
	replaced := l.newest()
	for {
		select {
		case <-replaced:
			return
		case <-done:
			return
		case c := <-l.pending:
			stream, err := open()
			if err != nil {
				c.Close()
				return
			}
			go func() {
				if _, err := stream.Write([]byte{1}); err != nil {
					c.Close()
					stream.Close()
					return
				}
				l.forward(c, stream)
			}()
		}
	}
}

func (l *link) receiveReverse(w net.Conn) {
	defer w.Close()
	if strings.HasSuffix(l.Mode, "-smux") {
		s, err := smux.Client(w, l.smuxConfig())
		if err != nil {
			return
		}
		defer s.Close()
		l.distribute(s.CloseChan(), func() (io.ReadWriteCloser, error) { return s.OpenStream() })
		return
	}
	if strings.HasSuffix(l.Mode, "-yamux") {
		s, err := yamux.Client(w, l.yamuxConfig())
		if err != nil {
			return
		}
		defer s.Close()
		l.distribute(s.CloseChan(), func() (io.ReadWriteCloser, error) { return s.Open() })
		return
	}
	// A plain connection handles exactly one request. Check the idle peer
	// periodically so stale connections cannot consume new local clients.
	replaced := l.newest()
	for {
		select {
		case <-replaced:
			return
		case c := <-l.pending:
			if _, err := w.Write([]byte{1}); err != nil {
				c.Close()
				return
			}
			l.forward(c, w)
			return
		case <-time.After(l.heartbeat()):
			w.SetDeadline(time.Now().Add(5 * time.Second))
			if _, err := w.Write([]byte{0}); err != nil {
				return
			}
			var ack [1]byte
			if _, err := io.ReadFull(w, ack[:]); err != nil || ack[0] != 0 {
				return
			}
			w.SetDeadline(time.Time{})
		}
	}
}

func (l *link) reverseSession() error {
	if l.Mode == "quic" {
		ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
		defer cancel()
		c, err := quic.DialAddr(ctx, l.Address, l.quicTLS(), l.quicConfig(&quic.Config{KeepAlivePeriod: 10 * time.Second, MaxIncomingStreams: 128}))
		if err != nil {
			return err
		}
		defer c.CloseWithError(0, "closed")
		for {
			s, e := c.AcceptStream(context.Background())
			if e != nil {
				return e
			}
			go l.deliver(s)
		}
	}
	w, err := l.dial()
	if err != nil {
		return err
	}
	if strings.Contains(l.Mode, "-") {
		l.serve(w)
		return io.EOF
	}
	for {
		var cmd [1]byte
		w.SetReadDeadline(time.Now().Add(16 * time.Second))
		_, err = io.ReadFull(w, cmd[:])
		if err != nil {
			w.Close()
			return err
		}
		if cmd[0] == 1 {
			w.SetReadDeadline(time.Time{})
			go l.deliver(w)
			return nil
		}
		if cmd[0] != 0 {
			w.Close()
			return io.ErrUnexpectedEOF
		}
		if _, err = w.Write(cmd[:]); err != nil {
			w.Close()
			return err
		}
	}
}

func (l *link) reverseDialer() error {
	if err := ready(); err != nil {
		return err
	}
	for {
		if err := l.reverseSession(); err != nil {
			time.Sleep(time.Second)
		}
	}
}
