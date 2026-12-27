#!/bin/sh
set -eu
assets=$(realpath "${1:?Directory containing verified panel assets}")
docker run --rm --network none --add-host lightnet.invalid:127.0.0.1 --read-only \
  --tmpfs /tmp:exec,mode=1777,size=480m --memory 1g --cap-drop ALL \
  --security-opt=no-new-privileges --user 10001 --group-add 10001 \
  -e PYTHONPATH=/app -e HOME=/tmp -v "$assets:/opt/lightnet/bin:ro" \
  -v "$PWD:/app:ro" lightnet-test-ssh:1 python /app/tests/cache_isolated.py
