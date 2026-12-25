#!/bin/bash
set -euo pipefail
PANEL_IP=192.0.2.1 sh personal/compose.sh config --format json | python3 -c '
import json,sys
services=json.load(sys.stdin)["services"]
assert len(services)==5
assert "10001" in services["app"]["group_add"]
for service in services.values():
    assert "build" not in service and service["pull_policy"]=="never"
    assert service["image"].startswith("localhost/lightnet/")
'
sh personal/runtime.sh
project=lightnet-images-$(cat /proc/sys/kernel/random/uuid)
override=$(mktemp)
# No host networking or real provider and SSH sockets in this test.
sed '/^  inventory-reader:/,/^  web:/{ /^  web:/!d; }' personal/runtime.yaml > "$override"
dc(){ docker compose -p "$project" -f compose.personal.yaml -f personal/check.yaml -f "$override" --profile '*' "$@"; }
trap 'dc down -v; rm -f "$override"' EXIT
dc run --pull never --rm --no-deps -T --entrypoint python issuer /config/test_cert.py
dc up -d --wait --wait-timeout 60 --pull never --no-build web
dc exec -T app python /config/check.py
