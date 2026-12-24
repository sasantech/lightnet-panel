#!/bin/sh
set -eu
test -x benchmark/service/lightnet-link
docker run --rm --network none --read-only --tmpfs /tmp:exec --cap-drop ALL \
    --security-opt=no-new-privileges --user 10001 -e PYTHONPATH=/app -v "$PWD:/app:ro" \
    lightnet-test-ssh:1 sh -c 'cp benchmark/service/lightnet-link /tmp/link && python tests/link_isolated.py'
