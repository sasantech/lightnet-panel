# Lightnet fixed-service transport for Linux amd64

Confirmed Start and Restart check both servers over verified root SSH.
Each needs Linux x86-64, Python 3 and systemd. The panel compares SHA-256
digests and permissions against its bundled release and sends only missing
or different files. This is release synchronization, so a custom or newer
binary at a managed path may also be replaced. The helper stages changes,
verifies content, replaces files atomically and reloads systemd on change.
A failed replacement or reload rolls back files on that host. If the second
host fails, the first may retain the updated files. Other units are not
restarted. Save, Status and Stop do not run the installer.

For manual setup, build with `sh benchmark/service/package.sh`. On each managed host, use a root-owned
directory to unpack the trusted archive and run `sh install.sh` as root. The
installer registers the templates and control helper without starting a service.
Requires systemd with LoadCredential support, Python 3 and a verified SSH
account with permission to execute the root-only helper. The installer does
not change SSH, firewall, DNS, routes or other services.

The panel creates one systemd instance per profile ID on each host. Start
enables both units across reboots. Stop disables them. Restart stops both
and generates new credentials. Host credentials live under /etc/lightnet-links
and are excluded from backups. Restoring a backup never starts either unit.
Use Check status before starting a restored profile. If the panel is unavailable,
stop the exact instance on both machines with
`systemctl disable --now lightnet-link@PROFILE_ID.service`, replacing PROFILE_ID
with the 24-character ID in the panel. Use the template for the selected mode.

## Connection direction

Newly saved profiles bind forwarded ports to the source inventory IPv4 address.
The address must be assigned to that host. There is no wildcard fallback.
Temporary tests and older profiles retain loopback binding. To migrate a
profile, stop it, review and save it in Edit, then start it. Check access
controls before exposing services. Destination targets still use loopback.
Direct makes the source initiate the transport to the destination.
Reverse makes the destination initiate the transport to the source.
Use the current helper and engine on both hosts for Reverse. Old Lightnet
profiles default to Direct. Original Backpack profiles use Reverse.

For Lightnet, the listening end checks the peer IPv4 address and both
ends authenticate with per-profile TLS certificates. Restart before
expiry to rotate the one-year certificates. Allow only the connecting
host's IP on the listener port in advance. QUIC uses UDP. TCP and WSS,
including their multiplexed variants, use TCP. Permanent starts do not
change firewall rules. Status reflects the local service processes.
Verify data transfer through the source forward separately.

## Point-to-point IPv4

TUN over TCP or QUIC uses lightnet-tun@PROFILE_ID.service and requires
Linux /dev/net/tun and iproute2. Reserve a unique port and unused private
IPv4 addresses on both machines. Direct and Reverse determine which end
listens. The selected source and destination retain their inner addresses.
The nonpersistent lnPORT interface carries only point-to-point packets.
Stop closes the descriptor and removes the interface.

GRE (IP protocol 47) and IPIP (IP protocol 4) require kernel support and
iproute2. They use lightnet-native@PROFILE_ID.service with no transport
port or connection direction. They provide no encryption or authentication.
Use a protected path with appropriate filtering. A peer /32 route is not
access control. Stop removes the owned interface and peer route.

Test TUN measures a 1 MiB download and five application round trips over
the existing private route. It needs Python 3, iproute2 and permission to
bind sockets to the interface. An ephemeral TCP listener binds to the
destination's private address and device only. If ping is installed and
permitted, the report also includes ICMP latency. The test makes no
firewall changes.

## Backpack

The panel installer caches verified [Backpack 2.1.0](https://github.com/AminMGMT/BackPack/releases/tag/v2.1.0) and its Linux amd64 companions. Start and Restart provision the versioned binary at `/opt/lightnet/bin/backpack-2.1.0` on both verified endpoints. Native and Xray dependencies are selected per role. The old binary remains available to pre-upgrade instances. The standalone service package contains templates and the launcher only.

The default service runs as a dynamic user. Kernel and packet modes have separate units with restricted capabilities and need kernel support. PCK and SNI can manage firewall rules. GRE, IP6GRE, FOU-GRE, XGRE, GUE-IPIP, IPIP and SIT carry unencrypted traffic. Limit listeners to the peer. Status shows service state, not measured throughput. Undirected kernel links use host routes only. Test these links after starting, using an unused private address pair. A live PCK or reverse XDI probe needs the first mapped destination port to be free.

## Multiple forwards

Port Forward accepts comma-separated source ports, source=target pairs,
inclusive ranges and equal-length range mappings. For example
`8080,8081=9081,8100-8102,8200-8202=9200-9202` uses eight source listeners.
Use unique source ports from 1024 through 65535, up to 256 per profile.
Each Lightnet stream selects an index into the configured target list.
Multi-port profiles require the updated helper and engine on both hosts.
Single-port profiles retain the original stream format. For isolated
verification run `sh tests/multi_isolated.sh /path/to/backpack`.
