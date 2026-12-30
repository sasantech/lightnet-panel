"""One-shot remote supervisor. Input and shutdown travel over the SSH channel."""
import fcntl
import stat
import hashlib
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
import threading

ENGINES = {
    'lightnet-link':'a0e6c43425b2f4c580771326bcbbc859bc1ac97263f26fbf063e86a738fadd6b',
    'backpack':'68d4fc3d64c43a7cf6fe4a0d071ebfc278cddbe960d03684a0f5aff6f5d2e239',
}
BIN = '/opt/lightnet/bin'


def interrupt(*_):
    raise InterruptedError()


from contextlib import contextmanager, ExitStack
from datetime import datetime, timedelta, timezone
import ipaddress
import secrets
import socket
import shutil


class BenchError(Exception):
    pass


@contextmanager
def peer_only(address,peer,port,proto):
    ip=ipaddress.ip_address(address)
    tool=shutil.which('ip6tables' if ip.version==6 else 'iptables',path='/usr/sbin:/sbin:/usr/bin')
    if not tool or proto not in ('tcp','udp') or not 1024<=port<=65535:
        raise BenchError('firewall')
    address=str(ip)
    peer=str(type(ip)(peer))
    if address==peer:
        raise BenchError('firewall')
    marker='lightnet-'+secrets.token_hex(12)
    common=['-p',proto,'-d',address,'--dport',str(port),'-m','comment','--comment',marker]
    expiry=(datetime.now(timezone.utc)+timedelta(seconds=36)).strftime('%Y-%m-%dT%H:%M:%S')
    rules=[common+['!','-s',peer,'-j','DROP'],
           common+['-s',peer,'-m','time','--datestop',expiry,'-j','ACCEPT']]
    def change(action,rule):
        try:
            return subprocess.run([tool,'-w','2',action,'INPUT',*rule],timeout=4,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        except (OSError,subprocess.TimeoutExpired):
            return False
    installed=[]
    try:
        # Never change access to an existing listener.
        with socket.socket(socket.AF_INET6 if ip.version==6 else socket.AF_INET,type=socket.SOCK_DGRAM if proto=='udp' else socket.SOCK_STREAM) as probe:
            try:
                if proto=='tcp':
                    probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                probe.bind((address,port))
            except OSError:
                raise BenchError('portBusy')
            for rule in rules:
                if not change('-I',rule):
                    raise BenchError('firewall')
                installed.append(rule)
            if not all(change('-C',rule) for rule in rules):
                raise BenchError('firewall')
        yield
    finally:
        signal.alarm(0)
        failed=False
        for rule in reversed(installed):
            if not change('-D',rule) and not change('-D',rule):
                failed=True
        if failed:
            raise BenchError('cleanup')


# Keep probes independent of files used by running systemd instances.
CACHE = '/opt/lightnet-test-engines' if os.geteuid()==0 else os.path.expanduser('~/.lightnet-test-engines')
SERVICE_LINK = '/usr/local/libexec/lightnet-link'


def verified(path,digest):
    try:
        info=os.lstat(path)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0,os.geteuid())
                or info.st_mode & 0o022 or info.st_mode & 0o005 != 0o005):
            return False
        with open(path,'rb') as binary:
            h=hashlib.sha256()
            for chunk in iter(lambda:binary.read(256*1024),b''):
                h.update(chunk)
            return h.hexdigest()==digest
    except OSError:
        return False


