#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.11/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 90765942a4cf0c69c82e9904995bd1b33e561a350e849d0f7f3212fefa96037f "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.11 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
