"""Measure existing forwards or explicitly enabled short-lived tunnel pairs."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os
import ipaddress
import json
import secrets
import shlex
import threading
from contextvars import ContextVar
import time
import server_access as ssh
import links
import backpack_config
import bp_assets
import inventory
from inventory import UDP_MODES, TRIAL_MODES as MODES, TUNNEL_CATALOG, managed, direction as get_direction, profile as validate_profile
import re
from adapters import Failure, check

_lock = threading.Lock()
# The threaded web worker already serializes benchmarks with _lock.
# A stop is scoped to the requesting session and one measurement only.
_jobs = {}
_jobs_lock = threading.Lock()
_stop = ContextVar('path_stop', default=None)


def cancel(owner, request_id):
    check(isinstance(request_id,str) and re.fullmatch('[a-f0-9]{32}',request_id))
    with _jobs_lock:
        event = _jobs.get((owner,request_id))
        if event:
            event.set()
        return bool(event)


def run(directory,state,tokens,data,owner):
    if 'requestId' not in data:
        return measure(directory,state,tokens,data)
    request_id=data['requestId']
    check(isinstance(request_id,str) and re.fullmatch('[a-f0-9]{32}',request_id))
    key=owner,request_id
    event=threading.Event()
    with _jobs_lock:
        check(key not in _jobs)
        _jobs[key]=event
    token=_stop.set(event)
    try:
        try:
            result=measure(directory,state,tokens,data)
        except Failure as exc:
            if str(exc)!='testStopped':
                raise
            return dict(stopped=True)
        return dict(stopped=True) if event.is_set() else result
    finally:
        _stop.reset(token)
        with _jobs_lock:
            del _jobs[key]


def checkpoint():
    event=_stop.get()
    if event and event.is_set():
        raise Failure('testStopped')


# Closing the SSH channel signals EOF to these short-lived probe processes.
# Engine workers have their own shutdown and cleanup acknowledgement protocol.
WATCH = """
import os, threading, signal, sys
def stop_probe(*args):
    sys.exit(0)
signal.signal(signal.SIGTERM,stop_probe)
def watch():
    os.read(0,1)
    os.kill(os.getpid(),signal.SIGTERM)
threading.Thread(target=watch,daemon=True).start()
"""


# The source sends nothing until it receives the random destination challenge.
COMMON = """
import socket, sys, time, signal, json, os, statistics
signal.alarm(16)
socket.setdefaulttimeout(8)
addr = ('127.0.0.1', int(sys.argv[1]))
challenge = sys.argv[2].encode()
size = 2**20
temporary = sys.argv[3:4]==["temporary"]
if temporary and len(sys.argv)==5:
    addr=(sys.argv[4],addr[1])
tun = len(sys.argv)==6
if tun:
    import subprocess
    local, peer, dev=sys.argv[3:]
    route=json.loads(subprocess.check_output(['ip','-j','route','get',peer,'from',local],timeout=3))
    if len(route)!=1 or route[0].get('dev')!=dev:
        sys.exit(1)
def endpoint():
    sock=socket.socket(socket.AF_INET6 if tun and ':' in local else socket.AF_INET)
    if tun:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,dev.encode()+b'\\0')
        sock.bind((local,0))
    return sock
"""
RECEIVER = COMMON + """
with endpoint() as listener:
    if not tun:
        listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        listener.bind(addr)
    listener.listen(1)
    listener.settimeout(10)
    print(listener.getsockname()[1] if tun else 'ready', flush=True)
    conn, remote = listener.accept()
    if tun and remote[0]!=peer:
        sys.exit(1)
    with conn:
        conn.settimeout(8)
        if temporary and conn.recv(1)!=b"L":
            sys.exit(1)
        conn.sendall(challenge)
        payload=os.urandom(size)
        for i in range(5):
            if conn.recv(1)!=b'?':
                sys.exit(1)
            conn.sendall(b'!')
        if conn.recv(1) == b'+':
            conn.sendall(payload)
"""
CLIENT = COMMON + """
def connect_ready():
    # The helper can start before its authenticated forward begins listening.
    # Retry only local connection refusal, never replay a challenge or payload.
    deadline=time.monotonic()+7
    while True:
        conn=endpoint()
        try:
            conn.connect((peer,addr[1]) if tun else addr)
            return conn
        except ConnectionRefusedError:
            conn.close()
            if not temporary or time.monotonic()>=deadline:
                raise
            time.sleep(.15)

