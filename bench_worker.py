"""One-shot remote supervisor. Input and shutdown travel over the SSH channel."""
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
    'lightnet-link':'dcd13e222c67a2d7bb5fdb66d8b6d9c5dc6ff147256d830d97a406e77e97ad76',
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


def prepare(folder,engine):
    path=os.path.join(BIN,'backpack-2.1.0' if engine=='backpack' else engine)
    if os.path.isfile(path) and os.access(path,os.X_OK):
        with open(path,'rb') as binary:
            if hashlib.sha256(binary.read()).hexdigest()==ENGINES[engine]:
                return path
            if engine!='backpack':
                raise BenchError('wrongEngine')
    # A test never modifies a stale permanent engine.
    print('need',flush=True)
    size=int(sys.stdin.buffer.readline(16))
    if not 0<size<=(36535496 if engine=='backpack' else 32000000):
        raise BenchError('missingEngine')
    payload=sys.stdin.buffer.read(size)
    if len(payload)!=size or hashlib.sha256(payload).hexdigest()!=ENGINES[engine]:
        raise BenchError('wrongEngine')
    path=os.path.join(folder,engine)
    with open(path,'xb') as f:
        f.write(payload)
    os.chmod(path,0o555)
    return path


def diagnostic(data):
    text=data.lower()
    if b'invalid transport type' in text:
        return 'unsupported'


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
        path=prepare(folder,engine)
        command=['/usr/bin/timeout','-k','1','25',path]
        names=['config.json','ca.crt','host.crt','host.key']
        if engine=='backpack':
            names=['backpack.toml']
            meta=json.loads(config['config.json'])
            if meta.get('Helper'):
                names.extend(n for n in ('ca.crt','host.crt','host.key') if n in config)
                helpers=companions(meta['Helper'],meta['Side'])
                installed=os.path.join(BIN,'bp210')
                def current(name):
                    part=os.path.join(installed,name)
                    if not os.path.isfile(part) or not os.access(part,os.X_OK):
                        return False
                    with open(part,'rb') as binary:
                        return hashlib.sha256(binary.read()).hexdigest()==HELPERS[name][1]
                assets=installed
                if not all(map(current,helpers)):
                    assets=folder
                    for name in helpers:
                        size,digest=HELPERS[name]
                        print('need:'+name,flush=True)
                        data=sys.stdin.buffer.read(size)
                        if len(data)!=size or hashlib.sha256(data).hexdigest()!=digest:
                            raise BenchError('wrongEngine')
                        part=os.path.join(folder,name)
                        with open(part,'xb') as out:
                            out.write(data)
                        os.chmod(part,0o555)
                        del data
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
                                  start_new_session=True,env={'PATH':'/usr/bin:/bin','HOME':scratch,'TMPDIR':scratch,'CREDENTIALS_DIRECTORY':folder}) as child:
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
