package main

import (
	"context"
	"crypto/tls"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"os"
	"os/exec"
	"runtime"
	"strconv"
	"time"

	"github.com/quic-go/quic-go"
	"golang.org/x/sys/unix"
)

func (l *link) quicTLS() *tls.Config {
	cfg := l.security.Clone()
	cfg.NextProtos = []string{"lightnet-service-v1"}
	return cfg
}

func (l *link) receiveQUIC() error {
	ln, err := quic.ListenAddr(l.Address, l.quicTLS(), l.quicConfig(&quic.Config{MaxIncomingStreams: 128}))
	if err != nil {
		return err
	}
	defer ln.Close()
	if err = ready(); err != nil {
		return err
	}
	for {
		c, e := ln.Accept(context.Background())
		if e != nil {
			return e
		}
		if c.RemoteAddr().(*net.UDPAddr).IP.String() != l.Peer {
			c.CloseWithError(1, "peer")
			continue
		}
		go func() {
			if l.Reverse {
				defer c.CloseWithError(0, "closed")
				l.distribute(c.Context().Done(), func() (io.ReadWriteCloser, error) { return c.OpenStream() })
				return
			}
			for {
				s, e := c.AcceptStream(context.Background())
				if e != nil {
					return
				}
				go l.deliver(s)
			}
		}()
	}
}

func (l *link) openQUIC() (io.ReadWriteCloser, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
	defer cancel()
	c, err := quic.DialAddr(ctx, l.Address, l.quicTLS(), l.quicConfig(&quic.Config{MaxIdleTimeout: 30 * time.Second, KeepAlivePeriod: 10 * time.Second}))
	if err != nil {
		return nil, err
	}
	stream, err := c.OpenStreamSync(ctx)
	if err != nil {
		c.CloseWithError(1, "open")
		return nil, err
	}
	return &singleStream{Stream: stream, c: c}, nil
}

type singleStream struct {
	*quic.Stream
	c *quic.Conn
}

func (s *singleStream) Close() error {
	err := s.Stream.Close()
	time.AfterFunc(5*time.Second, func() { s.c.CloseWithError(0, "done") })
	return err
}

// Create a nonpersistent TUN. Only the single peer /32 is routed to it.
func (l *link) device() (*os.File, error) {
	if inherited := os.Getenv("LIGHTNET_TUN_FD"); inherited != "" {
		fd, e := strconv.Atoi(inherited)
		if e != nil || fd < 3 {
			return nil, errors.New("bad tun fd")
		}
		unix.CloseOnExec(fd)
		return os.NewFile(uintptr(fd), "tun"), nil
	}
	a, e := netip.ParseAddr(l.Inner)
	if e != nil || !a.Is4() || !a.IsPrivate() {
		return nil, errors.New("bad TUN address")
	}
	b, e := netip.ParseAddr(l.Other)
	if e != nil || !b.Is4() || !b.IsPrivate() || b == a || l.MTU < 576 || l.MTU > 1500 {
		return nil, errors.New("bad TUN peer")
	}
	// Refuse to shadow a route to an existing network on either endpoint.
	for _, addr := range []string{l.Inner, l.Other} {
		raw, e := exec.Command("ip", "-j", "-4", "route", "show", "table", "all", "match", addr).Output()
		var routes []struct{ Dst string }
		if e != nil || json.Unmarshal(raw, &routes) != nil {
			return nil, errors.New("cannot verify TUN addresses")
		}
		for _, r := range routes {
			if r.Dst != "default" {
				return nil, errors.New("TUN address overlaps an existing route")
			}
		}
	}
	name := fmt.Sprintf("ln%d", l.Port)
	if _, err := net.InterfaceByName(name); err == nil {
		return nil, errors.New("interface exists")
	}
	file, err := os.OpenFile("/dev/net/tun", os.O_RDWR, 0)
	if err != nil {
		return nil, err
	}
	req, err := unix.NewIfreq(name)
	if err != nil {
		file.Close()
		return nil, err
	}
	req.SetUint16(unix.IFF_TUN | unix.IFF_NO_PI | unix.IFF_TUN_EXCL)
	if err = unix.IoctlIfreq(int(file.Fd()), unix.TUNSETIFF, req); err != nil {
		file.Close()
		return nil, err
	}
	setup := []string{"link", "set", name, "mtu", fmt.Sprint(l.MTU)}
	if p, ok := presets[l.Performance]; ok {
		setup = append(setup, "txqueuelen", strconv.Itoa(p.queue))
	}
	for _, args := range [][]string{{"address", "add", l.Inner, "peer", l.Other + "/32", "dev", name}, append(setup, "up")} {
		if err = exec.Command("ip", args...).Run(); err != nil {
			file.Close()
			return nil, err
		}
	}
	// Re-enter as the same unprivileged user without ambient network capabilities.
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if err = unix.Prctl(unix.PR_CAP_AMBIENT, unix.PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0); err != nil {
		return nil, err
	}
	fd := file.Fd()
	if _, err = unix.FcntlInt(fd, unix.F_SETFD, 0); err != nil {
		return nil, err
	}
	env := append(os.Environ(), fmt.Sprintf("LIGHTNET_TUN_FD=%d", fd))
	err = unix.Exec("/proc/self/exe", os.Args, env)
	runtime.KeepAlive(file)
	return nil, err
}