with connect_ready() as conn:
    if temporary:
        conn.sendall(b'L')
    stream = conn.makefile('rb')
    if stream.read(len(challenge)) != challenge:
        sys.exit(1)
    samples=[]
    for i in range(5):
        start=time.monotonic()
        conn.sendall(b'?')
        if stream.read(1)!=b'!':
            sys.exit(1)
        samples.append((time.monotonic()-start)*1000)
    rtt=statistics.median(samples)
    start = time.monotonic()
    conn.sendall(b'+')
    if len(stream.read(size)) == size:
        result=[round(rtt,2), round(size*8/1e6/(time.monotonic()-start),2)]
        if tun:
            import re
            ping=None
            try:
                reply=subprocess.run(['ping','-n','-I',dev,'-c','3','-i','0.3','-w','3',peer],
                    env=dict(os.environ,LC_ALL='C'),capture_output=True,timeout=4)
                found=re.search(rb'= [0-9.]+/([0-9.]+)/',reply.stdout)
                if found:
                    ping=float(found[1])
            except (OSError,subprocess.TimeoutExpired):
                pass
            result.append(ping)
        print(json.dumps(result))
"""
PING = """
import subprocess,sys,re,os
p=subprocess.run(['ping','-n','-c','3','-w','5',sys.argv[1]],env=dict(os.environ,LC_ALL='C'),stdout=subprocess.PIPE,timeout=7)
m=re.search(rb'= [0-9.]+/([0-9.]+)/',p.stdout)
if m: print(m[1].decode())
"""


# UDP does not provide a stream. Verify the return path using a random challenge
# before requesting bounded, numbered batches. Count only distinct valid packets.
UDP_RECEIVER = COMMON + """
with socket.socket(type=socket.SOCK_DGRAM) as sock:
    sock.bind(addr)
    sock.settimeout(8)
    print('ready',flush=True)
    data, remote = sock.recvfrom(128)
    if data!=b'L':
        sys.exit(1)
    sock.sendto(challenge,remote)
    sock.connect(remote)
    payload=os.urandom(1000)
    for i in range(5):
        if sock.recv(128)!=challenge+b'?':
            sys.exit(1)
        sock.send(b'!')
    for batch in range(32):
        if sock.recv(128)!=challenge+bytes([batch]):
            sys.exit(1)
        for i in range(32):
            sock.send(bytes([batch,i])+payload)
"""
UDP_CLIENT = COMMON + """
with socket.socket(type=socket.SOCK_DGRAM) as sock:
    sock.connect(addr)
    sock.send(b'L')
    if sock.recv(128)!=challenge:
        sys.exit(1)
    samples=[]
    for i in range(5):
        start=time.monotonic()
        sock.send(challenge+b'?')
        if sock.recv(128)!=b'!':
            sys.exit(1)
        samples.append((time.monotonic()-start)*1000)
    start=time.monotonic()
    received=set()
    for batch in range(32):
        sock.send(challenge+bytes([batch]))
        deadline=time.monotonic()+max(.25,statistics.median(samples)/250)
        while time.monotonic()<deadline:
            sock.settimeout(max(.001,deadline-time.monotonic()))
            try:
                packet=sock.recv(1200)
            except socket.timeout:
                break
            if len(packet)==1002 and packet[0]<=batch and packet[1]<32:
                received.add(packet[:2])
                if packet[:2]==bytes([batch,31]):
                    break
    if received:
        print(json.dumps([round(statistics.median(samples),2),round(len(received)*.008/(time.monotonic()-start),2)]))
