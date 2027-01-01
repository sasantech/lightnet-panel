"""Outbound-only Linux telemetry. No remote command or inventory access."""
import hashlib
import json
from pathlib import Path
import re
import secrets
import time

from flask import Blueprint, Response, request, send_file
from adapters import check

assets=Path(__file__).parent/'agent'
TTL=600
OFFLINE=20


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def local_port(host):
    grants=host.get('agentPermissions',[])
    return host.get('sshPort',22) if any(k in grants for k in ('terminal','reboot')) else 0


def manage(db,sid,host,action):
    check(host and not any(host.get(k) for k in ('sample','pendingSince','deletingSince')))
    check(action in ('issue','revoke'))
    db.execute('delete from agents where sid=?',(sid,))
    host.pop('agentPort',None)
    host.pop('agentTunnels',None)
    host.pop('agentPaired',None)
    host.pop('agentBinding',None)
    if action=='revoke':
        return dict(id=sid)
    code=secrets.token_hex(32)
    expires=int(time.time())+TTL
    host['agentBinding']=secrets.token_hex(12)
    db.execute('insert into agents(sid,binding,invite,expires) values(?,?,?,?)',
               (sid,host['agentBinding'],digest(code),expires))
    return dict(id=sid,code=code,expires=expires,binding=host['agentBinding'],
                tunnels='tunnels' in host.get('agentPermissions',[]),localSSH=local_port(host))


def valid(data):
    def number(x,limit):
        return type(x) in (float,int) and 0<=x<=limit
    def size(pair):
        return (isinstance(pair,list) and len(pair)==2 and all(type(n) is int for n in pair)
                and 0<=pair[0]<=pair[1]<=2**53 and pair[1]>0)
    return (isinstance(data,dict) and set(data)=={'cpu','ram','disk','uptime','ping','version'}
            and number(data['cpu'],100) and number(data['ping'],60000)
            and type(data['uptime']) is int and number(data['uptime'],10**11)
            and size(data['ram']) and size(data['disk']) and isinstance(data['version'],str)
            and re.fullmatch(r'[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}',data['version']))


def mode(host):
    return host.get('accessMode','auto' if host.get('agentBinding') else 'ssh')


def monitor(connect,directory,state,tokens,enabled,after=None):
    import monitoring
    samples={}
    snapshot(connect,state,samples)
    direct={}
    for sid,host in state['servers'].items():
        route=mode(host)
        sample=samples.get(sid,{})
        fallback=route=='auto' and sample.get('status')!='online' and host.get('sshChecked') and 'ssh:'+sid in tokens
        if route=='ssh' or fallback or (route=='auto' and not host.get('agentBinding')):
            direct[sid]=dict(host,accessMode="ssh")
            samples.pop(sid,None)
        elif not sample:
            samples[sid]=dict(status='unverified',agent=True)
    view=dict(state,servers=direct)
    metrics=monitoring.snapshot(directory,view,tokens,enabled,after)
    metrics.update(samples)
    return metrics


def snapshot(connect,state,frame):
    hosts={sid:v for sid,v in state['servers'].items() if v.get('agentBinding')}
    if not hosts:
        return
    now=int(time.time())
    with connect() as db:
        for sid,binding,expires,checked,raw in db.execute('select sid,binding,expires,checked,sample from agents'):
            host=hosts.get(sid)
            if not host or host['agentBinding']!=binding:
                continue
            if checked and 0<=now-checked<OFFLINE:
                data=json.loads(raw)
                frame[sid]=dict(data,status='online',agent=True,binding=binding,checked=checked,revision=checked)
            elif checked or now>=expires:
                frame[sid]=dict(status='offline',agent=True,lastSeen=checked)
            else:
                frame[sid]=dict(status='pending',agent=True)


def release():
    path=assets/'release.json'
    return json.loads(path.read_text()) if path.is_file() else None


def routes(connect):
    bp=Blueprint('lightnet_agent',__name__,url_prefix='/agent')

    @bp.post('/check')
    def check_panel():
        # No credentials or database writes. Probe the same HTTPS upstream as pairing.
        return Response('lightnet-agent-ok',mimetype='text/plain',headers={'Cache-Control':'no-store'})

    @bp.get('/linux-amd64')
    def binary():
        return send_file(assets/'lightnet-agent',mimetype='application/octet-stream')

    @bp.get('/controller')
    def controller():
        return send_file(assets/'controller.pyz',mimetype='application/octet-stream')

    @bp.get('/install')
    def install():
        checksum=hashlib.sha256((assets/'lightnet-agent').read_bytes()).hexdigest()
        script=(assets/'install.sh').read_text().replace('@SHA256@',checksum).replace('@SOURCE@','panel')
        if (assets/'controller.pyz').exists():
            digest=hashlib.sha256((assets/'controller.pyz').read_bytes()).hexdigest()
            script=script.replace('@CONTROLLER@',digest)
        return Response(script,mimetype='text/plain')

    def bearer():
        header=request.headers.get('Authorization','')
        if re.fullmatch('Bearer [a-f0-9]{64}',header):
            return digest(header[7:])

    @bp.post('/pair')
    def pair():
        invite=bearer()
        if not invite:
            return {},401
        with connect() as db:
            db.execute('begin immediate')
            row=db.execute('select sid,binding from agents where invite=? and expires>unixepoch()',(invite,)).fetchone()
            if not row:
                return {},401
            sid,binding=row
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            host=state['servers'].get(sid,{})
            if host.get('agentBinding')!=binding:
                return {},401
            body=request.get_json(silent=True)
            port=body.get('localSSH',0) if isinstance(body,dict) else 0
            tunnels=body.get('tunnels',False) if isinstance(body,dict) else False
            if type(port)!=int or port!=local_port(host) or tunnels is not ('tunnels' in host.get('agentPermissions',[])):
                return {},409
            host['agentPort']=port
            host['agentTunnels']=tunnels
            key=secrets.token_hex(32)
            host['agentPaired']=True
            db.execute('update agents set invite=null,secret=?,expires=unixepoch()+? where sid=?',
                       (digest(key),OFFLINE,sid))
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
            db.execute("insert into audit values(unixepoch(),'agent','paired',?,'ok')",(sid,))
        return dict(token=key)

    @bp.post('/metrics')
    def metrics():
        key=bearer()
        if not key:
            return {},401
        if not request.content_length or request.content_length>2048:
            return {},413
        data=request.get_json(silent=True)
        if not valid(data):
            return {},400
        with connect() as db:
            result=db.execute('update agents set sample=?,checked=unixepoch() where secret=? and (checked is null or checked<=unixepoch()-2)',
                              (json.dumps(data),key))
            if not result.rowcount:
                if db.execute('select 1 from agents where secret=?',(key,)).fetchone():
                    return {},429
                return {},401
        return {}
    return bp
