#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec docker compose -p lightnet-private -f compose.personal.yaml -f personal/public.yaml -f personal/runtime.yaml --profile https --profile issue "$@"
