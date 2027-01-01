import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path

import click
from flask import Flask, g, request, session, render_template, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

import agent_api
import auto_backups
import backup_zip
import cloud_ops
import vm_cloud
import cdn_ops
import provision
import adapters as api
import inventory
import monitoring
import live_status
import telegram_alerts
import tunnel_recovery as recovery
import topology
import tunnel_logs
import path_test
import links
import server_access as ssh
from flask import send_from_directory, Response
from adapters import check, Failure

app = Flask(__name__)
app.config.update(SSH_ENABLED=os.getenv("LIGHTNET_SSH")=="1", DATA=os.getenv("DATA", "/data"), SESSION_COOKIE_SAMESITE="Strict",
                  SESSION_COOKIE_SECURE=os.getenv("HTTPS") == "1", PERMANENT_SESSION_LIFETIME=28800,
                  MAX_CONTENT_LENGTH=8*1024*1024)
tables = ("users", "servers", "accounts", "nodes", "tunnels", "settings", "notes")


def connect():
    return sqlite3.connect(Path(app.config["DATA"]) / "light.db", timeout=100)


def init():
    with connect() as db:
        db.executescript("""
        create table if not exists agents(sid text primary key,binding text not null,invite text unique,
            expires integer not null,secret text unique,checked integer,sample text);
        create table if not exists telegram_queue(id integer primary key autoincrement,body text,tries integer,due integer);
        create table if not exists config(k text primary key,v text);
        create table if not exists audit(ts integer,actor text,action text,target text,result text);
        """)
        for k, v in dict(secret=secrets.token_hex(32), state=json.dumps({k:{} for k in tables}),
                         tokens="{}", failures="[]").items():
            db.execute("insert or ignore into config values(?,?)", (k, v))
        app.secret_key = db.execute("select v from config where k='secret'").fetchone()[0]


init()
app.register_blueprint(agent_api.routes(connect))


@app.cli.command()
@click.password_option()
def setup(password):
    if len(password) < 14:
        raise click.ClickException("Minimum 14 characters / حداقل ۱۴ نویسه")
    with connect() as db:
        if not db.execute("insert or ignore into config values('admin',?)", (generate_password_hash(password),)).rowcount:
            raise click.ClickException("Already configured / قبلا تنظیم شده")
        db.execute("insert into audit values(unixepoch(),'local','setup','','ok')")


