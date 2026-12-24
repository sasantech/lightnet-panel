#!/bin/sh
set -eu
project=lightnet-check-$(cat /proc/sys/kernel/random/uuid)
dc() {
  docker compose -p "$project" -f compose.personal.yaml -f personal/check.yaml --profile '*' "$@"
}
trap 'dc down -v --rmi local' EXIT
dc run --rm --no-deps -T --entrypoint python issuer /config/test_cert.py
dc up -d --wait --wait-timeout 35 --build web
dc exec -T app python /config/check.py
