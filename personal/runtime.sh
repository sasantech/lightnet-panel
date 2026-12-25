#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.5/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' a3da1b691f4343613bbbd5925da88f52f012edacba780049f644d0aaa9f53c2b "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.5 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
