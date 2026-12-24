#!/bin/sh
# Fresh systemd host. Never uninstall a conflicting container runtime.
set -eu
[ "$(id -u)" = 0 ] && [ "$(uname -m)" = x86_64 ] || { echo 'Requires Linux x86_64 and root'; exit 1; }
. /etc/os-release
case "$ID" in ubuntu|debian) ;; *) echo 'Requires Ubuntu or Debian'; exit 1;; esac
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-remove ca-certificates curl python3 iproute2
available() {
    LC_ALL=C apt-cache policy "$1" | grep -Eq 'Candidate: [0-9]'
}
if ! docker compose version >/dev/null 2>&1; then
    # A fresh Ubuntu host can use the distro's signed packages directly.
    if [ "$ID" = ubuntu ] && ! command -v docker >/dev/null 2>&1 &&
       available docker.io && available docker-compose-v2 && available docker-buildx; then
        echo 'Installing Docker, Compose and Buildx from Ubuntu repositories'
        apt-get install -y --no-remove docker.io docker-compose-v2 docker-buildx
    elif dpkg-query -W -f='${Status}' docker.io 2>/dev/null | grep -q 'install ok installed'; then
        if available docker-compose-v2; then
            apt-get install -y --no-remove docker-compose-v2
        elif apt-cache show docker-compose 2>/dev/null | grep -q '^Version: 2\.'; then
            apt-get install -y --no-remove docker-compose
        else
            echo 'Existing docker.io requires Compose v2. No runtime was removed.'
            exit 1
        fi
    else
        if ! available docker-compose-plugin; then
            base="https://download.docker.com/linux/$ID"
            key=/etc/apt/keyrings/lightnet-docker.asc
            source=/etc/apt/sources.list.d/lightnet-docker.list
            install -d -m 0755 /etc/apt/keyrings
            tmp=$(mktemp)
            trap 'rm -f "$tmp"' EXIT
            curl -fsSL --retry 3 "$base/gpg" -o "$tmp"
            install -m 0644 "$tmp" "$key"
            printf 'deb [arch=amd64 signed-by=%s] %s %s stable\n' "$key" "$base" "${VERSION_CODENAME:?}" > "$source"
            chmod 0644 "$source"
            apt-get update
        fi
        if command -v docker >/dev/null; then
            apt-get install -y --no-remove docker-compose-plugin docker-buildx-plugin
        else
            apt-get install -y --no-remove docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
        fi
    fi
fi
docker compose version
docker info >/dev/null 2>&1 || systemctl enable --now docker
docker info >/dev/null
