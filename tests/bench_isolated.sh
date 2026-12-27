#!/bin/sh
set -eu
binary=$(realpath "$1")
test -f "$binary"
engine=backpack
if [ "$(basename "$binary")" = lightnet-link ]; then engine=lightnet-link; fi
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
install -m 755 "$binary" "$tmp/$engine"
if [ "$engine" = backpack ]; then
  cp -Lr "${2:?Provide the verified helper directory}" "$tmp/bp210"
else mkdir "$tmp/bp210"; fi
docker run --rm --network none --add-host lightnet.invalid:127.0.0.1 --read-only --tmpfs /tmp:mode=1777 --pids-limit 200 \
  --memory 640m --cpus=1 --cap-drop ALL --security-opt=no-new-privileges --user 10001 \
  -v "$tmp/bp210:/opt/lightnet/bin/bp210:ro" -v "$tmp/$engine:/opt/lightnet/bin/$engine:ro" -v "$tmp/$engine:/opt/lightnet/bin/backpack-2.1.0:ro" -v "$PWD:/app:ro" -e PYTHONPATH=/app \
  lightnet-test-ssh:1 python /app/tests/bench_isolated.py
