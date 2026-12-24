#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -f .local-runtime ]; then set -- -f personal/runtime.yaml "$@"; fi
exec docker compose -p lightnet-private -f compose.personal.yaml -f personal/public.yaml --profile https --profile issue "$@"
