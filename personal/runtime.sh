#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# Both fresh installs and the previous release’s updater invoke this script.
stage() {
    if [ -n "${LIGHTNET_PROGRESS:-}" ]; then printf '%s\n' "$1" >>"$LIGHTNET_PROGRESS"; fi
}
# Older web helpers stay resident after replacing their source. Restart only
# after the old installer releases its lock, never from inside its own unit.
if [ -z "${LIGHTNET_PROGRESS:-}" ] && [ -n "${INVOCATION_ID:-}" ] && grep -q '/lightnet-updater.service$' /proc/self/cgroup; then
    systemd-run --collect --on-active=5s /usr/bin/flock -w 1900 /run/lightnet-maintenance.lock /usr/bin/systemctl restart lightnet-updater.service
fi
stage engines
python3 -I personal/engine_access.py
python3 -I personal/backpack.py
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
echo 'Downloading prebuilt Linux amd64 images from GitHub Releases (180 MiB)'
stage download
fetch() {
    if [ -n "${LIGHTNET_PROGRESS:-}" ]; then
        python3 -I personal/download.py "$@"
    else
        curl "$@"
    fi
}
fetch -fL --retry 3 --proto '=https' --proto-redir '=https' https://github.com/sasantech/lightnet-panel/releases/download/v1.2.43/lightnet-amd64.tar.gz -o "$tmp"
stage verify
printf '%s  %s\n' bf513770e70a478f1c40d2b22a0f034c654634f6480c3ef9cb9bd0fc76f94244 "$tmp" | sha256sum -c -
stage install
docker load -i "$tmp"
docker image inspect localhost/lightnet/panel:1.2.43 localhost/lightnet/nginx:1 localhost/lightnet/certbot:1 >/dev/null
sh personal/backup-service.sh install
