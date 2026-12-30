#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.26/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 25306f652349bed3933f5f656690a06b3e43181efcbe18b7c21a5f220ee91ac9 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.26 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
