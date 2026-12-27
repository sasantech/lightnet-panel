#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker run --rm -e CGO_ENABLED=0 -v "$PWD:/src" -w /src \
  golang@sha256:1ae0735f00daffa3aaf1363a5184c0d2dc55c78e3db4ec70241cdac97bf84b59 \
  sh -ec 'cd service && go mod download && go mod verify && go vet . && go build -mod=readonly -trimpath -ldflags="-s -w" -o lightnet-link .'
tar -C service -czf lightnet-service-amd64.tar.gz lightnet-link control.py backpack_exec.py lightnet-bpnet@.service lightnet-bpraw@.service lightnet-bpl3@.service lightnet-backpack@.service native.py lightnet-native@.service install.sh lightnet-link@.service lightnet-tun@.service README.md
