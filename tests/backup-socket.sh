#!/bin/bash
# Run as root in an isolated Linux test environment with systemd-analyze.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export tmp
mkdir "$tmp/units" "$tmp/personal"
sed -e "s|/srv/lightnet-panel|$tmp|g" -e "s|/etc/systemd/system|$tmp/units|g" \
    -e "s|/run/lightnet-updater|$tmp|g" personal/backup-service.sh > "$tmp/personal/install"
sed "s|/var/backups/lightnet-panel|$tmp/backups|g" personal/backup_access.py > "$tmp/personal/backup_access.py"
mkdir "$tmp/backups"
echo fixture > "$tmp/backups/pre-change-123456789012.zip"
chmod 600 "$tmp/backups/"*.zip
cat > "$tmp/systemctl" <<'STUB'
#!/bin/sh
set -eu
echo "$*" >> "$tmp/actions"
case "$1" in
 daemon-reload|is-active) ;;
 is-failed) test -f "$tmp/failed" ;;
 reset-failed) rm "$tmp/failed" ;;
 enable|restart)
   test ! -f "$tmp/failed"
   if [ "$1" = restart ] || [ ! -e "$tmp/active" ]; then
     sed -n 's/^ExecStartPost=//p' "$tmp/units/lightnet-backup.socket" | sh -e
     touch "$tmp/active"
   fi ;;
 *) exit 1 ;;
esac
STUB
chmod +x "$tmp/systemctl"
export PATH="$tmp:$PATH"
python3 - <<'PY'
import os, socket
os.umask(0o177)
socket.socket(socket.AF_UNIX).bind(os.environ['tmp']+'/backups.sock')
PY
install_socket(){ sh "$tmp/personal/install" install; }
install_socket
! grep -q '^SocketUser=' "$tmp/units/lightnet-backup.socket"
systemd-analyze verify "$tmp/units/lightnet-backup.socket" "$tmp/units/lightnet-backup@.service"
touch "$tmp/failed"
rm "$tmp/active"
install_socket
grep -qx 'reset-failed lightnet-backup.socket' "$tmp/actions"
mkdir "$tmp/units/lightnet-backup.socket.d"
printf '[Socket]\nSocketUser=\nExecStartPost=/usr/bin/chown 10001:10001 %s/backups.sock\n' "$tmp" > "$tmp/units/lightnet-backup.socket.d/90-lightnet-owner.conf"
install_socket
systemd-analyze verify "$tmp/units/lightnet-backup.socket"
! grep -q '^restart' "$tmp/actions"
chown 0:0 "$tmp/backups.sock"
install_socket
grep -qx 'restart lightnet-backup.socket' "$tmp/actions"
echo '{"action":"list"}' | python3 -I "$tmp/personal/backup_access.py" | grep -q 'pre-change-123456789012.zip'
grep -qx fixture "$tmp/backups/pre-change-123456789012.zip"
echo 'Backup socket checks passed'
