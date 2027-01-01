"""Loopback-only test behind the actual nginx proxy. No host commands executed."""
import sys
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
import requests
import socket, threading

assert Path('/tmp/test-password').is_file()

base='https://127.0.0.1:8443'
client=requests.Session()
client.verify='/tls/cert'
for _ in range(60):
    try:
        index=client.get(base,timeout=2)
        if index.ok:
            break
    except requests.RequestException:
        pass
    time.sleep(.25)
else:
    raise RuntimeError('No web entry point')

def api(op,expected=200,**body):
    csrf=re.search('name="csrf" content="([^"]+)',client.get(base).text)[1]
    result=client.post(base+'/api/'+op,headers={'X-CSRF':csrf},json=body,timeout=20)
    value=result.json()
    assert result.status_code==expected,(op,result.status_code,value.get('error'))
    return value

api('login',username='admin',password=Path('/tmp/test-password').read_text())
assert os.geteuid()==0 and Path('/run/lightnet-test-only').is_file()
script=api('state')['data']['agentProbe']
assert client.get(base+'/agent/check-wss',timeout=3).status_code==400
for mode in ('tls','https','wss'):
    result=subprocess.run([sys.executable,'-',base+'/agent/check',mode],input=script,
                          capture_output=True,text=True,timeout=25)
    print(result.stdout,flush=True)
    assert result.returncode==0 and 'success=5/5' in result.stdout,result.stderr
listener=socket.socket(socket.AF_UNIX)
listener.bind('/run/lightnet-agent-tunnels.sock')
listener.listen()
def serve():
    while True:
        ch,_=listener.accept()
        with ch:
            subprocess.run([sys.executable,'-I','-u','/app/agent/controller.pyz'],
                           stdin=ch,stdout=ch,timeout=25,check=True)
threading.Thread(target=serve,daemon=True).start()
invite=api('server',label='Test Controller',address='192.0.2.1',connection='agent',
           agentPermissions=['tunnels'])['data']
sid=invite['id']
assert invite['tunnels'] and not invite['localSSH']
agent='/app/agent/lightnet-agent'
creds=subprocess.check_output([agent,'pair',base,'--tunnels'],input=invite['code'].encode())
Path('/tmp/connection').write_bytes(creds)
child=subprocess.Popen([agent],env=dict(os.environ,CREDENTIALS_DIRECTORY='/tmp'))
try:
    time.sleep(2)
    host=api('state')['data']['servers'][sid]
    assert host['agentTunnelReady'] and not host['sshSaved']
    report=api('engineStatus',id=sid)['data']
    assert report['lightnet-link']['status']=='missing'
    if Path('/app/lifecycle.py').exists():
        Path('/tmp/controller-ready').touch()
        for _ in range(180):
            if Path('/tmp/controller-done').exists():
                break
            time.sleep(.25)
        else:
            raise RuntimeError('Lifecycle failed')
        assert not (Path('/etc/lightnet-links')/('f'*24)).exists()
    api('terminal',id=sid,expected=400)
    assert api('reboot',id=sid,expected=400)['error']=='agentDenied'
    api('lightnetAgent',id=sid,action='revoke')
    assert child.wait(timeout=12)==0
    assert not api('state')['data']['servers'][sid]['agentTunnelReady']
    print('PASS: Agent tunnel controller over TLS, no SSH credentials or sshd, denied terminal and reboot, revocation')
finally:
    if child.poll() is None:
        child.kill()
        child.wait()
    listener.close()
