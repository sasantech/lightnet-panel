#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.3/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 91ad2be7d3a4a2f0fc0127701d78bd6b4fe3be1aa01eca5cab5618be3fd0979d "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.3 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
