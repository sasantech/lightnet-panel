"""Fixed Lightnet release installer. Run via verified SSH, never from a web payload."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

FILES = {
    'backpack_exec.py': ('usr/local/libexec/lightnet-backpack',0o755),
    'control.py': ('usr/local/libexec/lightnet-control',0o700),
    'native.py': ('usr/local/libexec/lightnet-native',0o700),
    'lightnet-link': ('usr/local/libexec/lightnet-link',0o755),
    'backpack': ('opt/lightnet/bin/backpack-2.1.0',0o755),
}
for name in ('xray','naive','sing-box','libcronet.so'):
    FILES[name]=('opt/lightnet/bin/bp210/'+name,0o755)
for family in ('link','native','tun','backpack','bpnet','bpraw','bpl3'):
    unit='lightnet-'+family+'@.service'
    FILES[unit]=('etc/systemd/system/'+unit,0o644)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def needed(root,manifest):
    result=[]
    for name,(size,checksum) in manifest.items():
        relative,mode=FILES[name]
        path=root/relative
        limit={'sing-box':81297637,'xray':36577406,'backpack':36535496}.get(name,32000000)
        if not 0<size<=limit:
            raise ValueError()
        for parent in path.parents:
            if parent==root:
                break
            if parent.is_symlink() or (parent.exists() and
                    (not parent.is_dir() or parent.stat().st_uid!=os.geteuid() or parent.stat().st_mode&0o022)):
                raise ValueError()
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError()
        if (not path.exists() or path.stat().st_size!=size or path.stat().st_uid!=os.geteuid()
                or path.stat().st_mode&0o7777!=mode or digest(path.read_bytes())!=checksum):
            result.append(name)
    return result


def apply(root,manifest,names,stream,reload_units,report=None):
    # Stage and verify the whole change before replacing any installed file.
    from contextlib import ExitStack
    with ExitStack() as stack:
        changes=[]
        for name in names:
            relative,mode=FILES[name]
            path=root/relative
            path.parent.mkdir(parents=True,exist_ok=True,mode=0o755)
            tmp=Path(stack.enter_context(tempfile.TemporaryDirectory(dir=path.parent)))
            new=tmp/'release'
            size,checksum=manifest[name]
            data=stream.read(size)
            if report:
                report("verify")
            if len(data)!=size or digest(data)!=checksum:
                raise ValueError()
            new.write_bytes(data)
            new.chmod(mode)
            old=None
            if path.exists():
                old=tmp/'previous'
                os.link(path,old)
            changes.append((path,new,old))
        done=[]
        try:
            if report:
                report("install")
            for path,new,old in changes:
                os.replace(new,path)
                done.append((path,old))
            if report:
                report("check")
            if needed(root,manifest):
                raise ValueError()
            reload_units()
        except Exception:
            for path,old in reversed(done):
                if old:
                    os.replace(old,path)
                else:
                    path.unlink()
            reload_units()
            raise


def reload_units():
    subprocess.run(['/usr/bin/systemctl','daemon-reload'],check=True,capture_output=True,timeout=12)



def fetch_binary(url,size,checksum,report=None):
    import http.client
    import ipaddress
    import socket
    import ssl
    import tarfile
    import io
    import time
    from urllib.parse import urljoin,urlsplit
    deadline=time.monotonic()+70
    limit=max(size,40000000 if size==36535496 else size)
    for _ in range(5):
        parsed=urlsplit(url)
        if (parsed.scheme!='https' or not parsed.hostname or parsed.username is not None
                or parsed.port not in (443,None) or parsed.fragment or '%' in parsed.hostname):
            raise ValueError()
        # Validate each hop and connect to that exact address, retaining TLS hostname checks.
        addresses=socket.getaddrinfo(parsed.hostname,443,socket.AF_INET,socket.SOCK_STREAM)
        addr=addresses[0][4][0]
        if not ipaddress.ip_address(addr).is_global or ipaddress.ip_address(addr).is_multicast:
            raise ValueError()
        ctx=ssl.create_default_context()
        conn=http.client.HTTPSConnection(parsed.hostname,timeout=15,context=ctx)
        try:
            with socket.create_connection((addr,443),timeout=15) as raw:
                conn.sock=ctx.wrap_socket(raw,server_hostname=parsed.hostname)
                conn.request('GET',parsed._replace(scheme='',netloc='').geturl() or '/',
                             headers={'User-Agent':'Lightnet-Installer'})
                response=conn.getresponse()
                if response.status in (301,302,303,307,308):
                    url=urljoin(url,response.getheader('Location'))
                    continue
                if response.status!=200:
                    raise ValueError()
                total=response.length or 0
                if total>limit:
                    raise ValueError()
                data=bytearray()
                last=-1
                while len(data)<=limit:
                    if time.monotonic()>deadline:
                        raise ValueError()
                    part=response.read1(min(131072,limit+1-len(data)))
                    if not part:
                        break
                    data.extend(part)
                    tick=len(data)*100//total if total else len(data)//262144
                    if report and tick!=last:
                        report("download",len(data),total)
                        last=tick
        finally:
            conn.close()
        if digest(data)=='40085b14211e496b8f54888d17414544af3ee45e5bf95bef5dcbb858af7c7a38':
            with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
                item=archive.getmember('backpack')
                if not item.isfile() or item.size!=size:
                    raise ValueError()
                data=archive.extractfile(item).read()
        if len(data)!=size or digest(data)!=checksum:
            raise ValueError()
        return io.BytesIO(data)
    raise ValueError()


def install_core(root,stream,report=None,pins=None):
    name,size,checksum,url=json.loads(stream.readline(4096))
    if name not in ('lightnet-link','backpack'):
        raise ValueError()
    if pins is not None:
        allowed='https://github.com/AminMGMT/BackPack/releases/download/v2.1.0/backpack_linux_amd64.tar.gz'
        if checksum!=pins[name] or (url and (name!='backpack' or url!=allowed)):
            raise ValueError()
    manifest={name:(size,checksum)}
    names=needed(root,manifest)
    if not names:
        return 'current'
    if url:
        try:
            stream=fetch_binary(url,size,checksum,report)
        except Exception:
            return 'engineDownload'
    else:
        print('need',flush=True)
    apply(root,manifest,names,stream,lambda:None,report)
    return 'installed'


def inspect_cores(root,paths=None):
    import stat
    paths = paths or {
        'lightnet-link': FILES['lightnet-link'][0],
        'backpack': FILES['backpack'][0],
        'legacy': 'opt/lightnet/bin/backpack',
        'alternate': 'opt/lightnet/bin/lightnet-link',
        'testLink': 'opt/lightnet-test-engines/lightnet-link',
        'testPack': 'opt/lightnet-test-engines/backpack',
    }
    found = {}
    for key,relative in paths.items():
        path=root/relative
        try:
            if any(parent.is_symlink() for parent in path.parents if parent!=root):
                raise ValueError()
            info=path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError()
        if info.st_size>64000000:
            found[key]=['',False]
            continue
        h=hashlib.sha256()
        with path.open('rb') as binary:
            for chunk in iter(lambda:binary.read(262144),b''):
                h.update(chunk)
        found[key]=[h.hexdigest(),info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode) in
                    ((0o555,0o755) if key.startswith('test') else (0o755,))]
    return found


def active_units(name):
    families={'lightnet-link':('link','tun'),'backpack':('backpack','bpnet','bpraw','bpl3')}[name]
    units=['lightnet-'+family+'@*.service' for family in families]
    result=subprocess.run(['/usr/bin/systemctl','list-units','--all','--full','--plain','--no-legend',
                           '--no-pager',*units],capture_output=True,timeout=8,check=True,
                          env={'LC_ALL':'C','SYSTEMD_COLORS':'0'})
    active=[]
    for line in result.stdout.splitlines():
        fields=line.split()
        if not fields:
            continue
        if len(fields)<4:
            raise ValueError()
        if fields[2] not in (b'inactive',b'failed'):
            unit=fields[0].decode('ascii')
            instance=unit.partition('@')[2].rsplit('.service',1)[0]
            active.append([instance or unit,'active' if fields[2]==b'active' else 'changing'])
    return active


def core_busy(name):
    return bool(active_units(name))


def inspect_usage():
    usage={}
    for name in ('lightnet-link','backpack'):
        try:
            usage[name]=active_units(name)
        except (OSError,ValueError,subprocess.SubprocessError):
            usage[name]=None
    return usage


def remove_core(root,request):
    import errno
    name,key,expected=request
    paths={'lightnet-link':{'lightnet-link':FILES['lightnet-link'][0],'alternate':'opt/lightnet/bin/lightnet-link'},
           'backpack':{'backpack':FILES['backpack'][0],'legacy':'opt/lightnet/bin/backpack'}}
    relative=paths[name][key]
    path=root/relative
    for parent in path.parents:
        if parent==root:
            break
        if parent.is_symlink() or parent.stat().st_uid!=os.geteuid() or parent.stat().st_mode&0o022:
            raise ValueError()
    current=inspect_cores(root,{key:relative})
    if not expected or current.get(key,[None])[0]!=expected:
        return 'engineChanged'
    if core_busy(name):
        return 'engineBusy'
    # Linux refuses a writable descriptor for a running executable (ETXTBSY).
    # Hold it without writing or truncating so exec cannot race the unlink.
    try:
        fd=os.open(path,os.O_WRONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno==errno.ETXTBSY:
            return 'engineBusy'
        raise
    try:
        info=os.fstat(fd)
        if (info.st_uid!=os.geteuid() or info.st_nlink!=1 or
                not os.path.samestat(info,path.lstat()) or digest(path.read_bytes())!=expected):
            return 'engineChanged'
        path.unlink()
        return 'removed'
    finally:
        os.close(fd)


def main(pins=None):
    if os.geteuid()!=0 or platform.machine() not in ('x86_64','amd64') or not Path('/run/systemd/system').is_dir():
        return 'installHost'
    os.umask(0o022)
    stream=sys.stdin.buffer
    op,manifest=json.loads(stream.readline(8192))
    if pins is not None and op in ('check','install'):
        if not manifest or any(pins[name]!=checksum for name,(_,checksum) in manifest.items()):
            raise ValueError()
    if op=='inspectUsage':
        return json.dumps(dict(usage=inspect_usage()))
    if op=='inspectCores':
        return json.dumps(dict(files=inspect_cores(Path('/')),usage=inspect_usage()))
    if op in ('core','removeCore'):
        with open('/run/lightnet-install.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if op=='removeCore':
                return remove_core(Path('/'),manifest)
            def report(stage,count=0,total=0):
                print(stage,count,total,flush=True)
            return install_core(Path('/'),stream,report if manifest.get('progress') else None,pins)
    if 'lightnet-bpl3@.service' in manifest or 'lightnet-bpnet@.service' in manifest or 'native.py' in manifest or 'lightnet-tun@.service' in manifest:
        if not shutil.which('ip') or ('lightnet-tun@.service' in manifest and not Path('/dev/net/tun').exists()):
            return 'installTun'
    root=Path('/')
    if op=='check':
        needed(root,manifest)
        return 'checked'
    if op!='install':
        raise ValueError()
    with open('/run/lightnet-install.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        names=needed(root,manifest)
        folder=Path('/etc/lightnet-links')
        if folder.is_symlink() or (folder.exists() and (folder.stat().st_uid or folder.stat().st_mode&0o022)):
            raise ValueError()
        folder.mkdir(mode=0o700,exist_ok=True)
        if not names:
            return 'current'
        print(json.dumps(names),flush=True)
        apply(root,manifest,names,stream,reload_units)
        return 'installed'


if __name__=='__main__':
    try:
        print(main(),flush=True)
    except Exception:
        print('installFailed',flush=True)
