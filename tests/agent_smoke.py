"""Run inside a network-isolated personal image with a test CA and tmpfs DATA."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
from werkzeug.serving import make_server

from personal_app import app
from app import setup, connect

directory=Path(os.environ['DATA'])
password=secrets.token_urlsafe()
assert app.test_cli_runner().invoke(setup,input=(password+'\n')*2).exit_code==0
server=make_server('127.0.0.1',0,app,threaded=True,ssl_context=('/tls/cert','/tls/key'))
threading.Thread(target=server.serve_forever,daemon=True).start()
base='https://127.0.0.1:'+str(server.server_port)
client=app.test_client()
def post(op,**data):
    client.get('/',base_url=base)
    with client.session_transaction(base_url=base) as session:
        csrf=session['csrf']
    result=client.post('/api/'+op,json=data,headers={'X-CSRF':csrf},base_url=base)
    assert result.status_code==200,op
    return result.json['data']

post('login',username='admin',password=password)
inv=post('server',label='Test Agent',address='192.0.2.35',connection='agent')
sid=inv['id']
guest=app.test_client()
assert guest.post('/api/state',json={}).status_code==401
assert guest.get('/agent/install').status_code==200
binary=Path('/app/agent/lightnet-agent')
assert guest.get('/agent/linux-amd64').data==binary.read_bytes()
assert guest.post('/agent/check').data==b'lightnet-agent-ok'
assert b'HTTPS OK' in subprocess.check_output([str(binary),'diagnose',base])
assert subprocess.run([str(binary),'diagnose',base.replace('https:', 'http:')],capture_output=True).returncode!=0
pair=[str(binary),'pair',base]
credential=subprocess.check_output(pair,input=inv['code'].encode())
assert subprocess.run(pair,input=inv['code'].encode(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode!=0
(directory/'connection').write_bytes(credential)
child=subprocess.Popen([str(binary)],env=dict(os.environ,CREDENTIALS_DIRECTORY=str(directory)))
try:
    end=time.monotonic()+18
    first=None
    while time.monotonic()<end:
        assert child.poll() is None
        row=post('metrics').get(sid,{})
        if row.get('status')=='online':
            assert row['version']=='1.3.2' and row['disk'][1]>0 and row['ram'][1]>0 and row['uptime']>0
            first=first or row['checked']
            if first<row['checked']:
                break
        time.sleep(1)
    else:
        raise AssertionError('No fresh sample')
    post('lightnetAgent',id=sid,action='revoke')
    assert child.wait(timeout=10)==0
    assert post('metrics')[sid]['status']=='unverified' and post('state')['servers'][sid]['accessMode']=='agent'
    print('PASS: HTTPS pairing, replay rejection, two live samples, revoke and agent exit')
finally:
    if child.poll() is None:
        child.kill()
        child.wait()
    server.shutdown()
