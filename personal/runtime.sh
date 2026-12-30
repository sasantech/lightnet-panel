#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.22/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 5b7185d63abe81446d3392c2710499e6e1754d3c38c7b6e0ab95bb662f21cd07 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.22 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
