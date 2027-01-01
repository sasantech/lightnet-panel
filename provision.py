"""Reconcile accepted provider creates and deletes by ID. Background work only reads inventory."""
import ipaddress
import json
import threading
import time
from contextlib import closing

from adapters import Failure
import cloud_ops
import inventory
import vm_cloud
import server_access as ssh
import provider_bridge


def load(db):
    cfg=dict(db.execute("select k,v from config where k in ('state','tokens')"))
    return json.loads(cfg['state']),json.loads(cfg['tokens'])


def save(db,state):
    db.execute("update config set v=? where k='state'",(json.dumps(state),))


def manage_import(bridge,token,selected,provider=vm_cloud.MANAGE):
    op=dict(cmd='manageImport',selected=selected)
    if bridge:
        try:
            return provider_bridge.fetch(bridge,provider,token,op)
        except Failure as exc:
            # Older inventory readers only support credential import for ManageIt.
            if provider!=vm_cloud.DOPRAX or str(exc)!='invalid':
                raise
            return provider_bridge.fetch(bridge,provider,token),{}
    return cloud_ops.request(provider,token,op)


def store_login(config,sid,server,tokens,login):
    if not login or not config.get('SSH_ENABLED') or 'ssh:'+sid in tokens or server.get('sshUser'):
        return False
    try:
        ip=ipaddress.ip_address(server['address'])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            return False
    except ValueError:
        return False
    ssh.save_access(config['DATA'],sid,server.copy(),server,login,tokens)
    return True


def save_tokens(db,tokens):
    db.execute("update config set v=? where k='tokens'",(json.dumps(tokens),))


def create(execute,connect,config,account,provider,credential,spec,summary):
    result=execute(spec)
    auto=spec.get('autoSSH') is True and config.get('SSH_ENABLED')
    if auto:
        user='root' if provider in (cloud_ops.H,cloud_ops.L) else result.get('initialUsername')
        login=vm_cloud.login_fields(user,result.get('initialPassword'))
        if provider==vm_cloud.MANAGE:
            result.pop('initialUsername',None)
            result.pop('initialPassword',None)
        auto=bool(login) or provider==vm_cloud.MANAGE
    try:
        rid=cloud_ops.server_id(provider,str(result['reference']))
        sid=account+'-'+rid
        with closing(connect()) as db, db:
            db.execute("begin immediate")
            state,tokens=load(db)
            if tokens.get(account)!=credential or sid in state['servers']:
                return dict(result,linkFailed=True)
            state['servers'][sid]=dict(account=account,provider=provider,providerId=rid,
                name=spec['name'],region=spec['region'],country=summary.get('country',''),
                address='',status='provisioning',pendingSince=int(time.time()))
            if auto:
                # The public IP isn't assigned yet. Keep secrets outside state and exports.
                tokens['pendingSSH:'+sid]=inventory.vault(config['DATA']).encrypt(json.dumps(login).encode()).decode()
                save_tokens(db,tokens)
            save(db,state)
    except Exception:
        # Never suggest retrying a billable create after the provider accepted it.
        return dict(result,linkFailed=True)
    resume(connect,config,state,tokens)
    return dict(result,serverId=sid,sshPending=bool(auto))


def bind(server,row):
    if not server.get('pendingSince') or not row.get('address'):
        return False
    try:
        ip=ipaddress.ip_address(row['address'])
    except ValueError:
        return False
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        return False
    if row.get('provider')!=server['provider']:
        return False
    server.update(row)
    server.pop('pendingSince',None)
    return True


def finish_binding(config,sid,server,row,tokens,login=None):
    if not bind(server,row):
        return False
    pending=tokens.pop('pendingSSH:'+sid,None)
    if pending:
        saved=json.loads(inventory.vault(config['DATA']).decrypt(pending.encode()))
        store_login(config,sid,server,tokens,saved or login)
    return True


def linked_id(state,aid,provider,rid):
    matches=[sid for sid,s in state['servers'].items()
             if s.get('account')==aid and s.get('provider')==provider and not s.get('sample')
             and str(s.get('providerId',sid.removeprefix(aid+'-')))==rid]
    return matches[0] if len(matches)==1 else None


def protected(state,sid):
    return any(sid in (t['source'],t['destination']) or sid in t.get('installedHosts',{})
               for t in state['tunnels'].values())


