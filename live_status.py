"""One read-only sampler per data volume. No Flask session or browser owns SSH work."""
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time

import monitoring
import topology
import server_access as ssh

STALE = 35
log = logging.getLogger(__name__)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def identities(state,tokens):
    hosts={sid:digest([ssh.identity(s),s.get('sshChecked'),s.get('sample'),tokens.get('ssh:'+sid)])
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
                if status in ('offline','partial','sshFailed','unavailable'):
                    prior=self.failures.get((group,sid,key))
                    stamp=row.get('checked')
                    count=1 if prior is None else prior[1]+int(stamp!=prior[0])
                    failures[group,sid,key]=(stamp,min(count,2))
                    if count<2 and (not old or old['status'] not in ('offline','partial')):
                        row=old or dict(status='pending' if group=='servers' else 'connecting')
                elif status in ('pending','connecting','unknown') and old and old.get('checked'):
                    row=old
                records[group][sid]=dict(key=key,row=row)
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
            cfg=dict(db.execute("select k,v from config where k in ('state','tokens')"))
        state,tokens=json.loads(cfg['state']),json.loads(cfg['tokens'])
        keys=identities(state,tokens)
        servers=monitoring.snapshot(self.directory,state,tokens,True)
        graph=topology.snapshot(self.directory,state,tokens,True,None)
        self.merge(keys,servers,graph['links'])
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
