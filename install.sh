#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
[ "$(uname -m)" = x86_64 ] || { echo 'Requires Linux x86_64'; exit 1; }
for tool in docker curl python3 ip; do command -v "$tool" >/dev/null || { echo "Missing $tool"; exit 1; }; done
docker compose version >/dev/null
docker info >/dev/null
dc(){ sh personal/compose.sh "$@"; }
[ -t 0 ] || { echo 'Run from an interactive terminal'; exit 1; }
[ ! -e .env ] && ! docker volume inspect lightnet-private_db >/dev/null 2>&1 || { echo 'Existing configuration or data detected. See README.'; exit 1; }
printf 'Public IPv4 assigned to this server: '
read -r addr
python3 - "$addr" <<'PY'
import ipaddress,json,sys,subprocess
ip=ipaddress.IPv4Address(sys.argv[1])
if not ip.is_global or str(ip) not in [a['local'] for i in json.loads(subprocess.check_output(['ip','-j','-4','addr'])) for a in i['addr_info']]:
    sys.exit('Enter a public IPv4 assigned to a local interface')
PY
echo 'HTTPS on TCP 8443. TCP 80 for HTTP-01. Your IP will appear in public certificate logs.'
printf "Accept Let's Encrypt terms (https://letsencrypt.org/repository/) and enable these listeners? Type YES: "
read -r answer || answer=
case "$answer" in
    [Yy][Ee][Ss]) ;;
    *) echo 'Installation cancelled. Run setup again to resume.' >&2; exit 1 ;;
esac
export PANEL_IP="$addr"
mkdir -p engines
dc config -q
if [ "${LIGHTNET_LOCAL:-0}" = 1 ]; then
    sh personal/runtime.sh
elif [ ! -f .local-runtime ] && ! dc build app inventory-reader ssh-connect; then
    echo 'Build failed. Trying the verified GitHub runtime.'
    sh personal/runtime.sh
fi
if [ -f .local-runtime ]; then
    dc build app inventory-reader ssh-connect
fi
printf 'PANEL_IP=%s\n' "$addr" > .env
dc up -d --wait app
dc exec app flask --app personal_app setup
sh personal/activate.sh
echo "Login: https://$addr:8443/  Username: admin"
