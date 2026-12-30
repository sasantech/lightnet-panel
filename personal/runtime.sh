#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.24/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 64e428a6ba1aa6573137db5b07d270219b0e0680a694574ec8c89e3d347ac0fb "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.24 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
