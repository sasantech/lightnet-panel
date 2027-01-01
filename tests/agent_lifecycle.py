"""Isolated test only. systemctl is replaced by a fixture, no network devices."""
from pathlib import Path
import json
import sqlite3
import time
import links

assert Path('/run/lightnet-test-only').exists() and Path('/.dockerenv').exists()
for _ in range(120):
    if Path('/tmp/controller-ready').exists():
        break
    time.sleep(.25)
else:
    raise RuntimeError('No controller')
with sqlite3.connect('file:/data/light.db?mode=ro',uri=True) as db:
    hosts=json.loads(db.execute("select v from config where k='state'").fetchone()[0])['servers']
sid,=hosts
host=hosts[sid]
assert host['agentTunnels'] and not host.get('sshChecked')
key='f'*24
def remote(action,files=None):
    return links.remote('/data',hosts,{},sid,action,key,files)
profile=dict(kind='Lightnet',transport='tcp',direction='reverse',port=46123,forward=8081,target=8081,portForward='8081')
addresses=[host['address'],'192.0.2.2']
payload=links.release(profile)
assert remote('check',payload)=='checked'
assert remote('install',payload)=='installed'
assert remote('install',payload)=='current'
for port in (8081,8083):
    profile.update(forward=port,target=port,portForward=str(port))
    assert remote('status')=='stopped'
    assert remote('start',links.credentials(profile,addresses,key)[0])=='running'
    assert remote('status')=='running'
    assert remote('stop')=='stopped'
for phase in (False,'stop',True):
    links.cleanup_host('/data',hosts,{},sid,key,dict(address=addresses[0],peers=addresses[1:]),phase)
Path('/tmp/controller-done').touch()
print('PASS: engine preflight, upload, reuse, two configurations, start/status/stop and removal')
