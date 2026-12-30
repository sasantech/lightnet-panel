// Fixed-service TCP forwarding. The peer cannot choose a target address or port.
package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/coder/websocket"
	"github.com/hashicorp/yamux"
	"github.com/xtaci/smux"
)

type Config struct {
	Performance         string
	Ports               []int
	ForwardIP           string
	Inner, Other, IPX   string
	MTU                 int
	Source, Reverse     bool
	Address, Peer, Mode string
	Port                int
}
type tracked struct {
	net.Conn
	disconnected atomic.Bool
}

func (c *tracked) Read(buf []byte) (int, error) {
	n, err := c.Conn.Read(buf)
	if err != nil {
		c.disconnected.Store(true)
	}
	return n, err
}

type link struct {
	pending  chan net.Conn
	replaced chan struct{}
	current  *tracked
	Config
	security *tls.Config
	mu       sync.Mutex
	session  interface {
		Close() error
		IsClosed() bool
	}
}

func load(dir string) (*link, error) {
	var c Config
	raw, err := os.ReadFile(filepath.Join(dir, "config.json"))
	if err != nil {
		return nil, err
	}
	if err = json.Unmarshal(raw, &c); err != nil {
		return nil, err
	}
	if _, ok := presets[c.Performance]; !ok && c.Performance != "" && c.Performance != "auto" {
		return nil, errors.New("bad performance preset")
	}
	switch c.Mode {
	case "tun", "quic", "tcp", "ws", "tcp-smux", "ws-smux", "tcp-yamux", "ws-yamux":
	default:
		return nil, errors.New("bad mode")
	}
	if len(c.Ports) > 256 {
		return nil, errors.New("too many forwards")
	}
	for _, p := range c.Ports {
		if p < 1024 || p > 65535 {
			return nil, errors.New("invalid forward")
		}
	}
	if c.Port < 1024 || c.Port > 65535 || net.ParseIP(c.Peer) == nil {
		return nil, errors.New("bad endpoint")
	}
	pair, err := tls.LoadX509KeyPair(filepath.Join(dir, "host.crt"), filepath.Join(dir, "host.key"))
	if err != nil {
		return nil, err
	}
	ca, err := os.ReadFile(filepath.Join(dir, "ca.crt"))
	if err != nil {
		return nil, err
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(ca) {
		return nil, errors.New("bad CA")
	}
	cfg := &tls.Config{MinVersion: tls.VersionTLS13, Certificates: []tls.Certificate{pair}, RootCAs: pool, ClientCAs: pool, ClientAuth: tls.RequireAndVerifyClientCert, NextProtos: []string{"http/1.1"}}
	return &link{Config: c, security: cfg}, nil
}

func local(port int) string { return fmt.Sprintf("127.0.0.1:%d", port) }

// The peer can select only an index into the configured local allowlist.
func (l *link) forward(c net.Conn, w io.ReadWriteCloser) {
	if len(l.Ports) > 0 {
		port := c.LocalAddr().(*net.TCPAddr).Port
		for i, p := range l.Ports {
			if p == port {
				if _, err := w.Write([]byte{byte(i)}); err == nil {
					l.relay(c, w)
					return
				}
				break
			}
		}
		c.Close()
		w.Close()
		return
	}
	l.relay(c, w)
}
func (l *link) dial() (net.Conn, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	if strings.HasPrefix(l.Mode, "ws") {
		tr := &http.Transport{TLSClientConfig: l.security, DisableKeepAlives: true}
		client := &http.Client{Transport: tr, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
		w, _, err := websocket.Dial(ctx, "wss://"+l.Address+"/service", &websocket.DialOptions{HTTPClient: client})
		if err != nil {
			return nil, err
		}
		return websocket.NetConn(context.Background(), w, websocket.MessageBinary), nil
	}
	d := tls.Dialer{Config: l.security}
	c, err := d.DialContext(ctx, "tcp4", l.Address)
	if err != nil {
		return nil, err
	}
	return c, nil
}

func (l *link) open() (io.ReadWriteCloser, error) {
	if l.Mode == "quic" {
		return l.openQUIC()
	}
	if !strings.Contains(l.Mode, "-") {
		return l.dial()
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.session == nil || l.session.IsClosed() || l.current.disconnected.Load() {
		if l.session != nil {
			l.session.Close()
			l.session = nil
		}
		wire, err := l.dial()
		if err != nil {
			return nil, err
		}
		l.current = &tracked{Conn: wire}
		if strings.HasSuffix(l.Mode, "-smux") {
			l.session, err = smux.Client(l.current, l.smuxConfig())
		} else {
			l.session, err = yamux.Client(l.current, l.yamuxConfig())
		}
		if err != nil {
			wire.Close()
			l.session = nil
			return nil, err
		}
	}
	switch s := l.session.(type) {
	case *smux.Session:
		return s.OpenStream()
	case *yamux.Session:
		return s.Open()
	}
	return nil, errors.New("bad session")
}

// Use length-prefixed chunks and explicit EOF to preserve TCP half closes
// across both WebSocket and multiplexed streams.
func (l *link) relay(local net.Conn, wire io.ReadWriteCloser) {
	defer local.Close()
	defer wire.Close()
	done := make(chan error, 2)
	go func() {
		size := 32768
		if p, ok := presets[l.Performance]; ok {
			size = p.chunk
		}
		buf := make([]byte, size)
		for {
			n, err := local.Read(buf[2:])
			if n > 0 {
				buf[0], buf[1] = byte(n>>8), byte(n)
				if _, e := wire.Write(buf[:n+2]); e != nil {
					done <- e
					return
				}
			}
			if err != nil {
				if err == io.EOF {
					_, err = wire.Write([]byte{0, 0})
				}
				done <- err
				return
			}
		}
	}()
	go func() {
		var h [2]byte
		buf := make([]byte, 65536)
		for {
			if _, err := io.ReadFull(wire, h[:]); err != nil {
				done <- err
				return
			}
			n := int(h[0])*256 + int(h[1])
			if n == 0 {
				if tcp, ok := local.(*net.TCPConn); ok {
					tcp.CloseWrite()
				}
				done <- nil
				return
			}
			if _, err := io.ReadFull(wire, buf[:n]); err != nil {
				done <- err
				return
			}
			if _, err := local.Write(buf[:n]); err != nil {
				done <- err
				return
			}
		}
	}()
	if <-done == nil {
		<-done
	}
}

func (l *link) deliver(w io.ReadWriteCloser) {
	if l.Reverse && (l.Mode == "quic" || strings.Contains(l.Mode, "-")) {
		var cmd [1]byte
		if _, err := io.ReadFull(w, cmd[:]); err != nil || cmd[0] != 1 {
			w.Close()
			return
		}
	}
	port := l.Port
	if len(l.Ports) > 0 {
		var id [1]byte
		if _, err := io.ReadFull(w, id[:]); err != nil || int(id[0]) >= len(l.Ports) {
			w.Close()
			return
		}
		port = l.Ports[id[0]]
	}
	target, err := net.DialTimeout("tcp4", local(port), 5*time.Second)
	if err != nil {
		w.Close()
		return
	}
	l.relay(target, w)
}

func (l *link) serve(w net.Conn) {
	defer w.Close()
	if l.Reverse && !l.Source {
		l.receiveReverse(w)
		return
	}
	if !strings.Contains(l.Mode, "-") {
		l.deliver(w)
		return
	}
	var accept func() (net.Conn, error)
	if strings.HasSuffix(l.Mode, "-smux") {
		s, err := smux.Server(w, l.smuxConfig())
		if err != nil {
			return
		}
		defer s.Close()
		accept = func() (net.Conn, error) { return s.AcceptStream() }
	} else {
		s, err := yamux.Server(w, l.yamuxConfig())
		if err != nil {
			return
		}
		defer s.Close()
		accept = s.Accept
	}
	for {
		conn, err := accept()
		if err != nil {
			return
		}
		go l.deliver(conn)
	}
}

type restricted struct {
	net.Listener
	peer string
}

func (r restricted) Accept() (net.Conn, error) {
	for {
		c, err := r.Listener.Accept()
		if err != nil {
			return nil, err
		}
		if c.RemoteAddr().(*net.TCPAddr).IP.String() == r.peer {
			return c, nil
		}
		c.Close()
	}
}

func ready() error {
	if path := os.Getenv("NOTIFY_SOCKET"); path != "" {
		sock, err := net.DialUnix("unixgram", nil, &net.UnixAddr{Name: path, Net: "unixgram"})
		if err != nil {
			return err
		}
		_, err = sock.Write([]byte("READY=1"))
		sock.Close()
		if err != nil {
			return err
		}
	}
	return nil
}
func (l *link) run() error {
	if l.Mode == "tun" {
		return l.runTUN()
	}
	if l.Reverse {
		if l.Source {
			return l.reverseDialer()
		}
		if err := l.acceptLocal(); err != nil {
			return err
		}
	}
	if l.Mode == "quic" && !l.Source {
		return l.receiveQUIC()
	}
	if l.Source {
		if err := l.acceptLocal(); err != nil {
			return err
		}
		if err := ready(); err != nil {
			return err
		}
		for c := range l.pending {
			go func() {
				w, e := l.open()
				if e != nil {
					c.Close()
					return
				}
				l.forward(c, w)
			}()
		}
	}
	ln, err := net.Listen("tcp4", l.Address)
	if err != nil {
		return err
	}
	defer ln.Close()
	if err = ready(); err != nil {
		return err
	}
	tlsListener := tls.NewListener(restricted{ln, l.Peer}, l.security)
	if strings.HasPrefix(l.Mode, "ws") {
		srv := http.Server{ReadHeaderTimeout: 6 * time.Second, MaxHeaderBytes: 8192, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path != "/service" {
				http.NotFound(w, r)
				return
			}
			ws, e := websocket.Accept(w, r, nil)
			if e == nil {
				l.serve(websocket.NetConn(context.Background(), ws, websocket.MessageBinary))
			}
		})}
		return srv.Serve(tlsListener)
	}
	for {
		c, err := tlsListener.Accept()
		if err != nil {
			return err
		}
		go func() {
			c.SetDeadline(time.Now().Add(6 * time.Second))
			if c.(*tls.Conn).Handshake() != nil {
				c.Close()
				return
			}
			c.SetDeadline(time.Time{})
			l.serve(c)
		}()
	}
}
func main() {
	l, err := load(os.Getenv("CREDENTIALS_DIRECTORY"))
	if err != nil {
		log.Fatal(err)
	}
	log.Fatal(l.run())
}
