#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.4/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' fca6d5bd7d8905a37ba455dc6b9bc89fbfa21c472002ed63fdd817574b679d06 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.4 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
