#!/bin/sh
set -eu
sed "s/ADDRESS/$ADDRESS/g" /config/nginx.conf > /tmp/nginx.conf
nginx -t -c /tmp/nginx.conf
(
  previous=$(readlink /tls/current)
  while sleep 60; do
    latest=$(readlink /tls/current)
    if [ "$previous" != "$latest" ] && nginx -c /tmp/nginx.conf -s reload; then
      previous=$latest
    fi
  done
) &
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
