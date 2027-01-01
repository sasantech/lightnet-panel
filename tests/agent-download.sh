#!/bin/bash
# Run in the disposable personal image, with no network and no panel.
set -euo pipefail
tmp=$(mktemp -d)
export PATH="$tmp:$PATH"
cat > "$tmp/curl" <<'STUB'
#!/bin/bash
set -eu
while [[ $# -gt 3 ]]; do shift; done
[[ $2 == -o ]]
case $1 in
  https://github.com/sasantech/lightnet-panel/releases/download/v1.3.3/linux-amd64) cp /app/agent/lightnet-agent "$3";;
  https://github.com/sasantech/lightnet-panel/releases/download/v1.3.3/controller) cp /app/agent/controller.pyz "$3";;
  *) exit 88;;
esac
if [[ $1 == */${CORRUPT:-none} ]]; then echo damaged >> "$3"; fi
STUB
chmod +x "$tmp/curl"
check() { bash /app/agent/github-install.sh --check-download https://unreachable.invalid --tunnels </dev/null; }
check
for name in linux-amd64 controller; do
    export CORRUPT=$name
    if check >"$tmp/out" 2>&1; then exit 1; fi
    grep -q FAILED "$tmp/out"
done
echo 'PASS: rejected modified agent and controller'
