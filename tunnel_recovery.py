"""Opt-in recovery of failed, already-enabled services. No provisioning."""
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import re
import secrets
import shlex
import threading
import time

from adapters import check
import inventory
import telegram_alerts
import server_access as ssh


@contextmanager
def guard(directory, key, *, wait=True, skip_busy=False):
    if not isinstance(key,str) or not re.fullmatch('[a-f0-9]{24}',key):
        yield True
        return
    with (Path(directory)/('.operation-'+key)).open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX if wait and not skip_busy else fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            if not skip_busy:
                raise
            yield False
            return
        yield True


CHANGE_TIMEOUT=180


def expired(v):
    stamp=v.get('checked')
    return v.get('status')=='changing' and (
        not isinstance(stamp,(int,float)) or time.time()-stamp>=CHANGE_TIMEOUT)


def resume_monitoring(directory,connect,tunnels):
    """Release abandoned reservations only. Never invoke SSH or replay an operation."""
    changed=False
    for key,seen in tunnels.items():
        if not expired(seen) or not re.fullmatch('[a-f0-9]{24}',key):
            continue
        try:
            # A slow worker still owns the same lock, even after the timeout.
            with guard(directory,key,wait=False), connect() as db:
                db.execute('begin immediate')
                state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
                v=state['tunnels'].get(key)
                if v!=seen or not expired(v):
                    continue
                v.pop('cleanupReservation',None)
                v.pop('pendingProfile',None)
                v.update(status='unknown',armed=False,error=v.get('error') or 'operationInterrupted')
                db.execute("update config set v=? where k='state'",(json.dumps(state),))
                changed=True
        except BlockingIOError:
            continue
    return changed


def configure(tunnel,data):
    check(inventory.managed(tunnel) and tunnel.get('status')!='changing')
    enabled,limit,delay=(data.get(k) for k in ('enabled','limit','delay'))
    check(type(enabled) is bool and type(limit) is int and 1<=limit<=10
          and type(delay) is int and 30<=delay<=3600)
    tunnel['recovery']=dict(enabled=enabled,limit=limit,delay=delay)
    tunnel['armed']=enabled and tunnel.get('status')=='running' and not tunnel.get('manualStop')
    tunnel['recoveryId']=secrets.token_hex(12)
    return tunnel['recovery']


def policy(v):
    cfg=v.get('recovery') or {}
    return (cfg.get('enabled') is True and v.get('armed') is True and not v.get('manualStop')
            and v.get('status') in ('running','partial') and v.get('recoveryId')
            and type(cfg.get('limit')) is int and 1<=cfg['limit']<=10
            and type(cfg.get('delay')) is int and 30<=cfg['delay']<=3600)


# Only the fixed unit matching the on-disk configuration may be started.
START=r"""
import json,pathlib,re,subprocess,sys
key,peer=json.loads(sys.stdin.readline())
assert re.fullmatch('[a-f0-9]{24}',key)
cfg=json.loads((pathlib.Path('/etc/lightnet-links')/key/'config.json').read_text())
if cfg['Peer']!=peer: sys.exit(1)
mode=cfg['Mode']
family=mode if mode in ('backpack','bpraw','bpnet','bpl3','tun') else 'link'
if mode=='tun' and cfg.get('IPX') in ('gre','ipip'): family='native'
unit='lightnet-'+family+'@'+key+'.service'
def system(*args):
    return subprocess.check_output(['/usr/bin/systemctl',*args,unit],stderr=subprocess.DEVNULL,timeout=4).strip()
if system('is-enabled')!=b'enabled': sys.exit(1)
if system('show','-p','ActiveState','--value') in (b'failed',b'inactive'):
    system('--no-block','start')
    print('queued')
else:
    print('skipped')
"""


def start_side(directory,state,tokens,key,index):
    import tunnel_worker
    v=state['tunnels'][key]
    sid=v[['source','destination'][index]]
    data=dict(tunnels={key:v},servers={k:state['servers'][k] for k in (v['source'],v['destination'])})
    return tunnel_worker.invoke('recovery','start',directory,data,tokens,sid,key,index)


