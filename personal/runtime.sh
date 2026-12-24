#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/images-ca200d8/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' d415d7ca8a4216abe20a73e4f9b32f143d8b86f05c78446ed516cf028ff33b99 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:ca200d8 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
