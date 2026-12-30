package main

import (
	"testing"
	"time"

	"github.com/hashicorp/yamux"
	"github.com/quic-go/quic-go"
	"github.com/xtaci/smux"
)

func TestTuning(t *testing.T) {
	for i, name := range []string{"balance", "turbo", "aggressive"} {
		t.Run(name, func(t *testing.T) {
			l := link{Config: Config{Performance: name}}
			p := presets[name]
			s, y, q := l.smuxConfig(), l.yamuxConfig(), l.quicConfig(&quic.Config{MaxIncomingStreams: 1})
			if smux.VerifyConfig(s) != nil || s.Version != 1 || s.MaxReceiveBuffer != 4*mib<<i || s.MaxFrameSize != []int{16384, 32768, 65535}[i] {
				t.Fatal("invalid SMUX settings")
			}
			if yamux.VerifyConfig(y) != nil || y.MaxStreamWindowSize != []uint32{256 << 10, mib, 2 * mib}[i] {
				t.Fatal("invalid Yamux settings")
			}
			if q.MaxIncomingStreams != 1 || q.MaxStreamReceiveWindow != uint64(p.receive) || q.MaxConnectionReceiveWindow != 2*q.MaxStreamReceiveWindow {
				t.Fatal("invalid QUIC settings")
			}
			if p.chunk != 16384<<i || p.chunk-2 > 65535 || p.queue != 512<<i {
				t.Fatal("invalid chunk or queue size")
			}
			interval := []time.Duration{10, 5, 3}[i] * time.Second
			if l.heartbeat() != interval || q.KeepAlivePeriod != interval || s.KeepAliveInterval != interval || y.KeepAliveInterval != interval {
				t.Fatal("incorrect heartbeat")
			}
		})
	}
}

func TestDefaultTuning(t *testing.T) {
	for _, name := range []string{"", "auto"} {
		l := link{Config: Config{Performance: name}}
		if l.smuxConfig().MaxReceiveBuffer != smux.DefaultConfig().MaxReceiveBuffer ||
			l.yamuxConfig().MaxStreamWindowSize != yamux.DefaultConfig().MaxStreamWindowSize ||
			l.quicConfig(&quic.Config{}).MaxConnectionReceiveWindow != 0 {
			t.Fatal("defaults changed")
		}
	}
}