def _start_side(directory,state,tokens,key,index):
    v=state['tunnels'][key]
    ids=[v['source'],v['destination']]
    sid=ids[index]
    host=state['servers'][sid]
    peer=state['servers'][ids[1-index]]['address']
    check(not host.get('sample') and (ssh.agent_gateway.native(host) or host.get('sshChecked') and 'ssh:'+sid in tokens))
    check(v['installedHosts'][sid]['address']==host['address'] and peer in v['installedHosts'][sid]['peers'])
    def start(transport,sock):
        check(sock.getpeername()[0]==host['address'])
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(15)
            ssh.task(channel,"recover",shlex.join(['python3','-I','-c',START]))
            channel.sendall((json.dumps([key,peer])+'\n').encode())
            result=channel.makefile('rb').readline(32).strip()
            check(result in (b'queued',b'skipped'))
            return result.decode()
    return ssh.tunnel_session(directory,sid,host,tokens,None,False,None,monitor=start)


class Recovery:
    def __init__(self,directory,connect):
        self.directory,self.connect=directory,connect
        self.pending=set()
        self.streak={}

    def observe(self,state,rows):
        now=time.time()
        for key in list(self.streak):
            if key not in rows:
                del self.streak[key]
        for key,row in rows.items():
            v=state['tunnels'][key]
            if not policy(v) or not re.fullmatch('[a-f0-9]{24}',key):
                self.streak.pop(key,None)
                continue
            stamp=row.get('checked') or 0
            sides=tuple(row.get('failedSides',[]))
            seq=self.streak.setdefault(key,{})
            if seq.get('id')!=v['recoveryId']:
                seq.clear()
                seq.update(id=v['recoveryId'],count=0,last=0)
                with self.connect() as db:
                    saved=db.execute("select v from config where k=?",('retry:'+key,)).fetchone()
                if saved and json.loads(saved[0])['id']==seq['id']:
                    seq.update(json.loads(saved[0]))
            if stamp!=seq.get('stamp'):
                if stamp-seq.get('stamp',0)>30:
                    seq.pop('healthy',None)
                if row['status']=='running' and 0<=now-stamp<25:
                    seq.setdefault('healthy',stamp)
                    if seq['count'] and stamp-seq['healthy']>=60 and key not in self.pending:
                        seq.update(count=0,last=0)
                        self.persist(key,seq)
                else:
                    seq.pop('healthy',None)
                seq['hits']=1+seq.get('hits',0) if sides and sides==seq.get('sides') and 0<stamp-seq['stamp']<30 else 1
                seq.update(stamp=stamp,sides=sides)
            cfg=v['recovery']
            if (sides and row['status']=='partial' and seq.get('hits',0)>=2 and 0<=now-stamp<25
                    and seq['count']<cfg['limit'] and now-seq['last']>=cfg['delay']
                    and key not in self.pending and len(self.pending)<2):
                seq.update(count=seq['count']+1,last=int(now))
                self.persist(key,seq)
                self.pending.add(key)
                threading.Thread(target=self.run,args=(key,v.copy(),sides,stamp),daemon=True).start()
            row.update(attempts=seq['count'],lastAttempt=seq['last'],recovering=key in self.pending)

    def persist(self,key,seq):
        with self.connect() as db:
            db.execute("insert or replace into config values(?,?)",('retry:'+key,json.dumps({k:seq[k] for k in ('id','count','last')})))

    def run(self,key,expected,sides,stamp):
        try:
            for index in sides:
                with guard(self.directory,key):
                    with self.connect() as db:
                        cfg=dict(db.execute("select k,v from config where k in ('state','tokens')"))
                    state=json.loads(cfg['state'])
                    if state['tunnels'].get(key)!=expected or not policy(expected) or not 0<=time.time()-stamp<30:
                        return
                    try:
                        result=start_side(self.directory,state,json.loads(cfg['tokens']),key,index)
                    except Exception:
                        result='failed'
                    with self.connect() as db:
                        db.execute("insert into audit values(unixepoch(),'system','autoRecovery',?,?)",(key,result))
                        telegram_alerts.recovery_event(db,state,key,result,index)
        finally:
            self.pending.discard(key)
