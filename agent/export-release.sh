#!/bin/sh
# Extract only the three public assets from the final personal release image.
set -eu
image=${1:?personal image}
out=${2:?empty output directory}
mkdir "$out"
container=$(docker create --pull never --network none "$image")
trap 'docker rm "$container" >/dev/null' EXIT
for mapping in github-install.sh:github-install.sh lightnet-agent:linux-amd64 controller.pyz:controller; do
    docker cp "$container:/app/agent/${mapping%:*}" "$out/${mapping#*:}"
done
docker run --rm --pull never --network none --read-only "$image" cat /app/agent/release.json |
python3 -c '
import hashlib,json,sys
from pathlib import Path
out=Path(sys.argv[1])
info=json.load(sys.stdin)
script=(out/"github-install.sh").read_bytes()
assert hashlib.sha256(script).hexdigest()==info["sha"]
assert info["base"].encode() in script
for name in ("linux-amd64","controller"):
    assert hashlib.sha256((out/name).read_bytes()).hexdigest().encode() in script
print(info["base"])
' "$out"
