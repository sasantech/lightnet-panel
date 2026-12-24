#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.2/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' e36f893e4dc7a226d3ff4c75fc19c208451619f6c099cac64b76b9c3ba4a421e "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.2 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
