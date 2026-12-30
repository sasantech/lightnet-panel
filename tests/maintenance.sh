#!/usr/bin/env bash
# Exercise real Compose storage on a random, network-isolated test project.
set -euo pipefail
source <(sed -e '$d' -e 's@/run/lightnet-maintenance.lock@./test.lock@' setup)
project=lightnet-maintenance-$(cat /proc/sys/kernel/random/uuid)
backup_root=$(mktemp -d)
backup_keys="$backup_root/keys"
base=$PWD
cd "$backup_root"
touch .env
cat > isolated.yaml <<'YAML'
services:
  app:
    build: !reset null
    image: localhost/lightnet/panel:1.2.25
    pull_policy: never
YAML
dc() {
    docker compose -p "$project" -f "$base/compose.personal.yaml" -f "$PWD/isolated.yaml" "$@"
}
trap 'dc down -v; rm -rf "$backup_root"' EXIT
check_checkout() { :; }
latest() { :; }
load_images() { :; }
configure_updater() { :; }
check_project() { docker volume inspect "${project}_db" >/dev/null; }
dc up -d --no-build --wait app
dc exec -T app python - <<'PY'
import sqlite3,secrets,subprocess,pathlib
password=secrets.token_urlsafe(30)
subprocess.run(["flask","--app","personal_app","setup"],input=(password+"\n")*2,text=True,capture_output=True,check=True)
with sqlite3.connect('/data/light.db') as db:
    db.execute("insert into config values('test',?)",(secrets.token_hex(),))
pathlib.Path('/data/credentials.key').write_bytes(secrets.token_bytes(32))
PY
fingerprint(){
    dc exec -T app python -c 'import sqlite3,hashlib,pathlib;print(hashlib.sha256(str(sqlite3.connect("/data/light.db").execute("select * from config order by k").fetchall()).encode()+pathlib.Path("/data/credentials.key").read_bytes()).hexdigest())'
}
before=$(fingerprint)
# Use the cached test image for rebuilds, never start host-network services.

target=$PWD
(main --web-update "$(printf "%040d" 1)" </dev/null)
[[ $(fingerprint) == "$before" ]]
manage <<< $'2\nREINSTALL'
[[ $(fingerprint) == "$before" ]]
manage <<< $'3\nREMOVE\n'
docker volume inspect "${project}_db" >/dev/null
dc up -d --wait app
[[ $(fingerprint) == "$before" ]]
[[ $(stat -c %a "$backup_keys/recovery.key") == 600 ]]
files=("$backup_root"/*.zip)
[[ ${#files[@]} == 3 ]]
for file in "${files[@]}"; do
    [[ $(stat -c %a "$file") == 600 ]]
    { cat "$backup_keys/recovery.key"; cat "$file"; } | dc exec -T app python -c '
import sys,backup_zip,sqlite3,base64,hashlib
password=sys.stdin.buffer.read(43).decode()
raw=sys.stdin.buffer.read()
assert password.encode() not in raw
state,private=backup_zip.decode(raw,password)
db=sqlite3.connect(":memory:")
db.deserialize(base64.b64decode(private["rollback"]["db"]))
assert hashlib.sha256(str(db.execute("select * from config order by k").fetchall()).encode()+base64.b64decode(private["rollback"]["key"])).hexdigest()==sys.argv[1]
' "$before"
done
chmod 644 "$backup_keys/recovery.key"
set +e
(snapshot)
rc=$?
set -e
[[ $rc != 0 ]]
chmod 600 "$backup_keys/recovery.key"
manage <<< $'3\nREMOVE\nDELETE-DATA'
if docker volume inspect "${project}_db" >/dev/null 2>&1; then exit 1; fi
echo 'Maintenance storage checks passed'
