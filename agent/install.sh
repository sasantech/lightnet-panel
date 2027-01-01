#!/bin/bash
set -euo pipefail
umask 077
source_url='@SOURCE@'
check_only=false
if [[ ${1:-} == --check-download ]]; then
    check_only=true
    shift
else
    if [[ $EUID != 0 || $(uname -sm) != "Linux x86_64" || ! -d /run/systemd/system ]] || (( $(systemctl --version | awk 'NR==1 {print $2}') < 247 )); then
        echo 'Requires root, Linux x86_64 and systemd 247 or newer.' >&2
        exit 1
    fi
fi
panel=$1
shift
args=()
if [[ ${1:-} == --local-ssh ]]; then
    [[ $# -ge 2 && $1 == --local-ssh && $2 =~ ^[1-9][0-9]{0,4}$ ]]
    args=("$2")
    echo "Enabling authenticated SSH access to local port $2 via Lightnet Agent."
    shift 2
fi
tunnels=false
if [[ $# == 1 && $1 == --tunnels ]]; then
    tunnels=true
    args+=(--tunnels)
    shift
    if ! $check_only; then
        command -v python3 >/dev/null
        command -v groupadd >/dev/null
        echo 'Enabling Lightnet tunnel management without SSH.'
    fi
fi
[[ $# == 0 ]]
[[ $panel == https://* ]]
if ! $check_only; then read -r code; fi
if [[ $source_url == panel ]]; then source_url="$panel/agent"; fi
download() {
    echo "Downloading $1"
    curl -q -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 8 --max-time 120 --retry 2 --retry-max-time 130 "$source_url/$1" -o "$2" </dev/null || {
        echo "Download failed for $1. Pairing has not started." >&2
        exit 1
    }
}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
download linux-amd64 "$tmp/agent"
printf '%s  %s\n' '@SHA256@' "$tmp/agent" | sha256sum --check -
chmod 700 "$tmp/agent"
if $tunnels; then
    download controller "$tmp/controller.pyz"
    printf '%s  %s\n' '@CONTROLLER@' "$tmp/controller.pyz" | sha256sum --check -
fi
if $check_only; then
    echo 'PASS: downloads and SHA-256 verified. No installation or pairing attempted.'
    exit 0
fi
echo 'Downloads verified. Contacting the panel for pairing...'
printf '%s\n' "$code" | "$tmp/agent" pair "$panel" "${args[@]}" >"$tmp/connection"
unset code
cat >"$tmp/unit" <<'UNIT'
[Unit]
Description=Lightnet Agent (HTTPS monitoring and optional local SSH)
After=network-online.target
Wants=network-online.target

[Service]
DynamicUser=yes
LoadCredential=connection:/etc/lightnet-agent/connection
ExecStart=/usr/local/bin/lightnet-agent
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX

[Install]
WantedBy=multi-user.target
UNIT
if $tunnels; then
    getent group lightnet-tunnels >/dev/null || groupadd --system lightnet-tunnels
    sed -i '/^DynamicUser=yes/a SupplementaryGroups=lightnet-tunnels' "$tmp/unit"
    install -D -m 700 "$tmp/controller.pyz" /usr/local/libexec/lightnet-agent-controller.pyz
    cat >"$tmp/socket" <<'SOCKET'
[Socket]
ListenStream=/run/lightnet-agent-tunnels.sock
SocketMode=0660
SocketGroup=lightnet-tunnels
Accept=yes
MaxConnections=16
TriggerLimitIntervalSec=0
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
SOCKET
    cat >"$tmp/controller" <<'SERVICE'
[Service]
ExecStart=/usr/bin/python3 -I -u /usr/local/libexec/lightnet-agent-controller.pyz
StandardInput=socket
StandardOutput=socket
StandardError=null
NoNewPrivileges=yes
ProtectHome=yes
PrivateTmp=yes
UMask=0077
RuntimeMaxSec=15min
MemoryMax=512M
TasksMax=32
SERVICE
    install -m 644 "$tmp/socket" /etc/systemd/system/lightnet-agent-tunnels.socket
    install -m 644 "$tmp/controller" /etc/systemd/system/lightnet-agent-tunnels@.service
elif [[ -f /etc/systemd/system/lightnet-agent-tunnels.socket ]]; then
    systemctl disable --now lightnet-agent-tunnels.socket
fi
install -D -m 755 "$tmp/agent" /usr/local/bin/lightnet-agent
install -D -m 600 "$tmp/connection" /etc/lightnet-agent/connection
install -m 644 "$tmp/unit" /etc/systemd/system/lightnet-agent.service
systemctl daemon-reload
if $tunnels; then systemctl enable --now lightnet-agent-tunnels.socket; fi
systemctl enable lightnet-agent.service
systemctl restart lightnet-agent.service
echo 'Lightnet Agent paired. Check Servers in your panel for the first sample.'
