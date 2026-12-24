#!/bin/sh
set -eu
binary=$(realpath "$1")
test -f "$binary"
engine=backpack
if [ "$(basename "$binary")" = lightnet-link ]; then engine=lightnet-link; fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
install -m 755 "$binary" "$tmp/$engine"
docker run --rm --network none --read-only --tmpfs /tmp:mode=1777 --pids-limit 60 \
  --memory 256m --cpus=1 --cap-drop ALL --security-opt=no-new-privileges --user 10001 \
  -v "$tmp/$engine:/opt/lightnet/bin/$engine:ro" -v "$PWD:/app:ro" -e PYTHONPATH=/app \
  lightnet-test-ssh:1 python /app/tests/bench_isolated.py
