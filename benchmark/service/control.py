#!/usr/bin/python3
"""Root-owned helper for one fixed systemd template. Receives JSON only on stdin."""
import fcntl
import hashlib
import time
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def control(request):
    name=request['id']
    if not re.fullmatch('[a-f0-9]{24}',name):
        raise ValueError()
    def unit_for(cfg):
        family='link'
        if cfg.get('Mode')=='backpack':
            family='backpack'
        if cfg.get('Mode') in ('bpnet','bpraw','bpl3'):
            family=cfg['Mode']
        if cfg.get('Mode')=='tun':
            family='native' if cfg.get('IPX') in ('gre','ipip') else 'tun'
        return f'lightnet-{family}@{name}.service'
    unit=unit_for({})
    folder=Path('/etc/lightnet-links')/name
    if (folder/'config.json').is_file():
        unit=unit_for(json.loads((folder/'config.json').read_text()))
    def system(*args):
        return subprocess.run(['/usr/bin/systemctl',*args,unit],capture_output=True,timeout=15)
    def state():
        result=system('show','--property=ActiveState','--value')
        if result.returncode:
            raise OSError()
        current=result.stdout.strip()
        if current==b'active':
            if unit.startswith('lightnet-native@') and subprocess.run(
                    ['/usr/local/libexec/lightnet-native','status',name],capture_output=True,timeout=5).returncode:
                return 'unknown'
            return 'running'
        if current in (b'inactive',b'failed') and system('is-enabled').stdout.strip() in (b'disabled',b'static'):
            return 'stopped'
        return 'unknown'
    op=request['action']
    if op=='status':
        return state()
    if op=='stop':
        system('disable','--now').check_returncode()
        return state()
    if op not in ('start','startIPX','startBackpack','startReverse','startMulti') or state()!='stopped':
        return 'busy'
    folder.mkdir(exist_ok=True,mode=0o700)
    cfg=json.loads(request['files']['config.json'])
    if bool(cfg.get('Ports'))!=(op=='startMulti') or (op!='startMulti' and bool(cfg.get('Reverse'))!=(op=='startReverse')):
        return 'serviceFailed'
    unit=unit_for(cfg)
    required={'config.json'}
    direct=unit.startswith(('lightnet-bpnet@','lightnet-bpl3@'))
    backpack=direct or unit.startswith(('lightnet-bpraw@','lightnet-backpack@'))
    if direct:
        dev=cfg['Device']
        if dev not in ('bp'+name[:9],'bpawg'+name[:9]) or (Path('/sys/class/net')/dev).exists():
            return 'serviceFailed'
        if cfg['Carrier'] in ('awg','masque','xdi','sni') and not Path('/dev/net/tun').exists():
            return 'serviceFailed'
    if backpack != (op=='startBackpack'):
        return 'serviceFailed'
    if backpack:
        binary=Path('/opt/lightnet/bin/backpack-2.1.0')
        if not binary.is_file() or not os.access(binary,os.X_OK) or hashlib.sha256(binary.read_bytes()).hexdigest()!='68d4fc3d64c43a7cf6fe4a0d071ebfc278cddbe960d03684a0f5aff6f5d2e239':
            return 'backpackMissing'
        required.add('backpack.toml')
        if cfg.get('Helper'):
            if cfg['Helper']!='vision':
                required.update(('host.crt','host.key') if cfg['Side']==0 else ('ca.crt',))
            text=request['files']['backpack.toml']
            request['files']['backpack.toml']=text.replace('@CRED@',f'/run/credentials/{unit}/bp_').replace('@BIN@','/opt/lightnet/bin/bp210')
        if direct and cfg['Carrier']=='masque':
            required.update(('host.crt','host.key') if 'host.key' in request['files'] else ('ca.crt',))
    elif not unit.startswith('lightnet-native@'):
        required.update(('ca.crt','host.crt','host.key'))
    preset=request['files'].pop('performance','auto')
    limits={'auto':None,'balance':64,'turbo':128,'aggressive':192}
    if preset not in limits:
        return 'serviceFailed'
    if set(request['files'])!=required:
        return 'serviceFailed'
    for filename in ('config.json','ca.crt','host.crt','host.key','backpack.toml'):
        if filename not in required:
            (folder/filename).unlink(missing_ok=True)
        else:
            (folder/filename).write_text(request['files'][filename])
    env=folder/'runtime.env'
    if limits[preset] and 'backpack.toml' not in required and not unit.startswith('lightnet-native@'):
        env.write_text(f'GOMEMLIMIT={limits[preset]}MiB\n')
    else:
        env.unlink(missing_ok=True)
    system('enable','--now').check_returncode()
    if direct:
        for _ in range(24):
            if (Path('/sys/class/net')/dev).exists():
                break
            time.sleep(.25)
        else:
            system('disable','--now')
            return 'serviceFailed'
    elif backpack:
        time.sleep(1)
    return state()


if __name__=='__main__':
    os.umask(0o077)
    try:
        request=json.loads(sys.stdin.buffer.readline(32768))
        if request['action'].startswith('start'):
            with open('/run/lightnet-install.lock','a') as lock:
                fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                print(control(request))
        else:
            print(control(request))
    except Exception:
        print('serviceFailed')
