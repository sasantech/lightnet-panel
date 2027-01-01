#!/bin/sh
set -eu
# Run against a locally built personal image. Nothing is published or exposed.
cd "$(dirname "$0")/.."
image=${1:-lightnet-dev-agent:1.3.3}
d=$(mktemp -d)
mkdir "$d/tls"
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
    -addext subjectAltName=IP:127.0.0.1 -keyout "$d/tls/key" -out "$d/tls/cert" 2>/dev/null
chown 10001 "$d/tls/key"
cleanup() {
    if [ -n "${web:-}" ]; then docker rm -f "$web" >/dev/null || true; fi
    if [ -n "${app:-}" ]; then docker rm -f "$app" >/dev/null || true; fi
    python3 -c 'import shutil,sys;shutil.rmtree(sys.argv[1])' "$d"
}
trap cleanup EXIT
mkdir -p "$d/ipc"
chown 10001 "$d/ipc"
sed -e 's/ADDRESS/127.0.0.1/g' -e 's|/tls/current/fullchain.pem|/tls/cert|g' -e 's|/tls/current/privkey.pem|/tls/key|g' personal/nginx.conf > "$d/nginx.conf"
sed -i "s/X-Real-IP .remote_addr/X-Real-IP 192.0.2.1/" "$d/nginx.conf"
app=$(docker run --pull never --rm -d --network none --read-only --tmpfs /tmp:exec --tmpfs /run --tmpfs /etc/lightnet-links:mode=0700 --tmpfs /etc/systemd/system:mode=0755 --tmpfs /usr/local/libexec:mode=0755,exec -v "$PWD/tests/agent-systemctl.sh":/usr/bin/systemctl:ro -v "$PWD/tests/agent_lifecycle.py:/app/lifecycle.py:ro" --tmpfs /data:uid=10001,mode=0700 --cap-drop ALL -e DATA=/data -e LIGHTNET_SSH=1 -e LIGHTNET_AGENT_GATEWAY=1 -e SSL_CERT_FILE=/tls/cert -v "$d/tls:/tls:ro" -v "$d/ipc:/ipc" -v "$PWD/tests/agent_native.py:/app/check.py:ro" "$image" sh -c 'python -c "import app,secrets,pathlib;p=secrets.token_urlsafe();pathlib.Path(\"/data/test-password\").write_text(p);assert app.app.test_cli_runner().invoke(app.setup,input=(p+chr(10))*2).exit_code==0" && exec gunicorn --no-control-socket --bind unix:/ipc/web.sock --umask 0077 --worker-class gthread --threads 6 personal_app:app')
web=$(docker run --pull never -d --network container:"$app" --user 10001 --read-only --tmpfs /tmp -v "$d/nginx.conf:/tmp-config:ro" -v "$d/tls:/tls:ro" -v "$d/ipc:/ipc:ro" --entrypoint nginx localhost/lightnet/nginx:1 -c /tmp-config -g 'daemon off;')
for attempt in $(seq 1 30); do
    docker exec "$app" test -s /data/test-password && break
    sleep 1
done
docker exec "$app" sh -c 'cp /data/test-password /tmp/test-password; chmod 644 /tmp/test-password'
docker exec -u 0 "$app" sh -c 'mkdir -p /run/systemd/system; touch /run/lightnet-test-only'
docker exec "$app" python /app/lifecycle.py &
job=$!
docker exec -u 0 "$app" python /app/check.py || { docker logs "$app" 2>&1 |tail -22; docker logs "$web" 2>&1|tail -8; exit 1; }
wait "$job"
