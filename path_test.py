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
_discovery_slots = threading.BoundedSemaphore(2)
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
    if not value and status==b'started':
        raise Failure('cleanup')
    if value!=status:
        known=(b'tunCheck',b'tunConflict',b'tunRequirements',b'linkIP',b'unsupported',b'missingEngine',b'wrongEngine',b'cleanup',b'portBusy',b'firewall')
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
    profile=dict(kind=kind,transport=mode,port=test_port,forward=port,target=target,performance=performance)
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


@contextmanager
def tun_engine(channel,stream):
    checkpoint()
    try:
        channel.sendall(b'run\n')
        expect(stream,b'started')
    except Failure:
        raise
    except Exception:
        raise Failure('cleanup') from None
    finished=False
    def ready():
        nonlocal finished
        checkpoint()
        value=stream.readline(64).strip()
        if value in (b'tunCheck',b'tunConflict',b'engineExit'):
            # Error replies are sent only after the worker has unwound its guards.
            finished=True
            raise Failure(value.decode())
        if value!=b'ready':
            raise Failure('cleanup')
    try:
        yield ready
    finally:
        if not finished:
            try:
                channel.shutdown_write()
                value=stream.readline(64).strip()
                if value==b'ready':
                    value=stream.readline(64).strip()
                if value not in (b'clean',b'tunCheck',b'tunConflict'):
                    raise Failure('cleanup')
            except Exception:
                raise Failure('cleanup') from None


def temporary_tun(stack,src,dst,addresses,kind,carrier,port,performance,domain):
    # Unique private endpoints; the remote worker rejects any overlapping route.
    key=secrets.token_hex(12)
    if carrier=='sit':
        base=(0xfd<<120)|(secrets.randbits(112)<<8)
    else:
        base=(10<<24)|(secrets.randbits(22)<<2)
    inner=[str(ipaddress.ip_address(base+i)) for i in (1,2)]
    cfg=dict(kind=kind,transport='tun',ipxProfile=carrier,port=port,direction='direct',
             mtu=1360,performance=performance,tunLocal=inner[0],tunRemote=inner[1],visionDomain=domain)
    files=links.credentials(cfg,addresses,key)
    native=kind=='Lightnet' and carrier in ('gre','ipip')
    dev=backpack_config.device(key,carrier) if kind=='Backpack' else 'ln'+(key[:12] if native else str(port))
    staged=[]
    for i in (1,0):
        guard=None
        if carrier not in backpack_config.PORTLESS and carrier!='xdi' and (i or carrier in ('fou-gre','gue-ipip')):
            guard=[addresses[i],addresses[1-i],port,'tcp' if carrier in ('tcp','sni') else 'udp']
        files[i].update(probe=[dev,inner[i],inner[1-i],addresses[i],addresses[1-i],carrier],
                        probePort=port,performance=performance)
        staged.append(stage(stack,(src,dst)[i],TUNNEL_CATALOG[kind]['engine'],files[i],guard))
    # Some listeners create the interface only after the peer connects.
    # Start both engines before waiting for a usable device on either side.
    waits=[stack.enter_context(tun_engine(channel,stream)) for channel,stream in staged]
    for wait in waits:
        wait()
    return inner[0],inner[1],dev


# Keep path selection independent of the address used for verified SSH.
ADDRESSES = """
import ipaddress,json,subprocess,sys
rows=json.loads(subprocess.check_output(['ip','-j','address','show','up'],timeout=4))
found={}
for row in rows:
    for item in row.get('addr_info',[]):
        if item.get('scope')!='global' or any(item.get(k) for k in ('tentative','deprecated','dadfailed')):
            continue
        ip=ipaddress.ip_address(item['local'])
        if ip.is_global and not ip.is_multicast and not ip.is_reserved and not getattr(ip,'ipv4_mapped',None):
            if not sys.argv[1] or sys.argv[1]==str(ip):
                found.setdefault(ip.version,str(ip))
print(json.dumps(found))
"""
ROUTE_ADDRESS = """
import json,subprocess,sys
routes=json.loads(subprocess.check_output(['ip','-j','route','get',sys.argv[1]],timeout=4))
print(routes[0].get('prefsrc',''))
"""


def public_address(value,version):
    try:
        addr=ipaddress.ip_address(value)
    except ValueError:
        raise Failure('testAddress') from None
    if (not isinstance(value,str) or addr.version!=version or not addr.is_global or addr.is_reserved
            or addr.is_multicast or getattr(addr,'scope_id',None) or getattr(addr,'ipv4_mapped',None)):
        raise Failure('testAddress')
    return str(addr)


def interface_addresses(transport,requested=''):
    # Return only candidates, never a dump of server interfaces.
    with start(transport,ADDRESSES,requested) as channel:
        raw=line(channel)
    if not raw:
        raise Failure('testAddress')
    return json.loads(raw)