"""


def scripts(mode):
    return (UDP_RECEIVER,UDP_CLIENT) if mode=='udp' else (RECEIVER,CLIENT)


def start(transport, script, *args):
    checkpoint()
    if _stop.get() and script != WORKER:
        script = WATCH + script
    channel = transport.open_session(timeout=5)
    channel.settimeout(18)
    channel.exec_command(shlex.join(['python3','-c',script,*map(str,args)]))
    return channel


def line(channel):
    event=_stop.get()
    if not event:
        return channel.makefile('rb').readline(128).strip()
    deadline=time.monotonic()+18
    buf=bytearray()
    while len(buf)<128:
        checkpoint()
        if channel.recv_ready():
            part=channel.recv(128-len(buf))
            if not part:
                break
            buf.extend(part)
            if b'\n' in buf:
                break
        elif channel.closed or channel.eof_received:
            break
        elif time.monotonic()>=deadline:
            raise TimeoutError
        else:
            event.wait(.05)
    return bytes(buf).strip()


WORKER = Path(bp_assets.__file__).read_text()+Path(__file__).with_name('bench_worker.py').read_text()


def expect(stream,status):
    value=stream.readline(64).strip()
    if value!=status:
        known=(b'unsupported',b'missingEngine',b'wrongEngine',b'cleanup',b'portBusy',b'firewall')
        raise Failure(value.decode() if value in known else 'engineExit')


def stage(stack,transport,name,config,guard):
    channel=stack.enter_context(start(transport,WORKER))
    channel.sendall((json.dumps([name,config,guard])+'\n').encode())
    stream=channel.makefile('rb')
    status=stream.readline(64).strip()
    if status==b'need':
        payload=links.engine_bytes(name)
        channel.sendall((str(len(payload))+'\n').encode())
        for offset in range(0,len(payload),65536):
            checkpoint()
            channel.sendall(payload[offset:offset+65536])
        status=stream.readline(64).strip()
    if name=='backpack' and 'config.json' in config:
        meta=json.loads(config['config.json'])
        for helper in bp_assets.companions(meta.get('Helper'),meta.get('Side')):
            if status==b'need:'+helper.encode():
                payload=links.helper_bytes(helper)
                for offset in range(0,len(payload),65536):
                    checkpoint()
                    channel.sendall(payload[offset:offset+65536])
                status=stream.readline(64).strip()
    if status!=b'staged':
        raise Failure(status.decode() if status in (b'wrongEngine',b'engineCache',b'missingEngine') else 'engineExit')
    return channel,stream


@contextmanager
def engine(channel,stream):
    checkpoint()
    channel.sendall(b'run\n')
    expect(stream,b'ready')
    try:
        yield
    finally:
        try:
            channel.shutdown_write()
            expect(stream,b'clean')
        except Exception:
            raise Failure('cleanup') from None


def temporary(stack,src,dst,ip,port,name,mode,target,peer=None,test_port=46123,direction=None,domain=None,performance="auto"):
    check(mode in MODES.get(name,()))
    kind=next(k for k,v in TUNNEL_CATALOG.items() if v['engine']==name)
    profile=dict(kind=kind,transport=mode,port=test_port,forward=port,target=target)
    if mode=='vision':
        profile['visionDomain']=domain
    if direction is not None:
        profile['direction']=direction
    listener=0 if get_direction(profile)=='reverse' else 1
    if peer is None:
        check(ip=='127.0.0.1')
    addresses=[ip,peer or ip]
    files=links.credentials(profile,addresses)
    staged=[]
    for i in (listener,1-listener):
        guard=None
        if peer and i==listener:
            guard=[addresses[i],addresses[1-i],test_port,'udp' if mode in UDP_MODES else 'tcp']
        if performance!='auto':
            files[i]['performance']=performance
        staged.append(stage(stack,(src,dst)[i],name,files[i],guard))
    for channel,stream in staged:
        stack.enter_context(engine(channel,stream))


def selected_port(data):
    value=data.get('testPort')
    if value in (None,''):
        return 46123
    if type(value) is not int or not 1024<=value<=65535:
        raise Failure('port')
    return value


def measure(directory,state,tokens,data):
    a,b = data['source'],data['destination']
    servers = state['servers']
    check(a != b and servers[a]['address'] != servers[b]['address'])
    for sid in (a,b):
        if servers[sid].get('sample') or not servers[sid].get('sshChecked'):
            raise Failure('unverified')
    trial=data.get('trial')
    if trial is not None:
        if os.getenv('LIGHTNET_TEMP_TESTS')!='1':
            raise Failure('testsOff')
        check(not data.get('id') and isinstance(trial,str) and trial.count(':')==1)
        name,mode=trial.split(':')
        check(mode in MODES.get(name,()))
        family=next(k for k,v in TUNNEL_CATALOG.items() if v['engine']==name)
        selected_direction=get_direction(dict(data,kind=family))
        domain=inventory.vision_domain(data) if mode=='vision' else None
        performance=data.get('performance','auto')
        check(performance in ('auto','balance','turbo','aggressive'))
        test_port=selected_port(data)
        port=20000+secrets.randbelow(24000)
    profile = state['tunnels'][data['id']] if data.get('id') else None
    tun=profile is not None and profile['kind'] in ('Lightnet','Backpack') and profile.get('transport')=='tun'
    if tun:
        check(re.fullmatch('[a-f0-9]{24}',data['id']) and profile['status']=='running')
        cfg=validate_profile(profile,servers)
        check(managed(cfg) and cfg['transport']=='tun')
        dev='ln'+(data['id'][:12] if cfg['ipxProfile'] in ('gre','ipip') else str(cfg['port']))
        if cfg['kind']=='Backpack':
            dev=backpack_config.device(data['id'],cfg['ipxProfile'])
        local,peer_ip=cfg['tunLocal'],cfg['tunRemote']
        port=0
    if profile is not None:
        check(profile['source']==a and profile['destination']==b)
    active=profile is not None and profile['kind']=='Backpack' and profile.get('transport') in TUNNEL_CATALOG['Backpack']['activeOnly']
    if active:
        check(profile.get('status')=='running' and managed(profile))
        cfg=validate_profile(profile,servers)
        port=cfg['forward']
    elif profile is not None and not tun:
        check(not managed(profile) and profile['kind'] in ('Backhaul','Backpack'))
        port = profile.get('forward')
        check(type(port) is int and 1024 <= port <= 65535)
    def visit(sid, callback):
        checkpoint()
        return ssh.open_session(directory,sid,servers[sid],tokens,None,False,None,monitor=callback)
    def source(src,source_sock):
        def destination(dst,sock):
            if trial is not None:
                addr=ipaddress.IPv4Address(source_sock.getpeername()[0])
                peer=ipaddress.IPv4Address(sock.getpeername()[0])
                check(addr.is_global and peer.is_global and addr!=peer)
            elif profile is None:
                ip = str(ipaddress.ip_address(sock.getpeername()[0]))
                with start(src,PING,ip) as ping:
                    value = line(ping)
                    return dict(ping=float(value) if value else None)
            nonce = secrets.token_hex(24)
            target=port if trial is None else 44000+secrets.randbelow(2000)
            if active:
                target=cfg['target']
            flags=('temporary',) if trial is not None or active else ()
            with ExitStack() as stack:
                if trial is not None:
                    temporary(stack,src,dst,str(addr),port,name,mode,target,str(peer),test_port,selected_direction,domain,performance)
                dest_args=(peer_ip,local,dev) if tun else flags
                src_args=(local,peer_ip,dev) if tun else flags
                if active and profile.get('publicForward') is True:
                    # Probe the active source listener. The destination echo stays local.
                    src_args=(*flags,str(ipaddress.IPv4Address(servers[a]['address'])))
                receive,send=scripts(mode if trial is not None else None)
                receiver=stack.enter_context(start(dst,receive,target,nonce,*dest_args))
                ready=line(receiver)
                client_port=port
                if tun:
                    if not ready.isdigit() or not 1024<=int(ready)<=65535:
                        raise Failure('tunCheck')
                    client_port=int(ready)
                elif ready!=b'ready':
                    raise Failure('listener')
                with start(src,send,client_port,nonce,*src_args) as client:
                    result = line(client)
                    if not result:
                        raise Failure('noPath')
                    values=json.loads(result)
                    if tun:
                        ms,mbps,ping=values
                        check(ping is None or type(ping) in (float,int) and 0<=ping<1e9)
                    else:
                        ms,mbps=values
                    check(all(type(x) in (float,int) and 0 <= x < 1e9 for x in (ms,mbps)))
                    return dict(ms=ms,mbps=mbps,ping=ping) if tun else dict(ms=ms,mbps=mbps)
        return visit(b,destination)
    if not _lock.acquire(False):
        raise Failure('busySSH')
    try:
        return visit(a,source)
    finally:
        _lock.release()
