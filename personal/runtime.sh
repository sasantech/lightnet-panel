#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.1.7/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 8eca607f091ff0b0cfbf4a1b0947aa98c6ded0837fad322437a6273b5b4f6e02 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.1.7 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
