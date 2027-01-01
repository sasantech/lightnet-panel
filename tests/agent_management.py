"""Loopback-only test behind the actual nginx proxy. No host commands executed."""
import base64
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
import requests
from ssh_fixture import Echo

assert Path('/data/test-password').is_file()

class AgentEcho(Echo):
    def check_channel_exec_request(self,channel,command):
        if b'inspectCores' in command:
            channel.inspect_agent=True
            return True
        return super().check_channel_exec_request(channel,command)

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

api('login',username='admin',password=Path('/data/test-password').read_text())
password=secrets.token_urlsafe()
peer=AgentEcho(password)
port=peer.endpoint[1][1]
invite=api('server',label='Test Agent',address='192.0.2.1',connection='agent',agentPermissions=['terminal','tunnels'],
           sshUser='tester',sshPort=port,sshPassword=password)['data']
sid=invite['id']
assert invite['localSSH']==port
agent='/app/agent/lightnet-agent'
creds=subprocess.check_output([agent,'pair',base,str(port)],input=invite['code'].encode())
Path('/tmp/connection').write_bytes(creds)
child=subprocess.Popen([agent],env=dict(os.environ,CREDENTIALS_DIRECTORY='/tmp'))
try:
    time.sleep(2)
    prompt=api('ssh',id=sid)
    assert prompt['data']['route']=='agent'
    assert peer.logins==0
    assert api('ssh',id=sid,confirm=prompt['confirm'])['data']['route']=='agent'
    tab=api('terminal',id=sid)['data']
    assert tab['route']=='agent'
    ticket=tab['ticket']
    result=api('terminalIO',ticket=ticket,input='lightnet-check')['data']
    for _ in range(15):
        if result['output']:
            break
        time.sleep(.1)
        result=api('terminalIO',ticket=ticket)['data']
    assert base64.b64decode(result['output'])==b'lightnet-check'
    # The worker receives a synthetic inventory. No executable runs.
    logins=peer.logins
    report=api('engineStatus',id=sid)['data']
    assert report['backpack']['usageKnown'] and not report['backpack']['busy']
    assert peer.logins>logins
    assert api('reboot',id=sid,expected=400)['error']=='agentDenied'
    api('lightnetAgent',id=sid,action='revoke')
    assert api('terminalIO',ticket=ticket,expected=400)['error']=='closed'
    assert child.wait(timeout=12)==0
    print('PASS: Agent HTTPS, SSH fingerprint, PTY echo, worker authentication, denied reboot, revocation')
finally:
    if child.poll() is None:
        child.kill()
        child.wait()
    peer.listener.close()
