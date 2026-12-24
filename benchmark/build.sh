#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker run --rm -e CGO_ENABLED=0 -v "$PWD:/src" -w /src \
  golang@sha256:1ae0735f00daffa3aaf1363a5184c0d2dc55c78e3db4ec70241cdac97bf84b59 \
  sh -ec 'go mod verify && go vet ./... && go build -mod=readonly -trimpath -ldflags="-s -w" -o lightnet_probe .'
python3 - <<'PY'
import hashlib,sys
sys.path.insert(0,'..')
from bench_worker import ENGINES
if hashlib.sha256(open('lightnet_probe','rb').read()).hexdigest()!=ENGINES['lightnet_probe']:
    raise SystemExit('Unexpected build digest. Check source, dependencies and architecture.')
PY
