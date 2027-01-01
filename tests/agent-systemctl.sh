#!/bin/sh
set -eu
for unit; do :; done
case "$unit" in lightnet-*@*.service) ;; *) exit 0;; esac
file=/run/$unit
case "$1" in
enable) touch "$file";;
disable) if [ -e "$file" ]; then unlink "$file"; fi;;
is-enabled) if [ -e "$file" ]; then echo enabled; else echo disabled; fi;;
show) if [ -e "$file" ]; then state=active; enabled=enabled; else state=inactive; enabled=disabled; fi
if [ "$2" = "-p" ]; then printf 'LoadState=loaded\nActiveState=%s\nUnitFileState=%s\n' "$state" "$enabled"; else echo "$state"; fi;;
esac