def remove_local(state,tokens,sid):
    if protected(state,sid):
        return False
    ssh.disconnect(sid=sid)
    for note in state['notes'].values():
        if sid in note['servers']:
            note['servers']=[k for k in note['servers'] if k!=sid]
    del state['servers'][sid]
    tokens.pop(sid,None)
    tokens.pop('ssh:'+sid,None)
    tokens.pop('pendingSSH:'+sid,None)
    return True


def track_delete(connect,config,aid,provider,credential,rid,sid):
    # The provider has accepted DELETE. Never resend it from the worker.
    with closing(connect()) as db, db:
        db.execute('begin immediate')
        state,tokens=load(db)
        if (tokens.get(aid)!=credential or linked_id(state,aid,provider,rid)!=sid
                or protected(state,sid)):
            return False
        server=state['servers'][sid]
        server.pop('pendingSince',None)
        if tokens.pop('pendingSSH:'+sid,None):
            save_tokens(db,tokens)
        server['deletingSince']=int(time.time())
        save(db,state)
    resume(connect,config,state,tokens)
    return True


def confirmed_absent(bridge,provider,token,rid):
    op=dict(cmd='absent',rid=rid)
    try:
        if bridge:
            return provider_bridge.fetch(bridge,provider,token,op) is True
        return cloud_ops.request(provider,token,op) is True
    except Exception:
        return False


def pending(state,tokens):
    return {sid:s for sid,s in state['servers'].items() if (s.get('pendingSince') or s.get('deletingSince'))
            and s.get('account') in tokens and s.get('account') in state['accounts']
            and time.time()-(s.get('deletingSince') or s['pendingSince'])<900}


def reconcile(connect,config):
    with closing(connect()) as db:
        state,tokens=load(db)
    jobs=pending(state,tokens)
    for aid in {s['account'] for s in jobs.values()}:
        account=state['accounts'][aid]
        if account.get('fixture') or not tokens.get(aid):
            continue
        bridge=config.get('PROVIDER_SOCKET')
        if config.get('LOCAL_DNS') and not bridge:
            continue
        try:
            token=inventory.decrypt(config['DATA'],tokens[aid])
            wanted=[v['providerId'] for sid,v in jobs.items() if v['account']==aid and 'pendingSSH:'+sid in tokens]
            logins={}
            if wanted and account['provider']==vm_cloud.MANAGE:
                rows,logins=manage_import(bridge,token,wanted)
            else:
                rows=inventory.discover(account,token,bridge)
        except Exception:
            continue
        absent=set()
        for sid,server in jobs.items():
            if server['account']!=aid or not server.get('deletingSince'):
                continue
            rid=str(server.get('providerId',sid.removeprefix(aid+'-')))
            if (rid not in rows and linked_id(state,aid,account['provider'],rid)==sid
                    and confirmed_absent(bridge,account['provider'],token,rid)):
                absent.add(sid)
        with closing(connect()) as db, db:
            db.execute('begin immediate')
            latest,credentials=load(db)
            if credentials.get(aid)!=tokens[aid]:
                continue
            changed=False
            for sid,server in pending(latest,credentials).items():
                if server['account']!=aid or jobs.get(sid)!=server:
                    continue
                if server.get('deletingSince'):
                    if sid in absent and remove_local(latest,credentials,sid):
                        db.execute("delete from agents where sid=?",(sid,))
                        changed=True
                    continue
                row=rows.get(server['providerId'])
                if row and finish_binding(config,sid,server,row,credentials,logins.get(server['providerId'])):
                    changed=True
            if changed:
                save_tokens(db,credentials)
                save(db,latest)


_lock=threading.Lock()
_worker=None


def resume(connect,config,state,tokens):
    global _worker
    if not pending(state,tokens):
        return
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker=threading.Thread(target=watch,args=(connect,config),daemon=True)
            _worker.start()


def watch(connect,config):
    global _worker
    delay=2
    while True:
        time.sleep(delay)
        try:
            reconcile(connect,config)
            with _lock, closing(connect()) as db:
                if not pending(*load(db)):
                    _worker=None
                    return
        except Exception:
            # A later state request resumes persisted work. Never log credentials.
            return
        delay=min(30,delay*2)
