#!/usr/bin/python3
"""Root-owned helper for one fixed systemd template. Receives JSON only on stdin."""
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
    backpack=unit.startswith('lightnet-backpack@')
    if backpack != (op=='startBackpack'):
        return 'serviceFailed'
    if backpack:
        binary=Path('/opt/lightnet/bin/backpack')
        if not binary.is_file() or not os.access(binary,os.X_OK) or hashlib.sha256(binary.read_bytes()).hexdigest()!='46a7251c864e6b15021abe75255764ee07360d1b86af80e6b36b45b6aed176a8':
            return 'backpackMissing'
        required.add('backpack.toml')
    elif not unit.startswith('lightnet-native@'):
        required.update(('ca.crt','host.crt','host.key'))
    if set(request['files'])!=required:
        return 'serviceFailed'
    for filename in ('config.json','ca.crt','host.crt','host.key','backpack.toml'):
        if filename not in required:
            (folder/filename).unlink(missing_ok=True)
        else:
            (folder/filename).write_text(request['files'][filename])
    system('enable','--now').check_returncode()
    if backpack:
        time.sleep(1)
    return state()


if __name__=='__main__':
    os.umask(0o077)
    try:
        print(control(json.loads(sys.stdin.buffer.readline(32768))))
    except Exception:
        print('serviceFailed')