func (l *link) pointToPoint(dev *os.File, conn io.ReadWriteCloser) error {
	defer conn.Close()
	if err := ready(); err != nil {
		return err
	}
	local, peer := net.ParseIP(l.Inner), net.ParseIP(l.Other)
	valid := func(p []byte, a, b net.IP) bool {
		return len(p) >= 20 && p[0]>>4 == 4 && int(binary.BigEndian.Uint16(p[2:4])) == len(p) &&
			net.IP(p[12:16]).Equal(a) && net.IP(p[16:20]).Equal(b)
	}
	done := make(chan error, 2)
	go func() {
		buf := make([]byte, l.MTU+2)
		for {
			n, e := dev.Read(buf[2:])
			if e != nil {
				done <- e
				return
			}
			if !valid(buf[2:n+2], local, peer) {
				continue
			}
			binary.BigEndian.PutUint16(buf, uint16(n))
			if _, e = conn.Write(buf[:n+2]); e != nil {
				done <- e
				return
			}
		}
	}()
	go func() {
		buf := make([]byte, l.MTU)
		for {
			if _, e := io.ReadFull(conn, buf[:2]); e != nil {
				done <- e
				return
			}
			n := int(binary.BigEndian.Uint16(buf))
			if n > len(buf) || n < 20 {
				done <- errors.New("bad packet length")
				return
			}
			if _, e := io.ReadFull(conn, buf[:n]); e != nil {
				done <- e
				return
			}
			if !valid(buf[:n], peer, local) {
				done <- errors.New("invalid peer packet")
				return
			}
			if _, e := dev.Write(buf[:n]); e != nil {
				done <- e
				return
			}
		}
	}()
	return <-done
}

// A dedicated QUIC session carries one point-to-point link. The initial
// byte opens the stream even if the destination sends the first packet.
func (l *link) udpTUN(dev *os.File) error {
	cfg := l.quicTLS()
	cfg.NextProtos = []string{"lightnet-tun-v1"}
	opts := l.quicConfig(&quic.Config{KeepAlivePeriod: 10 * time.Second, MaxIncomingStreams: 1, MaxIncomingUniStreams: -1})
	if l.Source {
		ctx, cancel := context.WithTimeout(context.Background(), 7*time.Second)
		defer cancel()
		c, err := quic.DialAddr(ctx, l.Address, cfg, opts)
		if err != nil {
			return err
		}
		defer c.CloseWithError(0, "closed")
		s, err := c.OpenStreamSync(ctx)
		if err != nil {
			return err
		}
		if _, err = s.Write([]byte{1}); err != nil {
			return err
		}
		return l.pointToPoint(dev, s)
	}
	ln, err := quic.ListenAddr(l.Address, cfg, opts)
	if err != nil {
		return err
	}
	defer ln.Close()
	if err = ready(); err != nil {
		return err
	}
	for {
		c, e := ln.Accept(context.Background())
		if e != nil {
			return e
		}
		if c.RemoteAddr().(*net.UDPAddr).IP.String() != l.Peer {
			c.CloseWithError(1, "peer")
			continue
		}
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		stream, e := c.AcceptStream(ctx)
		cancel()
		if e != nil {
			c.CloseWithError(1, "timeout")
			continue
		}
		stream.SetReadDeadline(time.Now().Add(5 * time.Second))
		var version [1]byte
		if _, e = io.ReadFull(stream, version[:]); e != nil || version[0] != 1 {
			c.CloseWithError(1, "bad version")
			continue
		}
		stream.SetReadDeadline(time.Time{})
		return l.pointToPoint(dev, stream)
	}
}

func (l *link) runTUN() error {
	if l.IPX != "" && l.IPX != "tcp" && l.IPX != "udp" {
		return errors.New("unsupported TUN transport")
	}
	dev, err := l.device()
	if err != nil {
		return err
	}
	defer dev.Close()
	if l.IPX == "udp" {
		return l.udpTUN(dev)
	}
	if l.Source {
		conn, e := l.dial()
		if e != nil {
			return e
		}
		return l.pointToPoint(dev, conn)
	}
	ln, err := net.Listen("tcp4", l.Address)
	if err != nil {
		return err
	}
	defer ln.Close()
	listener := tls.NewListener(restricted{ln, l.Peer}, l.security)
	if err = ready(); err != nil {
		return err
	}
	for {
		conn, e := listener.Accept()
		if e != nil {
			return e
		}
		conn.SetDeadline(time.Now().Add(5 * time.Second))
		if conn.(*tls.Conn).Handshake() != nil {
			conn.Close()
			continue
		}
		conn.SetDeadline(time.Time{})
		return l.pointToPoint(dev, conn)
	}
}
