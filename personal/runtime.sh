#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.1.5/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 468bc1968b76c8f58db8ee73a7d217fd0f39884cfdf89b98389008b30ff1980c "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.1.5 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
