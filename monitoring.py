"""Read-only Linux measurements for previously verified SSH hosts."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import socket
import struct
import threading
import time

from adapters import Failure
import server_access as ssh

# Fixed command, no interpolation of inventory or browser values.
COMMAND = """export LC_ALL=C
head -n 1 /proc/stat
grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
df -Pk / | awk 'END {print "disk", $2, $3}'
awk '{print "uptime", $1}' /proc/uptime
sleep 1
head -n 1 /proc/stat
"""

# One SSH channel per host. EOF on stdin terminates the remote loop.
STREAM = 'while read -r request; do\n'+COMMAND+"printf 'END\\n' || break\ndone\n"
background = False
LEASE = 7
LIMIT = 32
_pool = ThreadPoolExecutor(max_workers=LIMIT, thread_name_prefix="metrics")
_cache = {}
_topology = {}
_changed = threading.Condition()


def parse(output):
    rows = {}
    for line in output.splitlines():
        parts = line.split()
        if parts:
            rows.setdefault(parts[0], []).append(parts[1:])
    result = {}
    try:
        first, last = rows["cpu"]
        delta = [int(y)-int(x) for x,y in zip(first[:8],last[:8])]
        total = sum(delta)
        idle = delta[3]+delta[4]
        if 0 <= idle <= total and total:
            result["cpu"] = round(100*(total-idle)/total,1)
    except (KeyError,ValueError,IndexError):
        pass
    try:
        total = int(rows["MemTotal:"][0][0])
        used = total-int(rows["MemAvailable:"][0][0])
        if total > 0 and 0 <= used <= total:
            result["ram"] = [used,total]
    except (KeyError,ValueError,IndexError):
        pass
    try:
        total,used = map(int,rows["disk"][0])
        if total > 0 and 0 <= used <= total:
            result["disk"] = [used,total]
    except (KeyError,ValueError,IndexError):
        pass
    try:
        uptime = int(float(rows["uptime"][0][0]))
        if 0 <= uptime < 10**11:
            result["uptime"] = uptime
    except (KeyError,ValueError,IndexError,OverflowError):
        pass
    return result


def sample(sock,raw):
    result = {"status":"online"}
    try:
        # Linux TCP_INFO.tcpi_rtt is smoothed round-trip time in microseconds.
        micros = struct.unpack_from("=I",sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_INFO,104),68)[0]
        if micros:
            result["ping"] = round(micros/1000,2)
    except (AttributeError,OSError,struct.error):
        pass
    result.update(parse(raw.decode("ascii","replace")))
    return result


def measure(directory,sid,server,token,monitor=None):
    try:
        return ssh.tunnel_session(directory,sid,server,{"ssh:"+sid:token},None,False,None,monitor=monitor or watch_once)
    except Failure as exc:
        return {"status":str(exc)}
    except Exception:
        return {"status":"unavailable"}


def watch_once(transport,sock):
    with transport.open_session(timeout=5) as channel:
        channel.settimeout(5)
        channel.exec_command(COMMAND)
        with channel.makefile("rb") as stream:
            return sample(sock,stream.read(8192))


def publish(item,value):
    item['value']=dict(value,checked=int(time.time()),revision=time.monotonic_ns()//1000)
    _changed.notify_all()


def follow(directory,sid,server,token,item,cache,jobs):
    def active():
        return cache.get(sid) is item and time.monotonic()<item['expires']

    def watch(transport,sock):
        timer=threading.Timer(10,transport.close)
        timer.start()
        try:
            channel=transport.open_session(timeout=5)
            channel.settimeout(5)
            if jobs:
                import topology
                ssh.task(channel,'watch',topology.COMMAND)
            else:
                channel.exec_command(STREAM)
        finally:
            timer.cancel()
        with channel,channel.makefile('rb') as stream:
            while True:
                with _changed:
                    if not active():
                        return None
                started=time.monotonic()
                if jobs:
                    value=topology.frame(channel,stream,jobs)
                else:
                    channel.sendall(b'next\n')
                    raw=bytearray()
                    while True:
                        line=stream.readline(8193)
                        if line==b'END\n':
                            break
                        if not line or len(raw)+len(line)>8192:
                            return {'status':'unavailable'}
                        raw.extend(line)
                    value=sample(sock,raw)
                with _changed:
                    if not active():
                        return None
                    item['failures']=0
                    publish(item,value)
                    if background:
                        # Rotate long-lived channels when more hosts than slots are eligible.
                        if len(cache)>LIMIT:
                            return None
                        interval=10 if jobs else 5
                        _changed.wait_for(lambda:not active(),timeout=max(0,started+interval-time.monotonic()))

    with _changed:
        if not active():
            return
    error=measure(directory,sid,server,token,watch)
    with _changed:
        if cache.get(sid) is item:
            item['running']=False
            if error:
                item['failures']=min(5,item['failures']+1)
                item['retry']=time.monotonic()+((10 if jobs else 5) if background else 2**item['failures'])
                publish(item,error)
            elif background:
                item['retry']=time.monotonic()+(10 if jobs else 5)
            else:
                cache.pop(sid)
            _changed.notify_all()


def snapshot(directory,state,tokens,enabled,after=None,jobs=None):
    cache=_cache if jobs is None else _topology
    results={}
    now=time.monotonic()
    with _changed:
        watched={}
        members=state['servers'].items()
        if background:
            members=sorted(members,key=lambda pair:cache.get(pair[0],{}).get('value',{}).get('checked',0))
        for sid,server in members:
            if jobs is not None and sid not in jobs:
                continue
            batch=jobs and jobs[sid]
            token=tokens.get('ssh:'+sid)
            if server.get('sample') or (sid in ('1','2') and 'lab' in state['accounts']):
                results[sid]={'status':'sample'}
                continue
            native=bool(batch and ssh.agent_gateway.native(server))
            if not enabled or (not native and (not token or not server.get('sshChecked'))):
                results[sid]={'status':'unverified' if enabled else 'disabled'}
                continue
            key=(directory,server.get('sshChecked'),ssh.identity(server),hashlib.sha256((token or '').encode()).digest(),native,server.get('agentBinding'),batch)
            item=cache.get(sid)
            if not item or item['key']!=key:
                item=cache[sid]=dict(key=key,running=False,retry=0,failures=0,value={'status':'pending'})
            item['expires']=now+(15 if background else LEASE)
            watched[sid]=item
            if not item['running'] and now>=item['retry'] and item['value']['status'] not in ('sshAuth','keyChanged'):
                if sum(x['running'] for x in cache.values())>=LIMIT:
                    if not background:
                        results[sid]={'status':'unavailable'}
                    continue
                item['running']=True
                args=(directory,sid,server,token,item,cache,batch)
                if background:
                    threading.Thread(target=follow,args=args,daemon=True,name='panel-probe').start()
                else:
                    _pool.submit(follow,*args)
        for sid in set(cache)-set(watched):
            del cache[sid]
        if watched and isinstance(after,dict):
            _changed.wait_for(lambda:any(item['value'].get('revision')!=after.get(sid)
                                         for sid,item in watched.items()),timeout=2)
        for sid,item in watched.items():
            results.setdefault(sid,item['value'])
    return results