@contextmanager
def locked_cache():
    # One writer per host, including when several panels test at the same time.
    try:
        try:
            os.mkdir(CACHE,0o711)
            created=True
        except FileExistsError:
            created=False
        fd=os.open(CACHE,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
        try:
            info=os.fstat(fd)
            if info.st_uid!=os.geteuid() or info.st_mode & 0o022:
                raise BenchError('engineCache')
            fcntl.flock(fd,fcntl.LOCK_EX)
            # The root supervisor drops privileges before starting the engine.
            if created and os.geteuid()==0:
                os.fchmod(fd,0o711)
            yield
        finally:
            os.close(fd)
    except OSError as exc:
        raise BenchError('engineCache') from exc


def cache_file(name,digest,size=None,source=None):
    target=os.path.join(CACHE,name)
    if verified(target,digest):
        return target
    with ExitStack() as stack:
        if source:
            stream=stack.enter_context(open(source,'rb'))
        else:
            stream=sys.stdin.buffer
            if size is None:
                print('need',flush=True)
                size=int(stream.readline(16))
                if not 0<size<=(36535496 if name=='backpack' else 32000000):
                    raise BenchError('missingEngine')
            else:
                print('need:'+name,flush=True)
        with tempfile.TemporaryDirectory(dir=CACHE) as staging:
            new=os.path.join(staging,name)
            h=hashlib.sha256()
            with open(new,'xb') as output:
                while size:
                    chunk=stream.read(min(size,256*1024))
                    if not chunk:
                        raise BenchError('wrongEngine')
                    output.write(chunk)
                    h.update(chunk)
                    size-=len(chunk)
                if h.hexdigest()!=digest:
                    raise BenchError('wrongEngine')
                os.fchmod(output.fileno(),0o555)
                os.fsync(output.fileno())
            os.replace(new,target)
    return target


def prepare(engine):
    digest=ENGINES[engine]
    candidates=([os.path.join(BIN,'backpack-2.1.0')] if engine=='backpack'
                else [SERVICE_LINK,os.path.join(BIN,engine)])
    for path in candidates:
        if verified(path,digest):
            return path
    with locked_cache():
        return cache_file(engine,digest)


def prepare_helpers(helpers):
    installed=os.path.join(BIN,'bp210')
    current={name:os.path.join(installed,name) for name in helpers
             if verified(os.path.join(installed,name),HELPERS[name][1])}
    if len(current)==len(helpers):
        return installed
    # sing-box and its library must share a directory. Copy a matching
    # installed component locally when only its companion is missing.
    with locked_cache():
        for name in helpers:
            size,digest=HELPERS[name]
            cache_file(name,digest,size,current.get(name))
    return CACHE


def diagnostic(data):
    text=data.lower()
    if b'invalid transport type' in text:
        return 'unsupported'


def performance_env(preset,engine="lightnet-link"):
    if preset=='auto' or engine=='backpack':
        return {}
    limits={'balance':64,'turbo':128,'aggressive':192}
    if preset not in limits:
        raise BenchError('wrongEngine')
    return {'GOMEMLIMIT':f'{limits[preset]}MiB'}


def net_json(*args):
    return json.loads(subprocess.check_output(['ip','-j',*args],stderr=subprocess.DEVNULL,timeout=3))


def tun_preflight(dev,local,remote,outer,peer,mode):
    if os.geteuid()!=0 or not shutil.which('systemd-run') or not shutil.which('ip'):
        raise BenchError('tunRequirements')
    links=net_json('-d','link','show')
    for item in links:
        info=item.get('linkinfo',{}).get('info_data',{})
        if item['ifname']==dev or (mode in ('gre','ipip','xgre','ip6gre','sit','fou-gre','gue-ipip') and info.get('remote')==peer):
            raise BenchError('tunConflict')
    if not any(a['local']==outer for link in net_json('addr','show') for a in link.get('addr_info',[])):
        raise BenchError('linkIP')
    for addr in [local,remote]:
        ip=ipaddress.ip_address(addr)
        if not ip.is_private or ip.is_loopback or ip.is_link_local:
            raise BenchError('tunConflict')
        routes=net_json('-6' if ip.version==6 else '-4','route','show','table','all','match',addr)
        if any(route.get('dst')!='default' for route in routes):
            raise BenchError('tunConflict')
    if mode in ('tcp','udp','awg','masque','sni','xdi') and not os.path.exists('/dev/net/tun'):
        raise BenchError('tunRequirements')


def tun_command(args):
    return subprocess.run(args,capture_output=True,timeout=7)


def tun_trial(engine,config,guard,folder):
    import re
    meta=json.loads(config['config.json'])
    dev,local,remote,outer,peer,mode=config['probe']
    if not re.fullmatch(r'(?:ln[0-9a-f]{1,12}|bp(?:awg)?[0-9a-f]{9})',dev):
        raise BenchError('tunConflict')
    native=engine=='lightnet-link' and mode in ('gre','ipip')
    path=None if native else prepare(engine)
    names=['config.json','ca.crt','host.crt','host.key'] if engine=='lightnet-link' else ['backpack.toml','ca.crt','host.crt','host.key']
    for name in names:
        if name in config:
            with open(os.path.join(folder,name),'x') as out:
                out.write(config[name])
    print('staged',flush=True)
    if sys.stdin.buffer.readline(8)!=b'run\n':
        return
    signal.alarm(48)
    unit='lightnet-probe-'+secrets.token_hex(12)+'.service'
    with socket.socket(socket.AF_UNIX) as lock,ExitStack() as stack:
        try:
            lock.bind('\0lightnet-tun-probe')
        except OSError:
            raise BenchError('tunConflict')
        tun_preflight(dev,local,remote,outer,peer,mode)
        if guard:
            stack.enter_context(peer_only(*guard))
        if mode in ('fou-gre','gue-ipip'):
            # Both peers own a kernel UDP encapsulation port.
            port=int(config['probePort'])
            existing=tun_command(['ip','fou','show'])
            if existing.returncode or re.search(rb'port\s+'+str(port).encode()+rb'\b',existing.stdout):
                raise BenchError('portBusy')
        cmd=['systemd-run','--quiet','--collect','--unit='+unit,'--working-directory='+folder,
             '--property=RuntimeMaxSec=40','--property=TimeoutStopSec=3','--property=KillMode=control-group',
             '--property=NoNewPrivileges=yes','--property=ProtectSystem=strict','--property=ProtectHome=yes',
             '--property=MemoryMax=256M','--property=StandardOutput=null','--property=StandardError=null',
             '--property=CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_RAW','--property=TemporaryFileSystem=/run/backpack:rw,mode=0700',
             '--setenv=CREDENTIALS_DIRECTORY='+folder]
        for k,v in performance_env(config.get('performance','auto'),engine).items():
            cmd.append('--setenv='+k+'='+v)
        if not native:
            cmd+=([path,'-c','backpack.toml'] if engine=='backpack' else [path])
        created=False
        index=None
        def lookup():
            return next((x for x in net_json('link','show') if x['ifname']==dev),None)
        try:
            if native:
                result=tun_command(['ip','link','add','name',dev,'type',mode,'local',outer,'remote',peer,'ttl','64'])
                if result.returncode:
                    raise BenchError('tunConflict')
                created=True
                index=lookup()['ifindex']
                for args in (['addr','add',local,'peer',remote+'/32','dev',dev],['link','set',dev,'mtu',str(meta['MTU']),'up']):
                    if tun_command(['ip',*args]).returncode:
                        raise BenchError('tunCheck')
            else:
                created=True
                if tun_command(cmd).returncode:
                    raise BenchError('engineExit')
            print('started',flush=True)
            for _ in range(40):
                item=lookup()
                if item and any(a.get('local')==local for link in net_json('addr','show','dev',dev) for a in link.get('addr_info',[])):
                    if index is None:
                        index=item['ifindex']
                    if index!=item['ifindex']:
                        raise BenchError('tunConflict')
                    if 'UP' in item['flags']:
                        break
                time.sleep(.12)
            else:
                raise BenchError('tunCheck')
            print('ready',flush=True)
            select.select([sys.stdin],[],[],30)
        finally:
            signal.alarm(0)
            # Keep a late SSH hangup from interrupting removal of the test resources.
            signal.signal(signal.SIGHUP,signal.SIG_IGN)
            signal.signal(signal.SIGTERM,signal.SIG_IGN)
            if created:
                try:
                    if not native:
                        result=tun_command(['systemctl','stop',unit])
                        if result.returncode and tun_command(['systemctl','show','--property=LoadState','--value',unit]).stdout.strip()!=b'not-found':
                            raise BenchError('cleanup')
                    item=lookup()
                    if item:
                        if item['ifindex']!=index or tun_command(['ip','link','del','dev',dev]).returncode or lookup():
                            raise BenchError('cleanup')
                    if mode in ('fou-gre','gue-ipip'):
                        remaining=tun_command(['ip','fou','show'])
                        if remaining.returncode or re.search(rb'port\s+'+str(port).encode()+rb'\b',remaining.stdout):
                            raise BenchError('cleanup')
                except Exception:
                    raise BenchError('cleanup') from None


def main():
    signal.signal(signal.SIGHUP, interrupt)
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGALRM, interrupt)
    signal.alarm(150)
    engine,config,guard=json.loads(sys.stdin.buffer.readline(16384))
    if engine not in ENGINES:
        raise BenchError('wrongEngine')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='lightnet-') as folder:
        if 'probe' in config:
            tun_trial(engine,config,guard,folder)
            return
        path=prepare(engine)
        command=['/usr/bin/timeout','-k','1','25',path]
        names=['config.json','ca.crt','host.crt','host.key']
        if engine=='backpack':
            names=['backpack.toml']
            meta=json.loads(config['config.json'])
            if meta.get('Helper'):
                names.extend(n for n in ('ca.crt','host.crt','host.key') if n in config)
                helpers=companions(meta['Helper'],meta['Side'])
                assets=prepare_helpers(helpers)
                config['backpack.toml']=config['backpack.toml'].replace('@BIN@',assets).replace('@CRED@',folder+'/')
            command+=['-c','backpack.toml']
        for name in names:
            with open(os.path.join(folder,name),'x') as out:
                out.write(config[name])
        if os.geteuid()==0:
            uid=str(500000000+secrets.randbelow(500000000))
            for name in names:
                os.chown(os.path.join(folder,name),int(uid),0)
            os.chmod(folder,0o711)
            command=['/usr/bin/setpriv','--no-new-privs','--reuid',uid,'--regid',uid,'--clear-groups',*command]
        scratch=os.path.join(folder,'scratch')
        os.mkdir(scratch,0o700)
        if os.geteuid()==0:
            os.chown(scratch,int(uid),0)
        print('staged',flush=True)
        if sys.stdin.buffer.readline(8)!=b'run\n':
            return
        signal.alarm(32)
        with ExitStack() as stack:
            if guard:
                stack.enter_context(peer_only(*guard))
            with subprocess.Popen(command,cwd=folder,stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                  start_new_session=True,env={**performance_env(config.get('performance','auto'),engine),'PATH':'/usr/bin:/bin','HOME':scratch,'TMPDIR':scratch,'CREDENTIALS_DIRECTORY':folder}) as child:
                failures=[]
                def drain():
                    # Only allowlisted codes cross SSH. Never persist engine output.
                    for line in iter(lambda:child.stdout.readline(4096),b''):
                        code=diagnostic(line)
                        if code and not failures:
                            failures.append(code)
                reader=threading.Thread(target=drain,daemon=True)
                reader.start()
                try:
                    time.sleep(1.7 if engine=='backpack' and meta.get('Helper') else .45)
                    if child.poll() is not None:
                        reader.join(1)
                        raise BenchError(failures[0] if failures else 'engineExit')
                    print('ready',flush=True)
                    select.select([sys.stdin],[],[],23)
                finally:
                    signal.alarm(0)
                    if child.poll() is None:
                        try:
                            os.killpg(child.pid,signal.SIGTERM)
                            try:
                                child.wait(timeout=2)
                            except subprocess.TimeoutExpired:
                                os.killpg(child.pid,signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    child.wait()
                    reader.join(1)
    if failures:
        raise BenchError(failures[0])


if __name__ == '__main__':
    try:
        main()
        print('clean',flush=True)
    except BenchError as exc:
        print(str(exc),flush=True)
    except (OSError,ValueError):
        print('engineExit',flush=True)
