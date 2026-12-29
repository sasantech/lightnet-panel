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
    'lightnet-link':'afcf4c03113f0213d6c33bc60a38320159297271f644b5fb0a3960d8fc602225',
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
    tool=shutil.which('iptables',path='/usr/sbin:/sbin:/usr/bin')
    if not tool or proto not in ('tcp','udp') or not 1024<=port<=65535:
        raise BenchError('firewall')
    address=str(ipaddress.IPv4Address(address))
    peer=str(ipaddress.IPv4Address(peer))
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
        with socket.socket(type=socket.SOCK_DGRAM if proto=='udp' else socket.SOCK_STREAM) as probe:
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


def performance_env(preset):
    if preset=='auto':
        return {}
    limits={'balance':64,'turbo':128,'aggressive':192}
    if preset not in limits:
        raise BenchError('wrongEngine')
    return {'GOMEMLIMIT':f'{limits[preset]}MiB'}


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
                                  start_new_session=True,env={**performance_env(config.get('performance','auto')),'PATH':'/usr/bin:/bin','HOME':scratch,'TMPDIR':scratch,'CREDENTIALS_DIRECTORY':folder}) as child:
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
    print('clean',flush=True)


if __name__ == '__main__':
    try:
        main()
    except BenchError as exc:
        print(str(exc),flush=True)
    except (OSError,ValueError):
        print('engineExit',flush=True)
