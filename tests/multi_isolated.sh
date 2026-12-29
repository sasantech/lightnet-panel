#!/bin/sh
set -eu
test -f "$1"
docker run --rm --network none --add-host lightnet.invalid:127.0.0.1 --read-only --tmpfs /tmp:exec --cap-drop ALL --security-opt=no-new-privileges --user 10001 -e PYTHONPATH=/app -v "$PWD:/app:ro" -v "${2:?Verified helper directory}:/helpers:ro" -v "$(realpath "$1"):/bp:ro" lightnet-test-ssh:1 sh -ec 'cp benchmark/service/lightnet-link /tmp/link; cp /bp /tmp/backpack; chmod 755 /tmp/backpack; python tests/multi_isolated.py'
