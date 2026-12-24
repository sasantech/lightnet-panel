# Transport checks

The active catalog is inventory.TUNNEL_CATALOG. The selector, trial list,
validation and start preview use its stable identifiers. Temporary pairs and
persistent services both consume links.credentials. Labels XTCPMux and XWSMux
identify the second multiplexer in Lightnet (Yamux over TLS and WSS respectively).
TCPMux and WSSMux use SMUX. These are independent implementations without a
Premium interoperability claim. Existing records keep their transport IDs.

The backhaul test uses service/lightnet-link, packaged in the personal image.
The older lightnet_probe source is historical and is no longer selected.
Backpack uses the operator-supplied executable. After rebuilding any engine,
review its SHA-256 against the allowed values in bench_worker.py and, for
Backpack, service/control.py. Unknown builds fail closed.

Run isolated verification from the repository root with
`sh tests/bench_isolated.sh benchmark/service/lightnet-link` and
`sh tests/bench_isolated.sh /path/to/backpack`.
The worker creates fresh credentials, a temporary working directory and
loopback endpoints for the transfer. Real temporary tests require verified
SSH and port filtering on the listening host. Direct backhaul listens on the
destination. Reverse backhaul and Backpack listen on the source. QUIC uses UDP. Other trials use TCP.
Tests download 1 MiB and report median application RTT. TUN requires an
active link with a verified private route and is never started implicitly.
