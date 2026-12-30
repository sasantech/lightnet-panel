#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
case "$PWD" in /srv/lightnet-panel|/srv/lightnet-panel-new) ;; *) echo 'Unexpected installation directory'; exit 1 ;; esac
unit=/etc/systemd/system/lightnet-updater.service
if [ "$1" = remove ]; then
    sh personal/backup-service.sh remove
    if [ -f "$unit" ]; then
        systemctl disable --now lightnet-updater.service
        rm -- "$unit"
        systemctl daemon-reload
    fi
    exit 0
fi
[ "$1" = install ]
cat >"$unit" <<UNIT
[Unit]
Description=Lightnet Panel update helper
After=docker.service network-online.target
[Service]
Type=simple
WorkingDirectory=$PWD
ExecStart=/usr/bin/python3 -I $PWD/personal/updater.py
RuntimeDirectory=lightnet-updater
RuntimeDirectoryPreserve=yes
Restart=on-failure
PrivateTmp=yes
NoNewPrivileges=yes
Environment=GIT_TERMINAL_PROMPT=0
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable lightnet-updater.service
systemctl restart lightnet-updater.service
