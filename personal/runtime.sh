#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading Linux amd64 runtime from GitHub Releases (176 MiB)'
curl -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/runtime-v1/runtime-amd64.tar.gz -o "$tmp"
printf '%s  %s\n' 5eeb6bc90496d825c09ecaf2812245443f1fa35fd7e61bda31a21ee9f5ae3f03 "$tmp" | sha256sum -c -
docker load -i "$tmp"
docker image inspect lightnet-local/runtime:1 lightnet-local/nginx:1 lightnet-local/certbot:1 >/dev/null
touch .local-runtime