def selected_pair(src,dst,direction,version,requested):
    listener,dialer=(src,dst) if direction=='reverse' else (dst,src)
    addr=public_address(requested,version) if requested else ''
    addresses=interface_addresses(listener,addr)
    target=public_address(addresses.get(str(version),''),version)
    if addr and target!=addr:
        raise Failure('testAddress')
    with start(dialer,ROUTE_ADDRESS,target) as channel:
        peer=public_address(line(channel).decode(),version)
    if peer==target:
        raise Failure('testAddress')
    return (target,peer) if direction=='reverse' else (peer,target)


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
            error=Failure('unverified')
            error.server_id=sid
            raise error
    version=data.get('pathVersion')
    direction=data.get('direction','reverse')
    requested=data.get('pathAddress','')
    source_address=data.get('sourceAddress','')
    if version is not None:
        check(version in (4,6) and direction in ('reverse','direct') and not data.get('id'))
        if source_address:
            source_address=public_address(source_address,version)
            if direction=='reverse':
                if requested and public_address(requested,version)!=source_address:
                    raise Failure('testAddress')
                requested=source_address
        if requested:
            public_address(requested,version)
    else:
        check(not requested and not source_address)
    carrier=None
    trial=data.get('trial')
    if trial is not None:
        if os.getenv('LIGHTNET_TEMP_TESTS')!='1':
            raise Failure('testsOff')
        check(not data.get('id') and isinstance(trial,str) and trial.count(':')==1)
        name,mode=trial.split(':')
        family=next((k for k,v in TUNNEL_CATALOG.items() if v['engine']==name),None)
        check(family is not None)
        if mode.startswith('tun/'):
            carrier=mode[4:]
            check(carrier in TUNNEL_CATALOG[family]['ipx'] and data.get('direction')=='direct')
            mode='tun'
        else:
            check(mode in MODES.get(name,()))
            selected_direction=get_direction(dict(data,kind=family))
        if version==6:
            check(carrier=='ip6gre' or (name=='backpack' and mode in ('tcp','tcpmux','ws','wsmux','quic','udp','kcp') and direction=='reverse'))
        if version==4:
            check(carrier!='ip6gre')
        domain=inventory.vision_domain(data) if mode=='vision' or carrier=='sni' else None
        performance=data.get('performance','auto')
        check(performance in ('auto','balance','turbo','aggressive'))
        test_port=selected_port(data)
        port=20000+secrets.randbelow(24000)
    profile = state['tunnels'][data['id']] if data.get('id') else None
    tun=profile is not None and profile['kind'] in ('Lightnet','Backpack') and profile.get('transport')=='tun'
    if carrier:
        tun=True
        port=0
    elif tun:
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
        try:
            return ssh.open_session(directory,sid,servers[sid],tokens,None,False,None,monitor=callback)
        except Failure as exc:
            # Nested destination failures pass through the source session.
            if not hasattr(exc,'server_id') and str(exc) in ('sshAuth','sshFailed','keyChanged','unverified','offline','reenter','publicOnly','operationTimeout'):
                exc.server_id=sid
            raise
    def source(src,source_sock):
        def destination(dst,sock):
            if version:
                addr,peer=selected_pair(src,dst,direction,version,requested)
                if source_address and addr!=source_address:
                    raise Failure('testAddress')
                if trial is None:
                    target=addr if direction=='reverse' else peer
                    with start(dst if direction=='reverse' else src,PING,target) as ping:
                        value=line(ping)
                        return dict(ping=float(value) if value else None,address=target)
            elif trial is not None:
                addr,peer=[ipaddress.ip_address(x.getpeername()[0]) for x in (source_sock,sock)]
                if addr==peer or any(not x.is_global or x.is_multicast or x.version!=(6 if carrier=='ip6gre' else 4) for x in (addr,peer)):
                    raise Failure('linkIP')
            elif profile is None:
                ip = str(ipaddress.ip_address(sock.getpeername()[0]))
                with start(src,PING,ip) as ping:
                    value = line(ping)
                    return dict(ping=float(value) if value else None)
            nonce = secrets.token_hex(24)
            target=port if trial is None or carrier else 44000+secrets.randbelow(2000)
            if active:
                target=cfg['target']
            flags=('temporary',) if trial is not None or active else ()
            with ExitStack() as stack:
                if carrier:
                    inner_a,inner_b,device=temporary_tun(stack,src,dst,[str(addr),str(peer)],family,carrier,test_port,performance,domain)
                    dest_args=(inner_b,inner_a,device)
                    src_args=(inner_a,inner_b,device)
                elif trial is not None:
                    temporary(stack,src,dst,str(addr),port,name,mode,target,str(peer),test_port,selected_direction,domain,performance)
                if not carrier:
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
    # Read-only discovery must not block a test started immediately.
    discover=data.get('discover') is True
    if discover:
        check(trial is None and not profile and direction in ('reverse','direct'))
    gate=_discovery_slots if discover else _lock
    if not gate.acquire(False):
        raise Failure('busySSH')
    try:
        if discover:
            return visit(a if direction=='reverse' else b,lambda transport,sock:interface_addresses(transport))
        return visit(a,source)
    finally:
        gate.release()
