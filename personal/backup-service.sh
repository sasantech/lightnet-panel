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
SocketUser=10001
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
systemctl enable --now lightnet-backup.socket
