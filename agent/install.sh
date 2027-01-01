#!/bin/bash
set -euo pipefail
umask 077
if [[ $EUID != 0 || $(uname -sm) != "Linux x86_64" || ! -d /run/systemd/system ]] || (( $(systemctl --version | awk 'NR==1 {print $2}') < 247 )); then
    echo 'Requires root, Linux x86_64 and systemd 247 or newer.' >&2
    exit 1
fi
panel=$1
shift
args=()
if [[ $# != 0 ]]; then
    [[ $# == 2 && $1 == --local-ssh && $2 =~ ^[1-9][0-9]{0,4}$ ]]
    args=("$2")
    echo "Enabling authenticated SSH access to local port $2 via Lightnet Agent."
fi
[[ $panel == https://* ]]
read -r code
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsS --proto '=https' --max-time 120 "$panel/agent/linux-amd64" -o "$tmp/agent"
printf '%s  %s\n' '@SHA256@' "$tmp/agent" | sha256sum --check -
chmod 700 "$tmp/agent"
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
install -D -m 755 "$tmp/agent" /usr/local/bin/lightnet-agent
install -D -m 600 "$tmp/connection" /etc/lightnet-agent/connection
install -m 644 "$tmp/unit" /etc/systemd/system/lightnet-agent.service
systemctl daemon-reload
systemctl enable lightnet-agent.service
systemctl restart lightnet-agent.service
echo 'Lightnet Agent paired. Check Servers in your panel for the first sample.'
