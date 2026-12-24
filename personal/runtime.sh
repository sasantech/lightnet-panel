#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.0/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' fab2049d127692ba671a707b977cc4486fcc3b7be97a139468f6145b7d0fd69d "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.0 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
