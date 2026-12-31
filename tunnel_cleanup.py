"""Run over verified SSH. Validate, stop and remove only the named instance."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

FILES = {'runtime.env','config.json','backpack.toml','ca.crt','host.crt','host.key'}


REASONS={'active','unitState','pathType','owner','permissions','unexpectedFile','peerMismatch',
         'missingConfig','invalidConfig','notRoot','timeout','systemctl','accessDenied','incomplete','unclassified'}


def reason(exc):
    if isinstance(exc,subprocess.TimeoutExpired):
        return 'timeout'
    if isinstance(exc,subprocess.CalledProcessError):
        return 'systemctl'
    if isinstance(exc,PermissionError):
        return 'accessDenied'
    if isinstance(exc,ValueError) and str(exc) in REASONS:
        return str(exc)
    return 'unclassified'


def system(*args):
    return subprocess.run(['/usr/bin/systemctl',*args],capture_output=True,timeout=15 if args[0]=="disable" else 5,check=True).stdout.decode()


def inspect(unit, allow_stop=False):
    result = system('show','-p','LoadState','-p','ActiveState','-p','UnitFileState',unit)
    fields = dict(line.split('=',1) for line in result.splitlines() if '=' in line)
    if (allow_stop and fields.get('LoadState')=='loaded'
            and fields.get('UnitFileState') in ('enabled','disabled','static')
            and fields.get('ActiveState') in ('active','inactive','failed','activating','deactivating','reloading')
            and (fields['UnitFileState']=='enabled' or fields['ActiveState'] not in ('inactive','failed'))):
        return 'stop'
    if fields.get('ActiveState') not in ('inactive','failed'):
        raise ValueError('active')
    if fields.get('LoadState')=='not-found' and not fields.get('UnitFileState'):
        return False
    if fields.get('LoadState')!='loaded' or fields.get('UnitFileState') not in ('disabled','static'):
        raise ValueError('unitState')
    return fields['ActiveState']=='failed'


def secure(path, directory):
    s=path.lstat()
    kind=stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(s.st_mode):
        raise ValueError('pathType')
    if s.st_uid!=os.geteuid():
        raise ValueError('owner')
    if s.st_mode & 0o022:
        raise ValueError('permissions')


def cleanup(root,key,peers,apply):
    if not re.fullmatch('[a-f0-9]{24}',key):
        raise ValueError('invalid id')
    folder=root/key
    files=set()
    if os.path.lexists(root):
        secure(root,True)
        if os.path.lexists(folder):
            secure(folder,True)
            files=set(folder.iterdir())
            for path in files:
                if path.name not in FILES:
                    raise ValueError('unexpectedFile')
                secure(path,False)
            if files:
                if folder/'config.json' not in files:
                    raise ValueError('missingConfig')
                try:
                    cfg=json.loads((folder/'config.json').read_text())
                except ValueError:
                    raise ValueError('invalidConfig') from None
                if not isinstance(cfg,dict):
                    raise ValueError('invalidConfig')
                if cfg.get('Peer') not in peers:
                    raise ValueError('peerMismatch')
    # Never act on a shared template or an instance without verified metadata.
    units=[f'lightnet-{family}@{key}.service' for family in ('link','tun','native','backpack','bpnet','bpraw','bpl3')]
    if apply is False or apply=='stop':
        pending=[unit for unit in units if inspect(unit,bool(files))=='stop']
        if apply=='stop':
            for unit in pending:
                system('disable','--now',unit)
            for unit in units:
                inspect(unit)
        return
    if apply is not True:
        raise ValueError('invalid phase')
    failed=[unit for unit in units if inspect(unit)]
    for unit in failed:
        system('reset-failed',unit)
    # Keep the ownership metadata until last so interrupted cleanup can resume.
    for path in sorted(files,key=lambda p:p.name=='config.json'):
        path.unlink()
    if os.path.lexists(folder):
        folder.rmdir()
    if os.path.lexists(folder) or any(inspect(unit) for unit in units):
        raise ValueError('incomplete')


if __name__=='__main__':
    try:
        if os.geteuid()!=0:
            raise ValueError('notRoot')
        key,peers,apply=json.loads(sys.stdin.buffer.readline(8192))
        cleanup(Path('/etc/lightnet-links'),key,peers,apply)
        print('removed' if apply is True else 'ready')
    except Exception as exc:
        print('unsafe:'+reason(exc))
