#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
case "$PWD" in /srv/lightnet-panel|/srv/lightnet-panel-new) ;; *) exit 1 ;; esac
unit=/etc/systemd/system/lightnet-backup
if [ "$1" = remove ]; then
    if [ -f "$unit.socket" ]; then
        systemctl disable --now lightnet-backup.socket
        rm -f "$unit.socket" "$unit@.service"
        systemctl daemon-reload
    fi
    exit 0
fi
[ "$1" = install ]
cat >"$unit.socket" <<'UNIT'
[Socket]
ListenStream=/run/lightnet-updater/backups.sock
Accept=yes
# UID 10001 belongs to the container and need not exist in host NSS.
ExecStartPost=/usr/bin/chown 10001:10001 /run/lightnet-updater/backups.sock
SocketMode=0600
RemoveOnStop=yes
[Install]
WantedBy=sockets.target
UNIT
cat >"$unit@.service" <<UNIT
[Service]
ExecStart=/usr/bin/python3 -I -B $PWD/personal/backup_access.py
StandardInput=socket
StandardOutput=socket
StandardError=null
RuntimeMaxSec=120
NoNewPrivileges=yes
PrivateNetwork=yes
PrivateTmp=yes
ProtectHome=yes
ProtectSystem=strict
ReadWritePaths=-/var/backups/lightnet-panel
CapabilityBoundingSet=
UNIT
systemctl daemon-reload
if systemctl is-failed --quiet lightnet-backup.socket; then
    systemctl reset-failed lightnet-backup.socket
fi
systemctl enable --now lightnet-backup.socket
socket=/run/lightnet-updater/backups.sock
if [ ! -S "$socket" ] || [ "$(stat -c '%u:%g:%a' "$socket")" != 10001:10001:600 ]; then
    # Older, already listening units can retain the original socket ownership.
    systemctl restart lightnet-backup.socket
fi
systemctl is-active --quiet lightnet-backup.socket
[ -S "$socket" ] && [ "$(stat -c '%u:%g:%a' "$socket")" = 10001:10001:600 ]
