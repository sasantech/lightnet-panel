#!/bin/sh
set -eu
docker run --rm --network none --read-only --tmpfs /tmp:exec --cap-drop ALL --security-opt=no-new-privileges --user 10001 -e HOME=/tmp -v "$PWD:/app:ro" lightnet-test-ssh:1 python -m unittest discover -s tests -t . -v
