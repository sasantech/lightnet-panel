#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(id -u)" = 0
test -x ./lightnet-link
install -d -m 700 /etc/lightnet-links
install -d -m 755 /usr/local/libexec
install -m 755 lightnet-link /usr/local/libexec/lightnet-link
install -m 700 control.py /usr/local/libexec/lightnet-control
install -m 644 lightnet-link@.service /etc/systemd/system/
install -m 755 backpack_exec.py /usr/local/libexec/lightnet-backpack
install -m 644 lightnet-bpnet@.service lightnet-bpraw@.service lightnet-bpl3@.service /etc/systemd/system/
install -m 644 lightnet-backpack@.service /etc/systemd/system/
install -m 644 lightnet-tun@.service /etc/systemd/system/
install -m 700 native.py /usr/local/libexec/lightnet-native
install -m 644 lightnet-native@.service /etc/systemd/system/
systemctl daemon-reload