@app.after_request
def secure(response):
    response.headers.update({"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return response


@app.before_request
def check_admin_version():
    if session.get("admin"):
        with connect() as db:
            row=db.execute("select v from config where k='auth_version'").fetchone()
        if session.get("auth_version","") != (row[0] if row else ""):
            session.clear()


@app.get("/")
def index():
    return render_template("index.html", csrf=session.setdefault("csrf", secrets.token_hex()), admin=session.get("admin"))


@app.get("/vendor/<asset>")
def vendor(asset):
    if not session.get("admin") or asset not in ("xterm.css","xterm.js","addon-fit.js"):
        return "", 404
    return send_from_directory("/opt/vendor",asset)


@app.get("/health")
def health():
    with connect() as db:
        db.execute("select k from config limit 1")
    return "ok"


def note_revision(note):
    return hashlib.sha256(json.dumps(note,sort_keys=True).encode()).hexdigest()


def validate_note(note, state):
    check(isinstance(note.get("title",""),str) and len(note.get("title",""))<=120)
    check(isinstance(note.get("pinned",False),bool))
    check(type(note.get("updated",0)) is int and 0<=note.get("updated",0)<=253402300799999)
    check(isinstance(note["text"], str) and 0 < len(note["text"].strip()) and len(note["text"]) <= 50000)
    for group in ("users", "servers"):
        links = note[group]
        check(isinstance(links, list) and all(isinstance(k, str) and k in state[group] for k in links))


def pack(data, password, restore=False, *, private=None):
    check(isinstance(password,str) and len(password)>=16)
    if not restore:
        result=backup_zip.encode(data, private or {}, password)
        if len(result)>7*1024*1024:
            raise Failure("backupSize")
        return result
    raw=data if isinstance(data,bytes) else base64.b64decode(data,validate=True)
    if raw.startswith(b"PK"):
        state, credentials=backup_zip.decode(raw,password)
        if private is not None:
            private.update(credentials)
    else:
        check(raw[:4]==b"LN01")
        cipher=backup_zip.cipher(password,raw[4:20])
        state=json.loads(cipher.decrypt(raw[20:32],raw[32:],b"LN01"))
    state.setdefault("notes", {})  # Older LN01 archives predate notes.
    check(set(state) == set(tables) and all(isinstance(v, dict) for v in state.values()))
    for note in state["notes"].values():
        validate_note(note, state)
    for t in state["tunnels"].values():
        t.pop("operationStage",None)
        t.pop("pendingProfile",None)
        t.update(status="stopped", checked=None, error="")
        if "recovery" in t or "armed" in t:
            t.update(armed=False, manualStop=True)
    for s in state["servers"].values():
        s.pop("agentBinding",None)
        s.pop("agentPaired",None)
        s.pop("agentPort",None)
        s.pop("agentTunnels",None)
        s.pop("agentPermissions",None)
        if s.get("accessMode")!="agent":
            s.pop("accessMode",None)
        s["status"] = "stale"
        s.pop("sshChecked",None)
        s.pop("pendingSince",None)
        s.pop("deletingSince",None)
    return state


def identity_list(profiles):
    return {key:dict(label=v["label"],user=v["user"]) for key,v in profiles.items()}


def manage_identity(data, profiles, db):
    action=data["action"]
    key=data.get("id","")
    if key and key not in profiles:
        raise Failure("identityMissing")
    if action=="delete":
        check(key and data.get("confirm") is True)
        del profiles[key]
        key=""
    else:
        check(action=="save")
        label=data["label"].strip()
        user=data["user"].strip()
        password=data.get("password","")
        if not 1<=len(label)<=64 or not 1<=len(user)<=128 or not isinstance(password,str) or len(password)>2048:
            raise Failure("identityInvalid")
        if any(k!=key and v["label"].casefold()==label.casefold() for k,v in profiles.items()):
            raise Failure("identityDuplicate")
        if not password and (not key or profiles[key]["user"]!=user):
            raise Failure("identityPassword")
        if not key and len(profiles)>=100:
            raise Failure("identityLimit")
        # A new id invalidates older selections when a profile is edited in another tab.
        secret=(inventory.vault(app.config["DATA"]).encrypt(password.encode()).decode()
                if password else profiles[key]["secret"])
        profiles.pop(key,None)
        key=secrets.token_hex(16)
        profiles[key]=dict(label=label,user=user,secret=secret)
    db.execute("insert or replace into config values('ssh_identities',?)",(json.dumps(profiles),))
    return dict(id=key,items=identity_list(profiles))


def close_management(sid=None):
    ssh.disconnect(sid=sid)
    gateway=app.extensions.get('agent_gateway')
    if gateway:
        gateway.close(sid)


def error_host(servers,sid):
    host=servers.get(sid) if isinstance(sid,str) else None
    if not host:
        return None
    return dict(name=host.get('label') or host.get('name') or '',address=host.get('address',''))


def dispatch(op, d, state, tokens, db, new_key=None):
    _, servers, accounts, _, tunnels, settings, notes = (state[k] for k in tables)
    key = d.get("id") or new_key or secrets.token_hex(12)
    now = int(time.time())
    def confirm(change):
        signature = hmac.new(app.secret_key.encode(), json.dumps([session["csrf"],op,change], sort_keys=True).encode(),
                             "sha256").hexdigest()
        if not d.get("confirm"):
            g.signature = signature
            return False
        check(hmac.compare_digest(signature, d["confirm"]))
        return True

    def active(sid):
        return any(inventory.managed(v) and v.get('status')!='stopped'
                   and (sid in (v['source'],v['destination']) or sid in v.get('installedHosts',{})) for v in tunnels.values())

    if op=="cloud":
        import provider_bridge
        account=accounts[key]
        provider=account['provider']
        check(provider in api.providers and not account.get('fixture'))
        bridge=app.config.get('PROVIDER_SOCKET')
        if app.config.get('LOCAL_DNS') and not bridge:
            raise Failure('offline')
        token=inventory.decrypt(app.config['DATA'],tokens.get(key))
        if not token:
            raise Failure('missing')
        spec=d['operation']
        check(isinstance(spec,dict) and len(json.dumps(spec))<12000)
        cmd=spec['cmd']
        check(cmd in cloud_ops.READ|cloud_ops.WRITES)
        if provider in vm_cloud.SUPPORTED and cmd not in vm_cloud.SUPPORTED[provider]:
            raise Failure('provider')
        def execute(payload):
            if bridge:
                return provider_bridge.fetch(bridge,provider,token,payload)
            return cloud_ops.request(provider,token,payload)
        if cmd in cloud_ops.READ:
            db.commit()
            return execute(spec)
        if not account.get('manage'):
            raise Failure('cloudDisabled')
        target=spec.get('name','')
        ticket='cloud:'+key
        if d.get('confirm'):
            row=db.execute("select v from config where k=?",(ticket,)).fetchone()
            if not row or json.loads(row[0])[0]<=now:
                raise Failure('expiredCloud')
            expiry,nonce,summary=json.loads(row[0])
            confirm([key,provider,tokens[key],spec,summary,nonce])
            if cmd in ('delete','deleteKey','disableBackup','rebuild'):
                check(d.get('typed')==summary['target'])
            db.execute("delete from config where k=?",(ticket,))
            db.commit()
        else:
            db.commit()
            summary=dict(target=target)
        if cmd not in ('addKey','deleteKey','create'):
            rid=cloud_ops.server_id(provider,spec['rid'])
            machine=execute({'cmd':'machines'}).get(rid)
            if not machine or machine['name']!=spec['serverName'] or machine['address']!=spec['address']:
                raise Failure('cloudChanged')
            summary['target']=machine['name']
            if provider==vm_cloud.MANAGE:
                summary['project']=machine.get('project')
            if provider in vm_cloud.SUPPORTED and cmd in ('delete','shutdown','resize','rebuild','reboot'):
                if not machine['address'] or not machine['name']:
                    raise Failure('cloudChanged')
            if cmd in ('delete','shutdown','resize','reboot','rebuild'):
                address=machine['address']
                if address and address==os.getenv('LIGHTNET_PANEL_IP'):
                    raise Failure('cloudProtected')
                with connect() as reader:
                    latest=json.loads(reader.execute("select v from config where k='state'").fetchone()[0])
                for sid,server in latest['servers'].items():
                    same=(server.get('provider')==provider and (server.get('providerId')==rid or
                          sid==key+'-'+rid)) or (address and address==server.get('address'))
                    if same and any(sid in (t['source'],t['destination']) or sid in t.get('installedHosts',{})
                                    for t in latest['tunnels'].values()):
                        raise Failure('cloudProtected')
            if cmd=='delete':
                linked=provision.linked_id(latest,key,provider,rid)
                if d.get('confirm'):
                    if summary.get('inventoryId')!=linked:
                        raise Failure('cloudChanged')
                else:
                    summary['inventoryId']=linked
            if cmd=='rebuild':
                region=machine.get('cloudRegion') or machine['region']
                if not machine['name'] or not machine['address']:
                    raise Failure('cloudChanged')
                if d.get('confirm'):
                    check(summary['region']==region and summary['arch']==machine.get('arch'))
                else:
                    images=execute({'cmd':'catalog'})['images']
                    image=next((i for i in images if i['id']==spec['image']
                                and (not i.get('arch') or i['arch']==machine.get('arch'))
                                and (i.get('regions') is None or region in i['regions'])),None)
                    check(image)
                    summary.update(image=image['name'],region=region,arch=machine.get('arch'))
            if cmd=='resize':
                check(spec['region']==machine.get('cloudRegion',machine['region']))
        if not d.get('confirm'):
            if cmd in ('create','resize'):
                catalog=execute({'cmd':'catalog'})
                plan=next((p for p in catalog['plans'] if p['id']==spec['plan'] and p['region']==spec['region']),None)
                check(plan)
                summary['plan']=plan
                if provider in vm_cloud.SUPPORTED:
                    summary['location']=catalog['regions'][spec['region']]
                summary['country']=catalog.get('countries',{}).get(spec['region'],'')
                if cmd=='create':
                    cloud_ops.label(spec['name'])
                    if provider==vm_cloud.MANAGE:
                        check(len(spec['name'])>=6 and spec['project'] in catalog['projects'])
                        summary['project']=catalog['projects'][spec['project']]
                    if spec.get('key'):
                        cloud_ops.identifier(spec['key'])
                    check(any(i['id']==spec['image'] and (not i.get('arch') or i['arch']==plan.get('arch'))
                              for i in catalog['images']))
            nonce=secrets.token_hex(16)
            db.execute("insert or replace into config values(?,?)",(ticket,json.dumps([int(time.time())+180,nonce,summary])))
            confirm([key,provider,tokens[key],spec,summary,nonce])
            return summary
        if cmd=='create':
            return provision.create(execute,connect,app.config,key,provider,tokens[key],spec,summary)
        result=execute(spec)
        if cmd=='delete' and result.get('accepted') and summary.get('inventoryId'):
            result['tracking']=provision.track_delete(connect,app.config,key,provider,tokens[key],
                                                        rid,summary['inventoryId'])
        return result
    if op=="telegram":
        if d.get('disconnect') is not True and not (app.config.get('PROVIDER_SOCKET') and app.config['SSH_ENABLED']):
            raise Failure('telegramOffline')
        return telegram_alerts.configure(db,app.config['DATA'],dict(d,language=request.cookies.get('lang','fa')))
    if op=="recoveryDefaults":
        limit,delay=d.get("limit"),d.get("delay")
        check(type(limit) is int and 1<=limit<=10 and type(delay) is int and 30<=delay<=3600)
        settings["recoveryDefaults"]=dict(limit=limit,delay=delay)
        return settings["recoveryDefaults"]
    if op=="autoRecovery":
        check(app.config["SSH_ENABLED"] and key in tunnels)
        return recovery.configure(tunnels[key],d)
    def progress(stage,draft=None):
        db.execute("begin immediate")
        try:
            latest=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            item=latest['tunnels'][key]
            check(item.get('status')=='changing' and item.get('checked')==now)
            if stage['step']=='start' and draft is not None:
                # Both old stops have now been acknowledged.
                item.clear()
                item.update(draft)
                item.update(status='changing',checked=now)
            item['operationStage']=stage
            db.execute("update config set v=? where k='state'",(json.dumps(latest),))
            db.commit()
        except Exception:
            db.rollback()
            raise

    def run_link(tunnel,action,authorize,previous=None):
        if not app.config["SSH_ENABLED"]:
            raise Failure("sshOffline")
        if tunnel.get("status")=="changing" and not recovery.expired(tunnel):
            raise Failure("busy")
        def reserve():
            if action in ('start','stop','restart'):
                tunnel.update(armed=False,manualStop=True)
            if action in ('start','restart') or 'installedHosts' not in tunnel:
                links.remember_hosts(tunnel,servers)
            tunnel.update(status="changing",checked=now)
            if previous is not None:
                # A crash during SSH preparation must leave the saved endpoints
                # pointing at the original services, not the unverified draft.
                original=dict(previous,status='changing',checked=now,armed=False,manualStop=True)
                original.pop('operationStage',None)
                # Reserve both sets of sockets until the old services have stopped.
                original['pendingProfile']=inventory.profile(tunnel,servers)
                tunnels[key]=original
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
            db.commit()
        result=links.operate(app.config["DATA"],servers,tokens,tunnel,key,action,authorize,reserve,previous=previous,progress=lambda stage:progress(stage,tunnel if previous is not None else None))
        if result.get("error"):
            result['server']=error_host(servers,tunnel.get('operationStage',{}).get('server'))
        if "status" in result:
            db.execute("begin immediate")
            fresh=dict(db.execute("select k,v from config where k in ('state','tokens')"))
            state.update(json.loads(fresh["state"]))
            tokens.clear()
            tokens.update(json.loads(fresh["tokens"]))
            current=state["tunnels"][key]
            check(current.get("status")=="changing" and current.get("checked")==now)
            current.clear()
            current.update(tunnel)
            if action in ('start','restart') and result['status']=='running' and not result.get('error'):
                current.update(armed=bool(current.get('recovery',{}).get('enabled')),manualStop=False,recoveryId=secrets.token_hex(12))
        return result

    def conflict_error(profile):
        conflicts=inventory.port_conflicts(profile,servers,tunnels,key)
        if any(not item['stopped'] for item in conflicts):
            return dict(error='portConflict',conflicts=conflicts)

    if op == "link":
        if d["action"] in ("start","restart"):
            conflict=conflict_error(tunnels[key])
            if conflict:
                return conflict
        return run_link(tunnels[key],d["action"],confirm)

    if op=="lightnetAgent":
        check(key in servers and not (key in ('1','2') and 'lab' in accounts))
        op_action=d.get('action')
        result=agent_api.manage(db,key,servers[key],op_action)
        close_management(key)
        if op_action=='revoke':
            servers[key].update(accessMode=agent_api.mode(servers[key]),agentPermissions=[])
        elif agent_api.mode(servers[key])=='ssh':
            servers[key]['accessMode']='auto'
        return result
    if op in ("ssh","terminal","removeServer","reboot"):
        server = servers[key]
        if op == "removeServer":
            if any(key in (t["source"],t["destination"]) or key in t.get("installedHosts",{}) for t in tunnels.values()):
                raise Failure("linked")
            linked = [n for n in notes.values() if key in n["servers"]]
            preview = dict(name=server.get("label") or server.get("name"),address=server["address"],notes=len(linked))
            if not confirm([key,server,preview]):
                return preview
            check(provision.remove_local(state,tokens,key))
            close_management(key)
            db.execute('delete from agents where sid=?',(key,))
            return {}
        if not app.config["SSH_ENABLED"] or server.get("sample") or (key in ("1","2") and "lab" in accounts):
            raise Failure("sshOffline")
        if op == "reboot":
            if agent_api.mode(server)=='agent' and 'reboot' not in server.get('agentPermissions',[]):
                raise Failure('agentDenied')
            if not server.get("sshChecked") or "ssh:"+key not in tokens:
                raise Failure("unverified")
            ticket = "reboot:"+key
            if not d.get("confirm"):
                db.execute("insert or replace into config values(?,?)",
                           (ticket,json.dumps([now+60,secrets.token_hex(16)])))
            row = db.execute("select v from config where k=?", (ticket,)).fetchone()
            if not row or json.loads(row[0])[0] <= now:
                raise Failure("expiredReboot")
            if not confirm([key,server,row[0]]):
                return dict(name=server.get("label") or server.get("name"),address=server["address"])
            db.execute("delete from config where k=?", (ticket,))
            db.commit()
            return ssh.open_session(app.config["DATA"],key,server,tokens,None,False,None,monitor=ssh.reboot)
        return ssh.open_session(app.config["DATA"],key,server,tokens,session["csrf"],op=="terminal",confirm,workspace=d.get("workspace"))
    if op == "export":
        private = backup_zip.credentials(app.config["DATA"],db,state,tokens) if d.get("includeSecrets") is True else {}
        return dict(file=pack(state, d["password"],private=private))
    if op == "autoBackup":
        action=d["action"]
        if action=="key":
            return auto_backups.fetch("key",d)
        if action=="delete":
            check(d.get("confirm") is True)
            return auto_backups.fetch("delete",d)
        check(action=="restore")
    if op in ("restore","autoBackup"):
        private={}
        if op=="autoBackup":
            archive=auto_backups.fetch("read",d)
            password=auto_backups.fetch("key",d)["key"]
        else:
            archive,password=d["file"],d["password"]
        restored = pack(archive,password,True,private=private)
        if any(t["status"]!="stopped" for t in tunnels.values()):
            raise Failure("backupRunning")
        if confirm([hashlib.sha256(archive).hexdigest() if op=="autoBackup" else archive, state,tokens]):
            saved, config = backup_zip.rekey(app.config["DATA"],restored,private) if private else ({},{})
            close_management()
            telegram_alerts.clear(db)
            db.executemany("insert or replace into config values(?,?)",config.items())
            db.execute('delete from agents')
            state.update(restored)
            tokens.clear()
            tokens.update(saved)
            return {}
        counts={k:len(v) for k,v in restored.items()}
        if private:
            counts["credentials"]=sum(len(private[k]) for k in ("accounts","ssh","profiles"))+int(bool(private["telegram"]))
        return counts
    if op == "note":
        old=notes.get(key,{})
        action=d.get("action","save")
        check(action in ("save","pin","delete"))
        if d.get("id") and (not old or d.get("revision")!=note_revision(old)):
            raise Failure("noteChanged")
        if action=="delete":
            check(bool(old))
            if not confirm([key,old,"delete"]):
                return {}
            del notes[key]
        else:
            note=dict(old)
            if action=="pin":
                check(bool(old))
                note["pinned"]=not old.get("pinned",False)
            else:
                note.update(text=d["text"],title=d.get("title",old.get("title","")),
                            users=old.get("users",[]),servers=d.get("servers",old.get("servers",[])),
                            updated=time.time_ns()//1000000)
            validate_note(note,state)
            notes[key]=note
        return {"id":key}
    if op == "appearance":
        colors=d["colors"]
        check(isinstance(colors,dict) and set(colors)=={"light","dark"})
        for pair in colors.values():
            check(isinstance(pair,dict) and {"button","sidebar"}<=set(pair)<={"button","sidebar","background","surface","buttonText"})
            check(all(isinstance(v,str) and api.re.fullmatch(r"#[a-fA-F0-9]{6}",v) for v in pair.values()))
        settings["appearance"]=colors
        return colors
    if op == "settings":
        check(d["language"] in ("fa","en"))
        settings.update(language=d["language"], title=d["title"][:60])
    elif op == "removeCDN":
        account=accounts[key]
        check(account["provider"] in api.cdn_providers and account.get("cdnLive"))
        if not confirm([key,account,tokens.get(key)]):
            return dict(provider=account["provider"],label=account["label"])
        tokens.pop(key,None)
        db.execute("delete from config where k=?",("cdn:"+key,))
        del accounts[key]
        return {}
    elif op == "removeProvider":
        account=accounts[key]
        check(account["provider"] in api.providers)
        attached={sid:v for sid,v in servers.items() if v.get("account")==key}
        if not confirm([key,account,sorted(attached)]):
            return dict(provider=account["provider"],label=account["label"],serversKept=len(attached))
        for sid,v in attached.items():
            tokens.pop("pendingSSH:"+sid,None)
            v.pop("pendingSince",None)
            v.pop("deletingSince",None)
            v.pop("account")
            v["providerId"]=sid.removeprefix(key+"-")
            v["manual"]=True
        tokens.pop(key,None)
        del accounts[key]
        return {}
    elif op in ("account","server"):
        group = accounts if op == "account" else servers
        old = group.get(key, {})
        check(old or not d.get("id"))
        if op == "server":
            check(not old.get("pendingSince"))
            item = inventory.server(old, d)
            if 'connection' in d:
                method=d['connection']
                check(method in ('auto','agent','ssh') and not item.get('sample'))
                permissions=d.get('agentPermissions',old.get('agentPermissions',[]))
                check(isinstance(permissions,list) and len(permissions)<=3 and
                      all(k in ('terminal','tunnels','reboot') for k in permissions))
                item['accessMode']=method
                item['agentPermissions']=sorted(set(permissions)) if method!='ssh' else []
            if d.get("sshPassword") and (item.get("sample") or (key in ("1","2") and "lab" in accounts)):
                raise Failure("sshOffline")
            if d.get("sshIdentity"):
                item["sshUser"]=d["sshUser"]
            if active(key) and (d.get("forget") or ssh.identity(old)!=ssh.identity(item)):
                raise Failure("busy")
            ssh.save_access(app.config["DATA"],key,old,item,d,tokens)
            if agent_api.local_port(item) and 'ssh:'+key not in tokens:
                raise Failure('reenter')
            if old and (agent_api.mode(old)!=agent_api.mode(item) or old.get('agentPermissions',[])!=item.get('agentPermissions',[])
                        or old.get('sshPort')!=item.get('sshPort') or d.get('forget') or d.get('sshPassword')):
                close_management(key)
        else:
            provider = d["provider"]
            if provider not in [*api.providers,*api.cdn_providers]:
                raise Failure("provider")
            check(old.get("provider",provider) == provider)
            label = d["label"].strip()
            if not 0 < len(label) <= 80:
                raise Failure("label")
            fixture = old.get("fixture", d.get("fixture") is True)
            check(not fixture or provider in api.providers)
            item = dict(old, label=label, provider=provider, fixture=fixture)
            if provider in vm_cloud.SUPPORTED and d.get('token'):
                token=d['token'].strip()
                if provider==vm_cloud.MANAGE:
                    token=api.re.sub(r'^Bearer\s+','',token,flags=api.re.I)
                check(token)
                d['token']=token
            if provider in api.cdn_providers:
                live=old.get('cdnLive') if old else d.get('cdnLive') is True
                if live:
                    if not app.config.get('CDN_ENABLED') or not app.config.get('PROVIDER_SOCKET'):
                        raise Failure('offline')
                    if not (d.get('token') or key in tokens):
                        raise Failure('missing')
                    item['cdnLive']=True
                    db.execute('delete from config where k=?',('cdn:'+key,))
                elif app.config.get('LOCAL_DNS'):
                    check(not d.get('token') and not d.get('cdnLive'))
                if d.get('token'):
                    d['token']=cdn_ops.token_value(provider,d['token'])
                    check(d['token'])
            if provider in api.providers:
                item['manage']=not fixture and d.get('manage',old.get('manage')) is True
                db.execute("delete from config where k=?",("cloud:"+key,))
            if provider in api.providers and not fixture and not (d.get("token") or key in tokens):
                raise Failure("missing")
        if d.get("token"):
            check(not item.get("fixture") and (op == "account" or item.get("agent")))
            if op=="account":
                item.update(checked=None,error="")
                for server in servers.values():
                    if server.get('account')==key:
                        server.pop('deletingSince',None)
            tokens[key] = inventory.encrypt(app.config["DATA"], d["token"])
        group[key] = item
        if op=='server' and d.get('connection') in ('agent','auto'):
            if not old.get('agentBinding'):
                return agent_api.manage(db,key,item,'issue')
            if (agent_api.local_port(item) and item.get('agentPort')!=item.get('sshPort') or
                    'tunnels' in item.get('agentPermissions',[]) and not item.get('agentTunnels')):
                return dict(id=key,needsPair=True)
        return {"id":key}
    elif op in ("test","import","refresh","providerServers"):
        acc = accounts[key]
        bridge=app.config.get("PROVIDER_SOCKET")
        check(acc["provider"] in api.providers)
        if app.config.get("LOCAL_DNS") and not bridge and not acc.get("fixture"):
            raise Failure("offline")
        # No SQLite write lock while waiting for a provider.
        db.commit()
        error=""
        try:
            token=inventory.decrypt(app.config["DATA"],tokens.get(key))
            auto=bool(op=='import' and d.get('confirm') and d.get('autoSSH',True) is True and
                      acc['provider'] in (vm_cloud.MANAGE,vm_cloud.DOPRAX) and not acc.get('fixture') and app.config['SSH_ENABLED'])
            logins={}
            if auto:
                check(isinstance(d.get('selected'),list))
                rows,logins=provision.manage_import(bridge,token,d['selected'],acc['provider'])
            else:
                rows=inventory.discover(acc,token,bridge)
        except Exception as exc:
            error=str(exc) if isinstance(exc,Failure) else "remote"
        db.execute("begin immediate")
        fresh=dict(db.execute("select k,v from config where k in ('state','tokens')"))
        current=json.loads(fresh["state"])
        credentials=json.loads(fresh["tokens"])
        if current["accounts"].get(key)!=acc or credentials.get(key)!=tokens.get(key):
            raise Failure("busy")
        state.update(current)
        tokens.clear()
        tokens.update(credentials)
        accounts,servers,tunnels=(state[k] for k in ("accounts","servers","tunnels"))
        acc=accounts[key]
        if op=="providerServers":
            if error:
                raise Failure(error)
            return [dict(id=rid, **{k:v.get(k) for k in ("name","address","region","country","status","arch","cloudRegion","project","vcpus","ramGB","diskGB")})
                    for rid,v in rows.items()]
        acc.update(checked=int(time.time()),error=error)
        if error:
            for server in servers.values():
                if server.get("account")==key:
                    server["status"]="stale"
            raise Failure(error)
        acc["count"]=len(rows)
        if op == "test":
            return {"count":len(rows),"fixture":bool(acc.get("fixture"))}
        linked={s.get("providerId",k.removeprefix(key+"-")):k for k,s in servers.items() if s.get("account")==key}
        existing=set(linked)
        if op == "import":
            if not confirm([key,rows]):
                return rows
            selected = d.get("selected")
            if not isinstance(selected,list) or not selected or not set(selected).issubset(rows):
                raise Failure("selection")
            chosen = set(selected)
        else:
            chosen = existing.intersection(rows)
        for rid in existing.difference(rows):
            missing=servers[linked[rid]]
            missing["status"]="stale"
            if op=="refresh" and missing.get('deletingSince'):
                missing['deletingSince']=int(time.time())
        saved,missing=[],[]
        for rid in chosen:
            sid=linked.get(rid,key+"-"+rid)
            if not acc.get("fixture") and rid not in linked:
                for other,entry in servers.items():
                    if entry.get("sample") or entry.get("provider")!=acc["provider"]:
                        continue
                    if entry.get("providerId")==rid or (entry.get("account") and other==entry["account"]+"-"+rid):
                        if entry.get("account") and entry["account"]!=key:
                            raise Failure("duplicateProvider")
                        sid=other
                        break
            item=servers.setdefault(sid,{})
            if item.get('deletingSince'):
                if op=='refresh':
                    item['deletingSince']=int(time.time())
                continue
            if item.get('pendingSince'):
                provision.finish_binding(app.config,sid,item,rows[rid],tokens,logins.get(rid))
                continue
            if item.get("address") != rows[rid]["address"]:
                if auto and 'ssh:'+sid in tokens:
                    raise Failure("cloudChanged")
                if any(sid in (t["source"],t["destination"]) or sid in t.get("installedHosts",{}) for t in tunnels.values()):
                    raise Failure("providerLinked")
                ssh.disconnect(sid=sid)
                tokens.pop("ssh:"+sid,None)
                item.pop("sshCountry",None)
                item.pop("sshChecked",None)
            item.update(rows[rid],account=key,providerId=rid,manual=False)
            if auto and 'ssh:'+sid not in tokens and not provision.protected(state,sid):
                if provision.store_login(app.config,sid,item,tokens,logins.get(rid)):
                    saved.append(sid)
                else:
                    missing.append(sid)
        if auto:
            return dict(updated=len(chosen),sshSaved=saved,sshMissing=missing)
        if op=='refresh':
            provision.resume(connect,app.config,state,tokens)
        return {"updated":len(chosen)}
    elif op in ("zones","records","dns"):
        provider = accounts[key]["provider"]
        check(provider in api.cdn_providers)
        if accounts[key].get('cdnLive'):
            if not app.config.get('CDN_ENABLED'):
                raise Failure('offline')
            token=inventory.decrypt(app.config['DATA'],tokens.get(key))
            return cdn_ops.dispatch(db,app.config.get('PROVIDER_SOCKET'),provider,token,key,op,d,
                                    lambda change:confirm([tokens.get(key),change]))
        factory = app.config.get("LOCAL_DNS")
        cf = factory(accounts[key]) if factory else api.cdn_providers[provider](inventory.decrypt(app.config["DATA"],tokens.get(key)))
        if not factory and provider=="ArvanCloud":
            if op=="zones":
                return cf.zones()
            if op=="records":
                return cf.records(d["zone"])
            return cf.change(d["zone"],d["rid"],d["record"],lambda preview: confirm([key,preview]))
        if op == "zones":
            return cf.pages("zones")
        check(api.re.fullmatch("[a-f0-9]{32}",d["zone"]))
        if op == "records":
            return cf.pages("zones/"+d["zone"]+"/dns_records")
        return cf.change(d["zone"], d["rid"], d["record"], lambda preview: confirm([key,preview]))
    elif op == "removeTunnel":
        tunnel = json.loads(json.dumps(tunnels[key]))
        previous_status=tunnel.get("status","stopped")
        if previous_status=="changing" and not recovery.expired(tunnel):
            raise Failure("busy")
        if previous_status!="stopped":
            check(inventory.managed(tunnel))
            links.remember_hosts(tunnel,servers)
        # Older deployments predate host tracking. Check both endpoints if previously used.
        if inventory.managed(tunnel) and "installedHosts" not in tunnel and (
                "checked" in tunnel or all(ssh.tunnel_ready(servers[tunnel[k]]) for k in ("source","destination"))):
            links.remember_hosts(tunnel,servers)
        hosts=tunnel.get("installedHosts",{})
        if not confirm([key,tunnel,hosts]):
            return dict(source=servers[tunnel["source"]]["address"],
                        destination=servers[tunnel["destination"]]["address"],
                        kind=tunnel["kind"],transport=tunnel.get("transport"),port=tunnel.get("port"),
                        cleanupHosts=[host["address"] for host in hosts.values()])
        if not hosts:
            del tunnels[key]
            return {}
        if not app.config["SSH_ENABLED"] or ("lab" in accounts and set(hosts).intersection(("1","2"))):
            raise Failure("cleanupAccess")
        # Reserve only this profile while SSH runs, then merge into fresh state.
        reservation=secrets.token_hex(16)
        original=tunnels[key]
        tunnels[key]=tunnel
        tunnel.update(status="changing",checked=now,cleanupReservation=reservation,armed=False,manualStop=True)
        db.execute("update config set v=? where k='state'",(json.dumps(state),))
        db.commit()
        error=""
        issues=[]
        try:
            links.remove_instances(app.config["DATA"],servers,tokens,key,hosts,progress=progress)
        except Exception as exc:
            error=str(exc) if isinstance(exc,Failure) else "cleanupIncomplete"
            for issue in getattr(exc,"issues",[]):
                sid=issue['server']
                role=next((k for k in ('source','destination') if tunnel[k]==sid),'previous')
                issues.append(dict(side=role,address=hosts[sid]['address'],reason=issue['reason']))
        db.execute("begin immediate")
        fresh=dict(db.execute("select k,v from config where k in ('state','tokens')"))
        state.update(json.loads(fresh["state"]))
        tokens.clear()
        tokens.update(json.loads(fresh["tokens"]))
        current=state["tunnels"][key]
        check(current.get("cleanupReservation")==reservation and current.get("status")=="changing")
        if error:
            current.pop("cleanupReservation")
            status="stopped" if error=="cleanupIncomplete" else "unknown"
            if error in ("cleanupAccess","cleanupUnsafe") and previous_status!="changing":
                status=previous_status
                for field in ("armed","manualStop"):
                    if field in original:
                        current[field]=original[field]
                    else:
                        current.pop(field,None)
            current.update(status=status,error=error,cleanupIssues=issues)
            return {"error":error,"cleanupIssues":issues}
        del state["tunnels"][key]
        return {}
    elif op == "tunnel":
        cfg = inventory.profile(d,servers)
        old = tunnels.get(key,{})
        check(not d.get("id") or old)
        # Recheck inside the immediate transaction, including after confirmation.
        conflict=conflict_error(cfg)
        if conflict:
            return conflict
        apply=d.get("apply") is True
        running=old.get("status","stopped")!="stopped"
        if running and (not apply or old.get("status")=="changing" or not inventory.managed(old)):
            raise Failure("busy")
        if apply:
            check(inventory.managed(cfg))
            if not app.config["SSH_ENABLED"]:
                raise Failure("sshOffline")
        preview = dict(cfg, source=servers[cfg["source"]]["address"],
                       destination=servers[cfg["destination"]]["address"])
        if inventory.managed(cfg):
            family=inventory.TUNNEL_CATALOG[cfg['kind']]
            if 'portForward' in preview:
                preview.pop('forward')
                preview.pop('target')
            preview.update(kind=family['title'],transport=family['modes'][cfg['transport']])
        if apply:
            preview['action']='restart' if running else 'start'
            if not confirm(["apply",key if old else None,old,cfg,preview]):
                return preview
        elif d.get("save") is not True and not confirm([key if old else None,old,cfg,preview]):
            return preview
        if old and inventory.managed(old) and "installedHosts" not in old and (
                "checked" in old or all(ssh.tunnel_ready(servers[old[k]]) for k in ("source","destination"))):
            links.remember_hosts(old,servers)
        old.setdefault("installedHosts",{})
        retained = {k:v for k,v in old.items() if k not in ("pendingProfile","operationStage","cleanupIssues","performance","lastEngineVersion","visionDomain","publicForward","portForward","direction","transport","ipxProfile","tunLocal","tunRemote","mtu","forward","target","checked","error","sourceNet","destinationNet")}
        # remember_hosts mutates nested peer lists; isolate the draft from rollback state.
        candidate=dict(json.loads(json.dumps(retained)), **cfg, id=key, status="stopped")
        tunnels[key]=candidate
        if apply:
            result=run_link(candidate,preview['action'],lambda _:True,old if d.get('id') else None)
            return dict(result,id=key,action=preview['action'])
        return {"id":key}
    else:
        raise Failure("invalid")
    return {}


@app.get('/api/live')
def live_events():
    if not session.get('admin'):
        return {'error':'login'},401
    live=app.extensions.get('live_status')
    if not live:
        return {},404
    if request.args.get('once')=='1':
        return jsonify(live.view())
    # Reserve request threads for interactive work. Extra tabs use cached reads.
    if not live.slots.acquire(blocking=False):
        return '',204
    auth=session.get('auth_version','')
    def stream():
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            with connect() as db:
                row=db.execute("select v from config where k='auth_version'").fetchone()
            if auth!=(row[0] if row else ''):
                return
            version=live.version
            yield 'data: '+json.dumps(live.view(),separators=(',',':'))+'\n\n'
            with live.changed:
                live.changed.wait_for(lambda:live.version!=version,timeout=5)
    response=Response(stream(),mimetype='text/event-stream',headers={'X-Accel-Buffering':'no'})
    response.call_on_close(live.slots.release)
    return response


def workspace_state(d,check_expired=True):
    # Normal reads take no write lock. Also support installations without a background sampler.
    with connect() as db:
        db.execute("begin")
        cfg=dict(db.execute("select k,v from config where k in ('state','tokens','admin_name','ssh_identities')"))
        if check_expired and 'changing' in cfg['state']:
            tunnels=json.loads(cfg['state'])['tunnels']
            if any(recovery.expired(v) for v in tunnels.values()):
                db.rollback()
                recovery.resume_monitoring(app.config["DATA"],connect,tunnels)
                return workspace_state(d,False)
        telegram=telegram_alerts.load(db)
        revision=hmac.new(app.secret_key.encode(),(telegram.get('revision','')+cfg['state']+'\0'+cfg['tokens']+'\0'+cfg.get('admin_name','admin')+'\0'+cfg.get('ssh_identities','{}')).encode(),'sha256').hexdigest()
        audit_revision=db.execute("select coalesce(max(rowid),0) from audit").fetchone()[0]
        same=d.get('revision')==revision
        if same and d.get('auditRevision')==audit_revision:
            return dict(unchanged=True)
        audit=db.execute("select * from audit order by rowid desc limit 100").fetchall()
        if same:
            return dict(unchanged=True,auditRevision=audit_revision,audit=audit)
        state,tokens=json.loads(cfg['state']),json.loads(cfg['tokens'])
        state.setdefault("notes",{})
        servers,accounts,notes,tunnels=(state[k] for k in ('servers','accounts','notes','tunnels'))
        provision.resume(connect,app.config,state,tokens)
        view = {k:v for k,v in state.items() if k not in ("users","nodes")}
        view["notes"] = {k:dict(text=n["text"],servers=n["servers"],title=n.get("title",""),pinned=n.get("pinned",False),updated=n.get("updated",0),revision=note_revision(n)) for k,n in notes.items()}
        view["servers"] = {}
        for sid, server in servers.items():
            sample = server.get("sample", False) or (sid in ("1","2") and "lab" in accounts and not server.get("account"))
            view["servers"][sid] = dict(server, agentTunnelReady=ssh.agent_gateway.native(server), sshSaved="ssh:"+sid in tokens, sample=sample, manual=not server.get("account"))
        view['tunnels']={k:dict(v,managed=inventory.managed(v)) for k,v in tunnels.items()}
        live=app.extensions.get('live_status')
        if live:
            view['liveFrame']=live.view(live_status.identities(state,tokens))
        return dict(**view,agentRelease=agent_api.release(),agentProbe=Path(__file__).with_name("agent_quality.py").read_text(),telegram=telegram_alerts.public(telegram),telegramAvailable=bool(app.config.get('PROVIDER_SOCKET') and app.config['SSH_ENABLED']),sshIdentities=identity_list(json.loads(cfg.get("ssh_identities","{}"))),adminName=cfg.get('admin_name','admin'),revision=revision,auditRevision=audit_revision, tunnelCatalog=[dict(v,kind=k,modes=list(v['modes'].items()),ipx=list(v.get('ipx',{}).items())) for k,v in inventory.TUNNEL_CATALOG.items()], trialsEnabled=os.getenv("LIGHTNET_TEMP_TESTS")=="1",
                    cdnEnabled=bool(app.config.get("CDN_ENABLED")),
                    providersEnabled=bool(app.config.get("PROVIDER_SOCKET")) or not app.config.get("LOCAL_DNS"),
                    sshEnabled=app.config["SSH_ENABLED"], backhaul=inventory.BACKHAUL, providers=list(api.providers), offline=bool(app.config.get("LOCAL_DNS")),
                    connected=[k for k in accounts if k in tokens], audit=audit)


@app.post("/api/<op>")
def handle(op):
    if op not in {"lightnetAgent","appearance","autoBackup","stopPathTest","telegram","telegramTest","recoveryDefaults","autoRecovery","removeEngine","engineStatus","installEngine","panelUpdate","sshIdentity","providerServers","revealSSH","security","removeCDN","provisionStatus","cloud","removeProvider","tunnelLogs","removeTunnel","topology","reboot","link","pathTest","metrics","ssh","terminal","terminalIO","removeServer","login","logout","state","settings","account","server","test","import","refresh",
                  "zones","records","dns","note","export","restore","tunnel","tunnelPorts"}:
        return {"error":"unknown"},404
    if not session.get("csrf") or request.headers.get("X-CSRF") != session["csrf"]:
        return {"error":"login"},403
    d = request.get_json()
    if not isinstance(d,dict):
        return {"error":"invalid"},400
    if op == "logout":
        ssh.disconnect(owner=session["csrf"])
        session.clear()
        return {}
    if op != "login" and not session.get("admin"):
        return {"error":"login"},401
    if op=="stopPathTest":
        try:
            return jsonify(data=dict(accepted=path_test.cancel(session["csrf"],d.get("requestId"))))
        except Failure:
            return {"error":"invalid"},400
    if op=="telegramTest":
        with connect() as db:
            cfg=telegram_alerts.load(db)
        try:
            telegram_alerts.deliver(app.config['DATA'],app.config.get('PROVIDER_SOCKET'),cfg,
                                    'Lightnet · ✅ Telegram Alerts · Test / پیام آزمایشی')
            return jsonify(data=True)
        except Failure:
            return {"error":"telegramFailed"},400
    if op=="autoBackup" and d.get("action") in ("list","download"):
        try:
            if d["action"]=="list":
                return jsonify(data=auto_backups.fetch("list",d))
            from werkzeug.wsgi import FileWrapper
            body,size=auto_backups.fetch("download",d)
            return app.response_class(FileWrapper(body,65536),mimetype="application/zip",headers={
                "Content-Length":str(size),
                "Content-Disposition":f'attachment; filename="{d["name"]}"'})
        except (Failure,KeyError) as exc:
            return {"error":str(exc) if isinstance(exc,Failure) else "invalid"},400
    if op=="tunnelPorts":
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
        try:
            cfg=inventory.profile(d,state['servers'])
            conflicts=inventory.port_conflicts(cfg,state['servers'],state['tunnels'],d.get('id'))
        except (Failure,KeyError,ValueError,TypeError):
            return {"error":"invalid"},400
        return jsonify(data=dict(conflicts=conflicts))
    if op=="panelUpdate":
        import panel_update
        return jsonify(data=panel_update.request(d))
    if op=="state":
        return jsonify(data=workspace_state(d))
    if op=="provisionStatus":
        with connect() as db:
            state,tokens=provision.load(db)
        provision.resume(connect,app.config,state,tokens)
        return jsonify(data=list(provision.pending(state,tokens)))
    if op in ("pathTest","installEngine","engineStatus","removeEngine"):
        if not app.config["SSH_ENABLED"]:
            return {"error":"sshOffline"},403
        with connect() as db:
            cfg = dict(db.execute("select k,v from config where k in ('state','tokens')"))
        state=json.loads(cfg["state"])
        try:
            if op=="removeEngine":
                return jsonify(data=links.remove_engine(app.config["DATA"],state,json.loads(cfg["tokens"]),d))
            if op=="engineStatus":
                return jsonify(data=links.engine_status(app.config["DATA"],state,json.loads(cfg["tokens"]),d))
            if op=="installEngine":
                live=request.headers.get('Accept')=='application/x-ndjson'
                result=links.install_engine(app.config["DATA"],state,json.loads(cfg["tokens"]),d,stream=live)
                if not live:
                    return jsonify(data=result)
                def events():
                    yield '{"stage":"ssh"}\n'
                    try:
                        for item in result:
                            yield json.dumps(item)+'\n'
                    except Exception as exc:
                        code=str(exc) if isinstance(exc,Failure) else 'installFailed'
                        yield json.dumps(dict(error=code,server=error_host(state['servers'],d.get('id'))))+'\n'
                    finally:
                        result.close()
                return Response(events(),mimetype='application/x-ndjson',headers={'X-Accel-Buffering':'no'})
            return jsonify(data=path_test.run(app.config["DATA"],state,json.loads(cfg["tokens"]),d,session["csrf"]))
        except Failure as exc:
            sid=getattr(exc,'server_id',None) if op=='pathTest' else d.get('id')
            return {"error":str(exc),"server":error_host(state['servers'],sid)},400
        except Exception:
            return {"error":{"engineStatus":"engineInspect","installEngine":"installFailed","removeEngine":"engineRemovalFailed"}.get(op,"probeFailed")},400
    if op == "tunnelLogs":
        if not app.config["SSH_ENABLED"]:
            return {"error":"sshOffline"},403
        with connect() as db:
            cfg=dict(db.execute("select k,v from config where k in ('state','tokens')"))
        try:
            return jsonify(data=tunnel_logs.snapshot(app.config["DATA"],json.loads(cfg["state"]),
                                                     json.loads(cfg["tokens"]),d["id"]))
        except (Failure,KeyError,TypeError):
            return {"error":"invalid"},400
    if op in ("metrics","topology"):
        live=app.extensions.get('live_status')
        if live:
            frame=live.view()
            return jsonify(data=frame['servers'] if op=='metrics' else dict(links=frame['links'],after={}))
        with connect() as db:
            cfg = dict(db.execute("select k,v from config where k in ('state','tokens')"))
        state=json.loads(cfg["state"])
        args=app.config["DATA"],state,json.loads(cfg["tokens"]),app.config["SSH_ENABLED"],d.get("after")
        return jsonify(data=agent_api.monitor(connect,*args) if op=="metrics" else topology.snapshot(*args))
    if op == "terminalIO":
        try:
            return jsonify(data=ssh.exchange(session["csrf"],d))
        except Exception:
            return {"error":"closed"},400
    locked=d.get("id") if op in ("link","autoRecovery","removeTunnel","tunnel") else None
    new_key=secrets.token_hex(12) if op=="tunnel" and not locked and d.get("apply") and d.get("confirm") else None
    with recovery.guard(app.config["DATA"],locked or new_key,skip_busy=True) as acquired, connect() as db:
        if not acquired:
            return {"error":"busy"},409
        db.execute("begin immediate")
        cfg = dict(db.execute("select * from config"))
        state, tokens = json.loads(cfg["state"]),json.loads(cfg["tokens"])
        state.setdefault("notes", {})
        def save(k,v):
            db.execute("update config set v=? where k=?", (json.dumps(v),k))
        result, error = {}, ""
        try:
            if op=="server" and d.get("sshIdentity"):
                profile=json.loads(cfg.get("ssh_identities","{}")).get(d["sshIdentity"])
                if not profile:
                    raise Failure("identityMissing")
                check(not d.get("forget") and not d.get("sshPassword"))
                d["sshUser"]=profile["user"]
                d["sshPassword"]=inventory.vault(app.config["DATA"]).decrypt(profile["secret"].encode()).decode()
            saved_ssh = op=="server" and "ssh:"+str(d.get("id")) in tokens
            forgetting = saved_ssh and d.get("forget")
            if saved_ssh and d.get("sshPassword") and not forgetting:
                check(d.get("confirmPasswordChange") is True)
            if op in ("login","security","autoBackup") or forgetting:
                failures = [x for x in json.loads(cfg["failures"]) if x > time.time()-300]
                if len(failures)>=8:
                    raise Failure("rate")
                password=d.get("adminPassword" if forgetting else "password")
                if (not isinstance(password,str) or not password or len(password)>4096 or
                        "admin" not in cfg or not check_password_hash(cfg["admin"],password) or
                        (op=="login" and d.get("username")!=cfg.get("admin_name","admin"))):
                    save("failures",failures+[time.time()])
                    raise Failure("denied")
                save("failures",[])
                if op=="security":
                    name=d.get("username","")
                    new=d.get("newPassword","")
                    if not isinstance(name,str) or not api.re.fullmatch("[a-zA-Z0-9_.-]{3,48}",name):
                        raise Failure("invalid")
                    if not isinstance(new,str) or (new and not 14<=len(new)<=256):
                        raise Failure("invalid")
                    if new:
                        db.execute("update config set v=? where k='admin'",(generate_password_hash(new),))
                    cfg["auth_version"]=secrets.token_hex(24)
                    db.executemany("insert or replace into config values(?,?)",
                                   [("admin_name",name),("auth_version",cfg["auth_version"])])
            if op=="sshIdentity":
                result=manage_identity(d,json.loads(cfg.get("ssh_identities","{}")),db)
            elif op=="revealSSH":
                sid=d.get("id")
                server=state["servers"].get(sid)
                check(server and not server.get("sample") and "ssh:"+sid in tokens)
                result={"password":ssh.read_access(app.config["DATA"],sid,server,tokens)["password"]}
            elif op in ("login","security"):
                remember = session.permanent if op=="security" else d.get("remember") is True
                session.clear()
                session["auth_version"]=cfg.get("auth_version","")
                session.permanent = remember
                session["admin"] = True
                if op=="security":
                    session["csrf"]=secrets.token_hex()
                    result={"csrf":session["csrf"]}
            else:
                result = dispatch(op,d,state,tokens,db,new_key)
                if (op!="autoBackup" or d.get("action")=="restore") and op not in ("providerServers","reboot","cloud") and not (op in ("zones","records","dns") and state["accounts"].get(d.get("id"),{}).get("cdnLive")):
                    save("state",state)
                    save("tokens",tokens)
                if op in ("link","removeTunnel","tunnel"):
                    error=result.get("error","")
        except Exception as exc:
            error = str(exc) if isinstance(exc,Failure) else "invalid"
            if getattr(exc,'server_id',None):
                result=dict(server=error_host(state['servers'],exc.server_id))
            if op in ("import","refresh","test") and error in ("remote","rate","credentials","missing"):
                save("state",state)
        if op not in ("state","providerServers"):
            if op=="cloud" and isinstance(d.get("operation"),dict) and isinstance(d["operation"].get("cmd"),str) and d["operation"].get("cmd") in cloud_ops.WRITES|cloud_ops.READ:
                op="cloud."+d["operation"]["cmd"]
            target = str(d.get("rid") or d.get("id") or d.get("zone") or "")
            db.execute("insert into audit values(unixepoch(),?,?,?,?)",
                       ("admin" if session.get("admin") else "guest",op[:32],
                        target if api.re.fullmatch("[a-f0-9-]{1,64}",target) else "",
                        error or ("preview" if hasattr(g,"signature") else "ok")))
        return jsonify(data=result,error=error,confirm=g.get("signature")),400 if error else 200
