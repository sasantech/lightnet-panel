#!/bin/bash
# Run as root against the built image. Only a disposable directory is mounted.
set -euo pipefail
base=$PWD
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
umask 077
prepare(){ python3 -I "$base/personal/engine_access.py"; }
check_image(){
    docker run --pull never --rm --network none --read-only --cap-drop ALL --group-add 10001 \
      -v "$tmp/engines:/opt/lightnet/bin:ro" "$1" python -B -c '
import os,sys,links
from pathlib import Path
assert os.geteuid()==10001
assert links.engine_bytes("lightnet-link")
folder=Path("/opt/lightnet/bin")
if sys.argv[1]=="locked":
    try: (folder/"backpack").read_bytes()
    except PermissionError: pass
    else: raise AssertionError("Expected locked mount")
else:
    assert not os.access(folder,os.W_OK)
    if sys.argv[1]=="upgrade":
        assert (folder/"backpack").read_bytes()==b"fixture"
    else:
        assert not (folder/"backpack").exists()
' "$2"
}
prepare
check_image "$1" fresh
chmod 700 engines
printf fixture > engines/backpack
chgrp 0 engines/backpack
check_image "$1" locked
prepare
prepare
check_image "$1" upgrade
touch unrelated
ln -s ../unrelated engines/lightnet-link
if prepare 2>/dev/null; then exit 1; fi
test "$(stat -c %a unrelated)" = 600
echo 'Fresh, locked, repaired, repeat and symlink checks passed'
