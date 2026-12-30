package main

import (
	"time"

	"github.com/hashicorp/yamux"
	"github.com/quic-go/quic-go"
	"github.com/xtaci/smux"
)

// Values are local limits. Never change framing, TLS or the mux wire version.
type tuning struct {
	chunk, frame, receive, stream, queue int
	heartbeat                            time.Duration
}

const mib = 1 << 20

var presets = map[string]tuning{
	"balance":    {16 << 10, 16 << 10, 4 * mib, 256 << 10, 512, 10 * time.Second},
	"turbo":      {32 << 10, 32 << 10, 8 * mib, mib, 1024, 5 * time.Second},
	"aggressive": {64 << 10, 65535, 16 * mib, 2 * mib, 2048, 3 * time.Second},
}

func (l *link) smuxConfig() *smux.Config {
	c := smux.DefaultConfig()
	if p, ok := presets[l.Performance]; ok {
		c.MaxFrameSize = p.frame
		c.MaxReceiveBuffer = p.receive
		c.KeepAliveInterval = p.heartbeat
	}
	return c
}

func (l *link) yamuxConfig() *yamux.Config {
	c := yamux.DefaultConfig()
	if p, ok := presets[l.Performance]; ok {
		c.MaxStreamWindowSize = uint32(p.stream)
		c.KeepAliveInterval = p.heartbeat
	}
	return c
}

func (l *link) quicConfig(c *quic.Config) *quic.Config {
	if p, ok := presets[l.Performance]; ok {
		c.KeepAlivePeriod = p.heartbeat
		c.InitialStreamReceiveWindow = uint64(p.stream)
		c.MaxStreamReceiveWindow = uint64(p.receive)
		c.InitialConnectionReceiveWindow = uint64(2 * p.stream)
		c.MaxConnectionReceiveWindow = uint64(2 * p.receive)
	}
	return c
}

func (l *link) heartbeat() time.Duration {
	if p, ok := presets[l.Performance]; ok {
		return p.heartbeat
	}
	return 5 * time.Second
}
