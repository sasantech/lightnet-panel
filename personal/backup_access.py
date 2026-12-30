"""One fixed request on a local systemd socket. Never accept arbitrary paths."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

ROOT = Path('/var/backups/lightnet-panel')
KEY = Path('/etc/lightnet-panel/backup/recovery.key')
NAME = re.compile(r'pre-change-[a-zA-Z0-9]{12}\.zip')


OWNER = 0

def safe(st):
    return stat.S_ISREG(st.st_mode) and st.st_uid == OWNER and not st.st_mode & 0o077 and st.st_nlink == 1


def meta(path):
    if not NAME.fullmatch(path.name):
        raise ValueError()
    st = path.lstat()
    if not safe(st):
        raise ValueError()
    return dict(name=path.name,size=st.st_size,created=int(st.st_mtime),
                revision=f'{st.st_ino}-{st.st_mtime_ns}-{st.st_size}')


def serve(req, out):
    action=req['action']
    def send(data):
        out.write(json.dumps(data).encode()+b'\n')
    if action=='list':
        rows=[]
        for path in ROOT.iterdir() if ROOT.exists() else ():
            try:
                rows.append(meta(path))
            except (ValueError,FileNotFoundError):
                continue
        return send(dict(items=sorted(rows,key=lambda x:x['created'],reverse=True)))
    if action=='key':
        with os.fdopen(os.open(KEY,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            value=f.read(44)
            if not safe(os.fstat(f.fileno())) or not re.fullmatch(rb'[A-Za-z0-9_-]{43}',value):
                raise ValueError()
            return send(dict(key=value.decode()))
    if not NAME.fullmatch(req['name']):
        raise ValueError()
    path=ROOT/req['name']
    info=meta(path)
    if req['revision']!=info['revision']:
        raise ValueError()
    if action=='delete':
        path.unlink()
        return send(dict(deleted=True))
    if action!='read':
        raise ValueError()
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        st=os.fstat(f.fileno())
        if not safe(st) or info['revision']!=f'{st.st_ino}-{st.st_mtime_ns}-{st.st_size}':
            raise ValueError()
        send(info)
        shutil.copyfileobj(f,out)


if __name__=='__main__':
    try:
        serve(json.loads(sys.stdin.buffer.readline(512)),sys.stdout.buffer)
    except (OSError,ValueError,KeyError,TypeError):
        sys.exit(1)
