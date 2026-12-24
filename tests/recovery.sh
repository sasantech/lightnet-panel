#!/bin/sh
set -eu
project="lightnet-recovery-$(cat /proc/sys/kernel/random/uuid)"
recovery_compose() {
  docker compose -p "$project" -f tests/compose.yaml "$@"
}
trap 'recovery_compose down --volumes --rmi local' EXIT
recovery_compose run --build --rm -T recovery
