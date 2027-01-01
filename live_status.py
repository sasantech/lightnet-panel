"""One background sampler per data volume with opt-in service recovery."""
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time

import tunnel_recovery as recovery
import agent_api
import monitoring
import telegram_alerts
import topology
import server_access as ssh

STALE = 35
log = logging.getLogger(__name__)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def identities(state,tokens):
    hosts={sid:digest([ssh.identity(s),s.get('sshChecked'),s.get('sample'),tokens.get('ssh:'+sid)]
                      +([s['agentBinding'],s.get('agentPaired'),s.get('agentTunnels'),s.get('agentPermissions'),agent_api.mode(s)] if s.get('agentBinding') else []))
           for sid,s in state['servers'].items()}
    links={tid:digest([v,hosts.get(v.get('source')),hosts.get(v.get('destination'))])
           for tid,v in state['tunnels'].items()}
    return dict(servers=hosts,links=links)


def aged(row,now):
    if row.get('checked') and row['status'] not in ('stopped','changing') and not 0<=now-row['checked']<STALE:
        return dict(status='stale',checked=row['checked'])
    return row


class LiveStatus:
    def __init__(self,directory,connect):
        self.directory=directory
        self.connect=connect
        self.recovery=recovery.Recovery(directory,connect)
        self.alerts=telegram_alerts.Sender(directory,connect,os.getenv('LIGHTNET_PROVIDER_SOCKET'))
        self.path=Path(directory)/'monitor-status.json'
        self.changed=threading.Condition()
        self.slots=threading.BoundedSemaphore(2)
        self.records={}
        self.failures={}
        self.last_save=0
        self.dirty=False
        self.version=0
        self.restore()

    def restore(self):
        try:
            data=json.loads(self.path.read_text())
            if isinstance(data,dict) and all(isinstance(data.get(k),dict) for k in ('servers','links')):
                with self.changed:
                    self.records=data
        except (OSError,ValueError):
            pass

    def save(self):
        # Keep the cache separate from backups, account data and inventory revisions.
        tmp=None
        try:
            with tempfile.NamedTemporaryFile('w',dir=self.directory,delete=False) as out:
                tmp=Path(out.name)
                json.dump(self.records,out,separators=(',',':'))
            os.replace(tmp,self.path)
            self.dirty=False
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    @staticmethod
    def track(row,prev):
        # Keep bounded five-minute buckets on disk; only send the summary and sparkline.
        hist=dict(prev.get('history',{}))
        ts=row.get('checked') or 0
        if row['status'] in ('running','partial') and ts>hist.get('stamp',0):
            ok=row['status']=='running'
            buckets=[b[:] for b in hist.get('buckets',[]) if b[0]>ts-86400]
            slot=int(ts//300)*300
            if not buckets or buckets[-1][0]!=slot:
                buckets.append([slot,0,0])
            buckets[-1][1]+=int(ok)
            buckets[-1][2]+=1
            hist.update(buckets=buckets,stamp=ts)
            if not ok:
                hist.setdefault('outage',ts)
            elif 'outage' in hist:
                hist['lastDown']=hist.pop('outage')
                hist['duration']=ts-hist['lastDown']
            if 'lost' in row and row.get('probeTime')!=hist.get('probe'):
                hist.update(loss=(hist.get('loss',[])+[row['lost']])[-30:],probe=row['probeTime'])
            if 'ping' in row:
                hist['delays']=(hist.get('delays',[])+[row['ping']])[-30:]
            hist['trend']=(hist.get('trend',[])+[[ts,row.get('ping'),*row.get('rate',[None,None])]])[-30:]
        if hist.get('buckets'):
            buckets=hist['buckets']
            row.update(availability=round(100*sum(b[1] for b in buckets)/sum(b[2] for b in buckets),2),
                       observations=sum(b[2] for b in buckets),trend=hist.get('trend',[]),
                       lastDown=hist.get('outage',hist.get('lastDown')),
                       duration=ts-hist['outage'] if 'outage' in hist else hist.get('duration'))
            if hist.get('loss'):
                row['loss']=round(100*sum(hist['loss'])/len(hist['loss']),1)
            delays=hist.get('delays',[])
            if len(delays)>1:
                row['jitter']=round(sum(abs(a-b) for a,b in zip(delays,delays[1:]))/(len(delays)-1),2)
        return hist

    def merge(self,keys,metrics,links):
        records={}
        failures={}
        for group,frame in [('servers',metrics),('links',links)]:
            records[group]={}
            for sid,row in frame.items():
                key=keys[group][sid]
                previous=self.records.get(group,{}).get(sid,{})
                old=previous.get('row') if previous.get('key')==key else None
                status=row['status']
                # Repeated reads of one sample never count as additional failures.
                if not row.get('agent') and status in ('offline','partial','sshFailed','unavailable'):
                    prior=self.failures.get((group,sid,key))
                    stamp=row.get('checked')
                    count=1 if prior is None else prior[1]+int(stamp!=prior[0])
                    failures[group,sid,key]=(stamp,min(count,2))
                    if count<2 and (not old or old['status'] not in ('offline','partial')):
                        row=old or dict(status='pending' if group=='servers' else 'connecting')
                elif status in ('pending','connecting','unknown') and old and old.get('checked'):
                    row=old
                item=records[group][sid]=dict(key=key,row=dict(row))
                if group=='links' and row['status'] not in ('changing','stopped'):
                    item['history']=self.track(item['row'],previous if old else {})
        self.failures=failures
        if records!=self.records:
            with self.changed:
                self.records=records
                self.dirty=True
                self.version+=1
                self.changed.notify_all()

    def view(self,keys=None):
        now=time.time()
        with self.changed:
            return {group:{sid:aged(item['row'],now) for sid,item in self.records.get(group,{}).items()
                           if keys is None or keys[group].get(sid)==item['key']}
                    for group in ('servers','links')}

    def tick(self):
        with self.connect() as db:
            cfg=dict(db.execute("select k,v from config where k in ('state','tokens','telegram')"))
        state,tokens=json.loads(cfg['state']),json.loads(cfg['tokens'])
        if recovery.resume_monitoring(self.directory,self.connect,state['tunnels']):
            # Reload the committed snapshot before sampling either endpoint.
            with self.connect() as db:
                cfg=dict(db.execute("select k,v from config where k in ('state','tokens','telegram')"))
            state,tokens=json.loads(cfg['state']),json.loads(cfg['tokens'])
        keys=identities(state,tokens)
        servers=agent_api.monitor(self.connect,self.directory,state,tokens,True)
        graph=topology.snapshot(self.directory,state,tokens,True,None)
        try:
            self.recovery.observe(state,graph['links'])
        except Exception as exc:
            log.warning('Recovery scheduler unavailable (%s)',type(exc).__name__)
        self.merge(keys,servers,graph['links'])
        if self.alerts.path and json.loads(cfg.get('telegram','{}')).get('enabled'):
            try:
                self.alerts.tick(state,self.view(keys))
            except Exception:
                log.warning('Telegram status check unavailable')
        if self.dirty and time.monotonic()-self.last_save>=5:
            self.last_save=time.monotonic()
            self.save()

    def run(self):
        with (self.path.parent/'monitor.lock').open('a') as lock:
            while True:
                try:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.restore()
                    time.sleep(2)
            monitoring.background=True
            while True:
                try:
                    self.tick()
                except Exception as exc:
                    log.warning('Monitoring tick failed (%s)',type(exc).__name__)
                time.sleep(1)

    def start(self):
        threading.Thread(target=self.run,daemon=True,name='panel-monitor').start()
        return self
