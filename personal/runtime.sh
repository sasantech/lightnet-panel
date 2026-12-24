#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/images-saved-ssh-v1/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 8bdf0e083bdc104c04f8dba21a012cb2c5149a1e77612840db34ad831bf42f57 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:saved-ssh-v1 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
