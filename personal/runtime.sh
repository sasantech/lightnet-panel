#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.6/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' b462eeae1021b366e854ce64fa80f6a6218cdb8adcb897867a38ccd653dd756b "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.6 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
