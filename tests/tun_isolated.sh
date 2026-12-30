#!/bin/bash
set -euo pipefail
mode=${1:-tcp}
direction=${2:-direct}
tmp=$(mktemp -d)
left= right=
cleanup_lightnet_tun() {
 for c in "$left" "$right"; do if [ -n "$c" ];then docker rm -f "$c" >/dev/null;fi; done
 rm -rf -- "$tmp"
}
trap cleanup_lightnet_tun EXIT
docker run --rm -e PERFORMANCE="${3:-auto}" -e IPX="$mode" -e DIRECTION="$direction" -i --network none --read-only --cap-drop ALL -v "$PWD:/app:ro" -v "$tmp:/out" lightnet-test-ssh:1 python - <<'PY'
from pathlib import Path
import links,os,path_test
for script in ("RECEIVER","CLIENT"):
    (Path("/out")/script).write_text(getattr(path_test,script))
profile=dict(performance=os.environ['PERFORMANCE'],direction=os.environ['DIRECTION'],ipxProfile=os.environ['IPX'],port=46123,transport='tun',tunLocal='10.77.1.1',tunRemote='10.77.1.2',mtu=1400)
for i,files in enumerate(links.credentials(profile,['192.0.2.1','192.0.2.2'])):
    folder=Path('/out')/str(i)
    folder.mkdir()
    for name,value in files.items():
        (folder/name).write_text(value)
PY
# Only the disposable container network namespaces have a veth and a TUN.
mkdir "$tmp/tools"
cp -L /usr/sbin/ip "$tmp/tools"
cp -L /usr/bin/ping "$tmp/tools"
ldd /usr/sbin/ip /usr/bin/ping |awk '/=> \// {print $3}'|grep -v '/libc.so'|sort -u|xargs cp -L -t "$tmp/tools"
start_lightnet_endpoint(){
 docker run -d --tmpfs /tmp --network none --read-only --cap-drop ALL --cap-add NET_ADMIN \
 --device /dev/net/tun --security-opt=no-new-privileges -v "$tmp/$1:/creds:ro" \
 -e CREDENTIALS_DIRECTORY=/creds -e LD_LIBRARY_PATH=/tools -e PATH=/tools:/usr/local/bin:/usr/bin:/bin \
 -v "$PWD/benchmark/service/native.py:/native.py:ro" -v "$tmp/tools:/tools:ro" -v "$PWD/benchmark/service/lightnet-link:/link:ro" lightnet-test-ssh:1 sleep 60
}
left=$(start_lightnet_endpoint 0)
right=$(start_lightnet_endpoint 1)
a=$(docker inspect -f '{{.State.Pid}}' "$left")
b=$(docker inspect -f '{{.State.Pid}}' "$right")
nsenter -t "$a" -n ip link add test0 type veth peer name test1 netns "$b"
for i in 0 1;do
 c=$left; if [ "$i" = 1 ];then c=$right;fi
 docker exec "$c" ip addr add "192.0.2.$((i+1))/30" dev "test$i"
 docker exec "$c" ip link set "test$i" up
done
native_link(){
 docker exec -w / "$1" python -c "import native,json;native.change('$2','a'*24,json.load(open('/creds/config.json')))" 
}
if [ "$mode" = ipip ] || [ "$mode" = gre ];then
 native_link "$left" up
 native_link "$right" up
else
 listener=$right; dialer=$left
 if [ "$direction" = reverse ];then listener=$left; dialer=$right; fi
 docker exec -d "$listener" /link
 sleep .35
 docker exec -d "$dialer" /link
 sleep 1
fi
for c in "$left" "$right";do
 docker exec "$c" ip -4 route
 test -z "$(docker exec "$c" ip route show default)"
done
docker exec -d "$right" python -c 'import socket
with socket.create_server(("10.77.1.2",8922)) as l:
 with l.accept()[0] as c:
  while data:=c.recv(65536): c.sendall(data)'
sleep .3
docker exec "$left" python -c 'import socket,os
with socket.create_connection(("10.77.1.2",8922),4,source_address=("10.77.1.1",0)) as c:
 stream=c.makefile("rb")
 for i in range(64):
  payload=os.urandom(16384)
  c.sendall(payload)
  assert stream.read(len(payload))==payload
 print("1 MiB TUN roundtrip OK")'

dev=ln46123
case "${3:-auto}" in balance) q=512;; turbo) q=1024;; aggressive) q=2048;; *) q=;; esac
if [[ -n "$q" && "$mode" =~ ^(tcp|udp)$ ]];then
 for c in "$left" "$right";do test "$(docker exec "$c" cat /sys/class/net/$dev/tx_queue_len)" = "$q";done
fi
if [ "$mode" = ipip ] || [ "$mode" = gre ];then dev=lnaaaaaaaaaaaa;fi
docker exec -d "$right" sh -c 'python -c "$1" 0 nonce 10.77.1.2 10.77.1.1 "$2" >/tmp/ready 2>/tmp/errors' _ "$(cat "$tmp/RECEIVER")" "$dev"
sleep .4
port=$(docker exec "$right" cat /tmp/ready)
if [ -z "$port" ];then docker exec "$right" cat /tmp/errors;exit 1;fi
result=$(docker exec "$left" python -c "$(cat "$tmp/CLIENT")" "$port" nonce 10.77.1.1 10.77.1.2 "$dev")
echo "Panel probe $mode $result"
python3 -c 'import json,sys; ms,mbps,ping=json.loads(sys.argv[1]);assert ms>=0 and mbps>0 and ping>=0' "$result"
if docker exec "$left" python -c "$(cat "$tmp/CLIENT")" "$port" nonce 10.77.1.1 10.77.1.2 test0;then exit 1;fi
if [ "$mode" = ipip ] || [ "$mode" = gre ];then
 for c in "$left" "$right";do
  native_link "$c" status
  native_link "$c" down
  test -z "$(docker exec "$c" ip route show 10.77.1.0/24)"
 done
fi
