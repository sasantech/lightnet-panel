"""Private Telegram settings and a durable outbox owned by the monitoring leader."""
import json
import logging
import re
import secrets
import threading
import time

import inventory
from adapters import Failure

FLAGS=('enabled','servers','tunnels','recovery')


def load(db):
    row=db.execute("select v from config where k='telegram'").fetchone()
    return json.loads(row[0]) if row else {}


def public(cfg):
    return dict(configured=bool(cfg.get('secret')),chat=cfg.get('chat',''),
                **{k:cfg.get(k,k!='enabled') for k in FLAGS})


def clear(db):
    db.execute("delete from config where k in ('telegram','telegramSeen')")
    db.execute("delete from telegram_queue")


def configure(db,directory,d):
    if d.get('disconnect') is True:
        clear(db)
        return public({})
    cfg=load(db)
    token=d.get('botToken','').strip()
    chat=d.get('chat','').strip()
    if not re.fullmatch(r'(?:-?[1-9][0-9]{0,18}|@[a-zA-Z][a-zA-Z0-9_]{3,31})',chat):
        raise Failure('telegramChat')
    if token:
        if not re.fullmatch(r'[0-9]{5,16}:[a-zA-Z0-9_-]{25,100}',token):
            raise Failure('telegramToken')
        cfg['secret']=inventory.vault(directory).encrypt(token.encode()).decode()
    if not cfg.get('secret'):
        raise Failure('telegramToken')
    if any(type(d.get(k)) is not bool for k in FLAGS) or (d['enabled'] and not any(d[k] for k in FLAGS[1:])):
        raise Failure('telegramEvents')
    cfg.update({k:d[k] for k in FLAGS})
    cfg.update(chat=chat,language='fa' if d.get('language')=='fa' else 'en')
    cfg['revision']=secrets.token_hex(12)
    clear(db)
    db.execute("insert into config values('telegram',?)",(json.dumps(cfg),))
    return public(cfg)


def deliver(directory,path,cfg,text):
    import provider_bridge
    try:
        token=inventory.vault(directory).decrypt(cfg['secret'].encode()).decode()
        if not path or provider_bridge.fetch(path,'telegram',token,dict(chat=cfg['chat'],text=text)) is not True:
            raise ValueError()
    except Exception:
        raise Failure('telegramFailed') from None


def describe(state,key,server=False):
    def name(sid):
        host=state['servers'].get(sid,{})
        return ' '.join((host.get('label') or host.get('name') or sid).split())[:80]
    if server:
        return name(key)
    v=state['tunnels'][key]
    mode=v.get('ipxProfile') or v.get('transport','')
    family='Backpack' if v.get('kind')=='Backpack' else 'Backhaul'
    return f"{name(v['source'])} → {name(v['destination'])} · {family} {mode.upper()} · {v.get('port','')} · #{key[-6:]}"


def queue(db,state,title,subject):
    panel=' '.join((state.get('settings',{}).get('title') or 'Lightnet').split())[:60]
    text=f"{panel} · {title}\n{subject}\n{time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime())}"
    db.execute("insert into telegram_queue(body,tries,due) values(?,0,0)",(text,))


def recovery_event(db,state,key,result,index=None):
    cfg=load(db)
    if not cfg.get('enabled') or not cfg['recovery'] or result=='skipped':
        return
    fa=cfg.get('language')=='fa'
    title=('🔄 بازیابی خودکار · درخواست شروع ارسال شد' if fa else '🔄 Auto Recovery · start requested') if result=='queued' else (
           '⚠️ بازیابی خودکار ناموفق' if fa else '⚠️ Auto Recovery failed')
    if index is not None:
        title+=' · '+(('مبدأ','مقصد') if fa else ('source','destination'))[index]
    queue(db,state,title,describe(state,key))


def observe(db,state,frame):
    cfg=load(db)
    if not cfg.get('enabled'):
        return
    saved=db.execute("select v from config where k='telegramSeen'").fetchone()
    seen=json.loads(saved[0]) if saved else {}
    fa=cfg.get('language')=='fa'
    current={}
    for group,kind in [('servers','servers'),('links','tunnels')]:
        if not cfg[kind]:
            continue
        server=kind=='servers'
        for key,v in state[kind].items():
            if server and (v.get('sample') or not (v.get('sshChecked') or v.get('agentPaired'))):
                continue
            if not server and not inventory.managed(v):
                continue
            tag=kind+':'+key
            prev=seen.get(tag)
            status=frame[group].get(key,{}).get('status')
            if status==('online' if server else 'running'):
                up=True
            elif status in (('offline','sshFailed','unavailable') if server else ('partial','stopped')):
                up=False
            else:
                if prev is not None:
                    current[tag]=prev
                continue
            current[tag]=up
            if prev is None or prev==up:
                continue
            subject=('سرور' if server else 'تونل') if fa else ('Server' if server else 'Tunnel')
            event=('وصل شد' if up else 'قطع شد') if fa else ('connected' if up else 'disconnected')
            if not up and server:
                method='Agent' if frame[group].get(key,{}).get('agent') else 'SSH'
                event=f'· دسترسی {method} قطع شد' if fa else f'disconnected · {method} unavailable'
            queue(db,state,('🟢 ' if up else '🔴 ')+subject+' '+event,describe(state,key,server))
    if current!=seen:
        db.execute("insert or replace into config values('telegramSeen',?)",(json.dumps(current),))


class Sender:
    def __init__(self,directory,connect,path):
        self.directory,self.connect,self.path=directory,connect,path
        self.active=threading.Lock()
        self.next=0

    def tick(self,state,frame):
        with self.connect() as db:
            db.execute('begin immediate')
            observe(db,state,frame)
            row=db.execute('select id,body,tries,due from telegram_queue order by id limit 1').fetchone()
        if row and row[3]<=time.time() and self.next<=time.monotonic() and self.active.acquire(False):
            threading.Thread(target=self.send,args=(row,),daemon=True,name='alert-sender').start()

    def send(self,row):
        key,text,tries,_=row
        try:
            with self.connect() as db:
                db.execute('begin')
                cfg=load(db)
                if not cfg.get('enabled') or not db.execute('select 1 from telegram_queue where id=?',(key,)).fetchone():
                    return
            try:
                deliver(self.directory,self.path,cfg,text)
                result='ok'
            except Failure:
                result='telegramFailed'
            with self.connect() as db:
                if result=='ok' or tries>=3:
                    db.execute('delete from telegram_queue where id=?',(key,))
                    db.execute("insert into audit values(unixepoch(),'system','telegramAlert','',?)",(result,))
                else:
                    db.execute('update telegram_queue set tries=tries+1,due=? where id=?',
                               (int(time.time())+15*2**tries,key))
        except Exception:
            logging.warning('Telegram outbox unavailable')
        finally:
            self.next=time.monotonic()+1
            self.active.release()
