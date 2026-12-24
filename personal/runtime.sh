#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.0.1/lightnet-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 2324b03de09b3a9fe4904d9acb4dedbe6644a8f152182fc8831810955f368d6b "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.0.1 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
