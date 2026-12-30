#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.12/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' d9f1b7e782c40d16744ea02ba04482ccac7a8596437532256e08c8cd37172c2d "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.12 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
