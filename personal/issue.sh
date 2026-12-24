#!/bin/sh
set -eu
umask 077
ip=${PANEL_IP:?}
while :; do
  if ! certbot certonly --non-interactive --agree-tos --standalone --http-01-address "$ip" \
    --preferred-challenges http --required-profile shortlived --cert-name personal-ip \
    --ip-address "$ip" --keep-until-expiring; then
    echo "Certificate check failed" >&2
    [ "${ONCE:-0}" != 1 ] || exit 1
  fi
  if [ -f /etc/letsencrypt/live/personal-ip/fullchain.pem ]; then
    python /config/publish.py /etc/letsencrypt/live/personal-ip
  fi
  [ "${ONCE:-0}" != 1 ] || exit 0
  sleep 21600 &
  wait $!
done
