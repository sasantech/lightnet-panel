"""Management of panel-managed, fixed-endpoint Lightnet services."""
import datetime
from contextvars import ContextVar
from pathlib import Path
import shlex
import engine_install
import tunnel_cleanup
import tunnel_worker as worker
from bench_worker import ENGINES
import ipaddress
import json
import re
import time
import secrets

from cryptography import x509
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID

from adapters import check,Failure
import inventory
import backpack_config
import bp_assets
import server_access as ssh


def credentials(profile,addresses,key=None):
    pairs=inventory.forward_pairs(profile) if profile['transport']!='tun' else []
    # Temporary measurements have no service key. Their probes stay private.
    public=bool(key and pairs)
    bind=addresses[0] if public else '127.0.0.1'
    reverse=inventory.direction(profile)=='reverse'
    if profile.get('kind')=='Backpack':
        mode=profile['transport']
        check(mode in inventory.TUNNEL_CATALOG['Backpack']['modes'])
        preset=profile.get('performance','auto')
        if mode=='tun':
            files=backpack_config.direct(profile,addresses,key)
            if profile['ipxProfile']=='masque':
                client,server=certificates(addresses,1)
                files[0]['ca.crt']=client['ca.crt']
                files[1].update({name:server[name] for name in ('host.crt','host.key')})
            return files
        if mode in ('native','xhttp','vision'):
            return backpack_config.https(mode,addresses,profile['port'],pairs,certificates(addresses,0,True),
                                         inventory.vision_domain(profile) if mode=='vision' else None,bind=bind,preset=preset)
        host=f'[{addresses[0]}]' if ':' in addresses[0] else addresses[0]
        address=f"{host}:{profile['port']}"
        token=secrets.token_hex(32)
        common=f'# Lightnet Backpack 2.1.0\npeer_auth="required"\nskip_optz=true\ntransport="{mode}"\ntoken="{token}"\nlog_level="error"\n'
        ports=json.dumps([f'{bind}:{src}={dst}' for src,dst in pairs])
        if mode=='pck-direct':
            endpoint=f"{addresses[1]}:{profile['port']}"
            return [{'config.json':json.dumps(dict(Mode='bpraw',Peer=addresses[1-i],Carrier=mode)),
                     'backpack.toml':backpack_config.table('l3',**backpack_config.tuning(mode,preset),carrier='pck',mode='listen' if i else 'dial',
                          addr=endpoint,token=token,ports=[] if i else [f'{bind}:{a}={b}' for a,b in pairs])}
                    for i in (0,1)]
        server=backpack_config.table('server',**backpack_config.tuning(mode,preset))+common+f'bind_addr="{address}"\nports={ports}\n'
        client=backpack_config.table('client',**backpack_config.tuning(mode,preset,True))+common+f'remote_addr="{address}"\n'
        return [{'config.json':json.dumps(dict(Mode='bpraw' if mode in ('pck','xdi') else 'backpack',Peer=addresses[1-i],Carrier=mode)),
                 'backpack.toml':text} for i,text in enumerate((server,client))]
    files=[]
    listener=0 if reverse else 1
    tls=certificates(addresses,listener)
    for i in (0,1):
        cfg=dict(Source=i!=listener,Reverse=reverse,Address=f"{addresses[listener]}:{profile['port']}",Peer=addresses[1-i],
                 Mode=profile['transport'])
        if profile['transport']=='tun':
            cfg.update(Port=profile['port'],MTU=profile['mtu'],IPX=profile.get('ipxProfile') or 'tcp',Outer=addresses[i],
                       Inner=profile['tunRemote' if i else 'tunLocal'],
                       Other=profile['tunLocal' if i else 'tunRemote'])
        else:
            cfg.update(Port=pairs[0][i])
            if public and i==0:
                cfg['ForwardIP']=bind
            if len(pairs)>1:
                cfg['Ports']=[pair[i] for pair in pairs]
        if cfg.get('IPX') in ('gre','ipip'):
            files.append({'config.json':json.dumps(cfg)})
            continue
        preset=profile.get('performance','auto')
        check(preset in ('auto','balance','turbo','aggressive'))
        if preset!='auto':
            cfg['Performance']=preset
        files.append({'config.json':json.dumps(cfg),**tls[i]})
    return files


def certificates(addresses,listener,https=False):
    now=datetime.datetime.now(datetime.timezone.utc)
    def subject(label):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,label)])
    def cert(key,label):
        return (x509.CertificateBuilder().subject_name(subject(label)).issuer_name(subject('Lightnet'))
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=365)))
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    def new_key():
        return ec.generate_private_key(ec.SECP256R1()) if https else ed25519.Ed25519PrivateKey.generate()
    algorithm=hashes.SHA256() if https else None
    ca=new_key()
    root=cert(ca,'Lightnet').add_extension(x509.BasicConstraints(True,0),True).sign(ca,algorithm)
    files=[]
    for i in (0,1):
        usage=ExtendedKeyUsageOID.SERVER_AUTH if i==listener else ExtendedKeyUsageOID.CLIENT_AUTH
        key=new_key()
        names=[x509.IPAddress(ipaddress.ip_address(addresses[i]))]
        if https:
            names.append(x509.DNSName('lightnet.invalid'))
        leaf=(cert(key,addresses[i]).add_extension(x509.ExtendedKeyUsage([usage]),True)
              .add_extension(x509.SubjectAlternativeName(names),False)
              .sign(ca,algorithm))
        files.append({'ca.crt':root.public_bytes(pem.Encoding.PEM).decode(),
                      'host.crt':leaf.public_bytes(pem.Encoding.PEM).decode(),
                      'host.key':key.private_bytes(pem.Encoding.PEM,pem.PrivateFormat.PKCS8,pem.NoEncryption()).decode()})
    return files


def engine_bytes(name):
    check(name in ENGINES)
    paths=[Path('/opt/lightnet/bin')/('backpack-2.1.0' if name=='backpack' else name)]
    if name=='lightnet-link':
        # The image and a source checkout carry the same pinned binary.
        paths[:0]=[Path(__file__).with_name(name),Path(__file__).parent/'benchmark/service'/name]
    for path in paths:
        try:
            data=path.read_bytes()
        except FileNotFoundError:
            continue
        except OSError:
            raise Failure('engineAccess') from None
        if engine_install.digest(data)!=ENGINES[name]:
            raise Failure('wrongEngine')
        return data
    raise Failure('missingEngine')


def helper_bytes(name):
    size,digest=bp_assets.HELPERS[name]
    try:
        data=(Path('/opt/lightnet/bin')/('bp210-'+name)).read_bytes()
    except OSError:
        raise Failure('missingHelper') from None
    if len(data)!=size or engine_install.digest(data)!=digest:
        raise Failure('wrongEngine')
    return data


def release(profile):
    folder=Path(__file__).parent/'benchmark/service'
    # The control helper queries the base template before the first start.
    names=['control.py','lightnet-link@.service']
    if profile['kind']=='Backpack':
        if profile['transport'] in inventory.TUNNEL_CATALOG['Backpack']['activeOnly']:
            names+=['lightnet-bpraw@.service']
        if profile['transport']=='tun':
            names+=['lightnet-bpl3@.service' if profile.get('ipxProfile') in ('xdi','sni') else 'lightnet-bpnet@.service']
        names+=['lightnet-backpack@.service','backpack_exec.py','backpack']
    elif profile.get('ipxProfile') in ('gre','ipip'):
        names+=['lightnet-native@.service','native.py']
    else:
        names+=['lightnet-link']
        if profile['transport'] in inventory.TUNNEL_CATALOG['Backpack']['activeOnly']:
            names+=['lightnet-bpraw@.service']
        if profile['transport']=='tun':
            names+=['lightnet-tun@.service']
    payload={}
    for name in names:
        if name in ENGINES:
            payload[name]=engine_bytes(name)
            continue
        try:
            payload[name]=(folder/name).read_bytes()
        except FileNotFoundError:
            raise Failure('missingEngine') from None
        except OSError:
            raise Failure('engineAccess') from None
    return payload


def manifest_for(payload):
    return {k:[len(v),engine_install.digest(v)] for k,v in payload.items()}


def provision(channel,action,payload):
    # Preflight only needs lengths and hashes, not a second copy of the binary.
    manifest=payload if action=='check' else manifest_for(payload)
    ssh.task(channel,'engine',shlex.join(['python3','-I','-c',Path(engine_install.__file__).read_text()]))
    channel.sendall((json.dumps([action,manifest])+'\n').encode())
    stream=channel.makefile('rb')
    result=stream.readline(1024).strip()
    if action=='install' and result.startswith(b'['):
        names=json.loads(result)
        if not isinstance(names,list) or len(names)!=len(set(names)) or not set(names)<=payload.keys():
            raise Failure('installFailed')
        for name in names:
            data=payload[name]
            for offset in range(0,len(data),65536):
                channel.sendall(data[offset:offset+65536])
        result=stream.readline(64).strip()
    if result in (b'installHost',b'installTun'):
        raise Failure(result.decode())
    if result not in ((b'checked',) if action=='check' else (b'current',b'installed')):
        raise Failure('installFailed')
    return result.decode()


stage_seconds = ContextVar('stage_seconds')


def remote(directory,servers,tokens,sid,action,key,files=None):
    if action=='check':
        files=manifest_for(files)
    if worker.sessions.get() is not None and not ssh.agent_gateway.native(servers[sid]):
        return worker.session_call(directory,servers[sid],tokens,sid,action,key,files,stage_seconds.get())
    return worker.invoke('remote',action,directory,{sid:servers[sid]},tokens,sid,sid,action,key,files)

def control(transport,sock,host,action,key,files):
    if sock.getpeername()[0]!=host['address']:
        raise Failure('linkIP')
    with transport.open_session(timeout=5) as channel:
        channel.settimeout(35 if action=='install' else 24)
        if action in ('check','install'):
            return provision(channel,action,files)
        ssh.task(channel,'control','/usr/local/libexec/lightnet-control')
        if action=='start' and 'backpack.toml' in files:
            action_code='startBackpack'
        elif action=='start' and json.loads(files['config.json']).get('Ports'):
            action_code='startMulti'
        elif action=='start' and json.loads(files['config.json']).get('Reverse'):
            action_code='startReverse'
        elif action=='start' and json.loads(files['config.json']).get('IPX') in ('udp','gre','ipip'):
            action_code='startIPX'
        else:
            action_code=action
        channel.sendall((json.dumps(dict(id=key,action=action_code,files=files))+'\n').encode())
        if not isinstance(transport,ssh.TunnelSession):
            channel.shutdown_write()
        result=channel.makefile('rb').readline(64).strip().decode()
        if result=='backpackMissing':
            raise Failure(result)
        if result not in ('running','stopped','unknown'):
            raise Failure('serviceFailed' if result else 'helperMissing')
        return result


def _remote(directory,servers,tokens,sid,action,key,files=None):
    def send(transport,sock):
        return control(transport,sock,servers[sid],action,key,files)
    return ssh.tunnel_session(directory,sid,servers[sid],tokens,None,False,None,monitor=send)


def operate(directory,servers,tokens,tunnel,key,action,confirm,reserve,previous=None,progress=None):
    check(re.fullmatch('[a-f0-9]{24}',key) and inventory.managed(tunnel))
    check(action in ('start','stop','restart','status'))
    profile=inventory.profile(tunnel,servers)
    check(inventory.managed(profile))
    ids=[profile['source'],profile['destination']]
    addresses=[servers[k]['address'] for k in ids]
    for sid,addr in zip(ids,addresses):
        server=servers[sid]
        if server.get('sample') or not ssh.tunnel_ready(server):
            error=Failure('unverified')
            error.server_id=sid
            raise error
        try:
            ip=(ipaddress.IPv6Address if profile.get('ipxProfile')=='ip6gre' else ipaddress.IPv4Address)(addr)
        except ValueError:
            raise Failure('linkIP')
        if not ip.is_global or ip.is_multicast:
            raise Failure('linkIP')
    family=inventory.TUNNEL_CATALOG[profile['kind']]
    reverse=inventory.direction(profile)=='reverse'
    preview=dict(action=action,engine=family['title'],direction=inventory.direction(profile),listener='source' if reverse else 'destination',mode=family['modes'][profile['transport']],source=addresses[0],destination=addresses[1],
                 port=profile['port'],protocol='UDP' if profile['transport'] in inventory.UDP_MODES else 'TCP')
    if profile['transport']=='tun':
        ipx=profile.get('ipxProfile') or 'tcp'
        preview['ipx']=ipx.upper()
        if profile['kind']=='Backpack':
            preview.update(encrypted=ipx in ('awg','masque','sni','xdi'),protocol=backpack_config.DIRECT[ipx])
            if ipx in backpack_config.PORTLESS:
                for field in ('port','listener','direction'):
                    preview.pop(field)
        elif ipx in ('gre','ipip'):
            for field in ('port','listener','direction'):
                preview.pop(field)
            preview.update(protocol='GRE (47)' if ipx=='gre' else 'IPIP (4)',encrypted=False)
        elif ipx=='udp':
            preview.update(protocol='QUIC (UDP)')
        if ipx=='sit':
            preview.update(localIPv6=profile['tunLocal'],peerIPv6=profile['tunRemote'],mtu=profile['mtu'],route='peer /128 only')
        else:
            preview.update(localIPv4=profile['tunLocal'],peerIPv4=profile['tunRemote'],mtu=profile['mtu'],
                       route='peer /32 only')
    else:
        preview.update(portForward=profile['portForward'])
        if profile['transport']=='xdi':
            preview.update(protocol='ICMP')
    if action in ('start','restart'):
        preview['automaticInstall']=True
    if action!='status' and not confirm([key,tunnel,preview]):
        return preview
    preparing=action in ('start','restart')
    slow=set()
    def perform(sid,op,files=None):
        nonlocal stage
        retryable=preparing and op in ('check','status')
        for attempt in range(1,3 if retryable else 2):
            limit=worker.LIMITS[op]
            if sid in slow or attempt>1:
                limit=min(90,limit*2)
            until=end-worker.CUTOVER_RESERVE if preparing else end
            stage=dict(step=op,server=sid,address=servers[sid]['address'],since=int(time.time()),attempt=attempt)
            if progress:
                progress(stage)
            if until<=time.monotonic():
                raise Failure('operationTimeout')
            token=worker.deadline.set(until)
            seconds=stage_seconds.set(limit)
            started=time.monotonic()
            try:
                result=remote(directory,servers,tokens,sid,op,key,files)
                if time.monotonic()-started>3:
                    slow.add(sid)
                return result
            except Failure as exc:
                if not retryable or attempt==2 or str(exc) not in ('offline','sshFailed','operationTimeout'):
                    raise
                slow.add(sid)
                time.sleep(.25)
            finally:
                stage_seconds.reset(seconds)
                worker.deadline.reset(token)
    def call(i,op,files=None):
        return perform(ids[i],op,files)
    def stop(endpoints):
        nonlocal stage
        errors=[]
        for sid in endpoints:
            try:
                if perform(sid,'stop')!='stopped':
                    if previous is not None:
                        raise Failure('stopFailed')
                    errors.append(stage)
            except Exception as exc:
                if str(exc)=='operationTimeout':
                    raise
                if previous is not None:
                    raise
                errors.append(stage)
        if errors:
            stage=errors[0]
            raise Failure('stopFailed')
    old_ids=[previous['source'],previous['destination']] if previous else ids
    status=tunnel.get('status','unknown')
    tunnel.pop('operationStage',None)
    reserve()
    clients={}
    scope=worker.sessions.set(clients) if preparing else None
    end=time.monotonic()+(worker.EDIT_LIMIT if preparing else worker.OPERATION_LIMIT)
    stage=dict(step='prepare',since=int(time.time()))
    failure=''
    try:
        if action in ('start','restart'):
            if progress:
                progress(stage)
            files=credentials(profile,addresses,key)
            if profile.get('performance'):
                for side in files:
                    side['performance']=profile['performance']
            payload=release(profile)
            for op in ('check','install'):
                for i in (0,1):
                    side=payload
                    if profile['kind']=='Backpack':
                        side=dict(payload)
                        for helper in bp_assets.companions(profile['transport'],i):
                            side[helper]=helper_bytes(helper)
                    call(i,op,side)
        # Prove access to every old and new endpoint on the very sessions
        # used for cutover. A failed read must never trigger a stop.
        if action=='restart':
            for sid in dict.fromkeys(old_ids+ids):
                observed=perform(sid,'status')
                if observed not in ('running','stopped') or (sid not in old_ids and observed!='stopped'):
                    raise Failure('busy')
            if end-time.monotonic()<worker.CUTOVER_RESERVE:
                raise Failure('operationTimeout')
        if action=='start':
            if any(call(i,'status')!='stopped' for i in (0,1)):
                raise Failure('busy')
            if end-time.monotonic()<worker.CUTOVER_RESERVE:
                raise Failure('operationTimeout')
        preparing=False
        status='unknown'
        if action in ('restart','stop'):
            stop(old_ids)
            previous=None
            status='stopped'
        if action in ('start','restart'):
            previous=None
            try:
                for i in ((0,1) if reverse else (1,0)):
                    if call(i,'start',files[i])!='running':
                        raise Failure('serviceFailed')
            except Exception as exc:
                status='unknown'
                if str(exc)=='operationTimeout':
                    raise
                failed_stage=stage
                stop(ids)
                stage=failed_stage
                status='stopped'
                raise
            status='running'
            # Record the binding for Inspect and active probes only after both
            # services start. Never use an old record's flag to choose ingress.
            if 'portForward' in profile:
                tunnel['publicForward']=True
            if profile['kind']=='Backpack':
                tunnel['lastEngineVersion']=family['version']
        elif action=='status':
            states=[call(i,'status') for i in (0,1)]
            status=states[0] if states[0]==states[1] else 'partial'
    except Exception as exc:
        failure=str(exc) if isinstance(exc,Failure) else 'serviceFailed'
        if previous is not None:
            # Preparation failed or the old endpoints did not both stop.
            # Keep their profile so a retry still targets the right services.
            tunnel.clear()
            tunnel.update(previous)
            if preparing or status!='unknown':
                status=previous['status']
            else:
                tunnel.update(armed=False,manualStop=True)
        if status=='changing':
            status='unknown'
        if preparing and previous is not None:
            stage['preserved']=True
        tunnel['operationStage']=stage
    finally:
        if scope is not None:
            worker.sessions.reset(scope)
            for client in clients.values():
                client.close()
    tunnel.pop('cleanupIssues',None)
    tunnel.update(status=status,error=failure,checked=int(time.time()))
    return dict(status=status,error=failure)


def remember_hosts(tunnel,servers):
    hosts=tunnel.setdefault('installedHosts',{})
    a,b=tunnel['source'],tunnel['destination']
    for sid,peer in ((a,b),(b,a)):
        item=hosts.setdefault(sid,dict(address=servers[sid]['address'],peers=[]))
        check(item['address']==servers[sid]['address'])
        if servers[peer]['address'] not in item['peers']:
            item['peers'].append(servers[peer]['address'])


def cleanup_host(directory,servers,tokens,sid,key,host,apply):
    return worker.invoke('cleanup','cleanup',directory,{sid:servers[sid]},tokens,sid,sid,key,host,apply)

def _cleanup_host(directory,servers,tokens,sid,key,host,apply):
    def send(transport,sock):
        if sock.getpeername()[0]!=host['address']:
            raise Failure('linkIP')
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(20)
            ssh.task(channel,'cleanup',shlex.join(['python3','-I','-c',Path(tunnel_cleanup.__file__).read_text()]))
            channel.sendall((json.dumps([key,host['peers'],apply])+'\n').encode())
            if not isinstance(transport,ssh.TunnelSession):
                channel.shutdown_write()
            reply=channel.makefile('rb').readline(64).strip()
            if reply!=(b'removed' if apply is True else b'ready'):
                detail=reply.decode('ascii',errors='replace')
                if detail.startswith('unsafe:') and detail[7:] in tunnel_cleanup.REASONS:
                    raise Failure(detail[7:])
                raise Failure('badReply' if reply else 'noReply')
    ssh.tunnel_session(directory,sid,servers[sid],tokens,None,False,None,monitor=send)


class CleanupFailure(Failure):
    def __init__(self,code,issues):
        super().__init__(code)
        self.issues=issues


def cleanup_reason(exc):
    if str(exc)=='operationTimeout':
        return 'timeout'
    allowed={'sshAuth','sshFailed','keyChanged','unverified','offline','publicOnly','reenter',
             'linkIP','noReply','badReply','busySSH','sshPort','sshUser'}
    if isinstance(exc,Failure) and str(exc) in allowed|tunnel_cleanup.REASONS:
        return str(exc)
    if isinstance(exc,TimeoutError):
        return 'timeout'
    return 'unclassified'


def remove_instances(directory,servers,tokens,key,hosts,progress=None):
    from concurrent.futures import ThreadPoolExecutor
    check(re.fullmatch('[a-f0-9]{24}',key))
    for sid,host in hosts.items():
        server=servers[sid]
        if (server.get('sample') or not ssh.tunnel_ready(server) or server['address']!=host['address']
                or not ipaddress.ip_address(host['address']).is_global):
            raise CleanupFailure('cleanupAccess',[dict(server=sid,reason='cleanupAccess')])
    end=time.monotonic()+worker.OPERATION_LIMIT
    def clean(sid,host,phase):
        token=worker.deadline.set(end)
        try:
            return cleanup_host(directory,servers,tokens,sid,key,host,phase)
        finally:
            worker.deadline.reset(token)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for apply in (False,"stop",True):
            if progress:
                progress(dict(step='stop' if apply=='stop' else 'remove' if apply else 'preflight',since=int(time.time())))
            futures={sid:pool.submit(clean,sid,host,apply)
                     for sid,host in hosts.items()}
            issues=[dict(server=sid,reason=cleanup_reason(exc)) for sid,future in futures.items()
                    if (exc:=future.exception()) is not None]
            if issues:
                code='cleanupStop' if apply=='stop' else 'cleanupIncomplete' if apply else 'cleanupUnsafe'
                raise CleanupFailure(code,issues)


# Retain known fingerprints when upgrading a bundled engine. Never execute
# a remote binary to identify its version.
CORE_HISTORY={
    'lightnet-link':{ENGINES['lightnet-link']:'build '+ENGINES['lightnet-link'][:8],
                     'afcf4c03113f0213d6c33bc60a38320159297271f644b5fb0a3960d8fc602225':'build afcf4c03',
                     'dcd13e222c67a2d7bb5fdb66d8b6d9c5dc6ff147256d830d97a406e77e97ad76':'build dcd13e22'},
    'backpack':{'46a7251c864e6b15021abe75255764ee07360d1b86af80e6b36b45b6aed176a8':'build 46a7251c',
                '68d4fc3d64c43a7cf6fe4a0d071ebfc278cddbe960d03684a0f5aff6f5d2e239':'2.1.0'},
}


def core_status(files):
    result={}
    for name,other,cache in [('lightnet-link','alternate','testLink'),('backpack','legacy','testPack')]:
        history=CORE_HISTORY[name]
        expected=ENGINES[name]
        def version(digest):
            if not digest:
                return ''
            check(re.fullmatch('[a-f0-9]{64}',digest))
            return history.get(digest,'SHA256 '+digest[:10])
        key=name if name in files else other
        digest,usable=files.get(key,('',False))
        cached,ready=files.get(cache,('',False))
        if key not in files:
            status='missing'
        elif not usable:
            status='repair'
        elif digest==expected:
            status='current' if key==name else 'alternate'
        elif digest in history:
            status='update'
        else:
            status='unknown'
        result[name]=dict(status=status,installed=version(digest),target=version(expected),
                          cached=version(cached) if ready else '',
                          removal=dict(key=key,digest=digest) if digest in history or digest==expected else None)
    return result


def engine_host(state,tokens,sid):
    host=state['servers'].get(sid)
    check(host and not host.get('sample') and not host.get('pendingSince'))
    if not ssh.agent_gateway.native(host) and (not host.get('sshChecked') or 'ssh:'+sid not in tokens):
        raise Failure('unverified')
    return host


def core_usage(state,sid,report):
    result=core_status(report['files']) if 'files' in report else {name:{} for name in CORE_HISTORY}
    profiles={name:{} for name in result}
    def label(key):
        server=state['servers'].get(key,{})
        return server.get('label') or server.get('name') or server.get('address') or key
    for key,v in state['tunnels'].items():
        if not inventory.managed(v) or sid not in (v['source'],v['destination']):
            continue
        if v['kind']=='Lightnet' and v.get('ipxProfile') in ('gre','ipip'):
            continue  # These use the native kernel helper, not lightnet-link.
        family=inventory.TUNNEL_CATALOG[v['kind']]
        mode=family['modes'].get(v['transport'],v['transport'])
        if v.get('ipxProfile'):
            mode+=' / '+v['ipxProfile'].upper()
        changing=v.get('status')=='changing' and time.time()-v.get('checked',0)<180
        profiles[family['engine']][key]=dict(id=key,source=label(v['source']),
            destination=label(v['destination']),mode=mode,port=v.get('port'),
            status='changing' if changing else 'stopped')
    for name,item in result.items():
        units=report['usage'].get(name)
        rows=profiles[name]
        if units is None:
            for row in rows.values():
                row['status']='unknown'
        else:
            for key,status in units:
                check(status in ('active','changing'))
                rows.setdefault(key,dict(id=key))['status']=status
        item['usageKnown']=units is not None
        item['tunnels']=sorted(rows.values(),key=lambda row:row['status']=='stopped')
        item['busy']=any(row['status']!='stopped' for row in rows.values())
    return result


def engine_status(directory,state,tokens,d):
    sid=d.get('id')
    engine_host(state,tokens,sid)
    subset=dict(servers=state['servers'],tunnels=state.get('tunnels',{}))
    return worker.invoke('inspect','check',directory,subset,tokens,sid,d)


def _engine_status(directory,state,tokens,d):
    sid=d.get('id')
    host=engine_host(state,tokens,sid)
    def inspect(transport,sock):
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(20)
            ssh.task(channel,'engine',shlex.join(['python3','-I','-c',Path(engine_install.__file__).read_text()]))
            op='inspectUsage' if d.get('usageOnly') is True else 'inspectCores'
            channel.sendall((json.dumps([op,{}])+'\n').encode())
            raw=channel.makefile('rb').readline(262144).strip()
            if raw==b'installHost':
                raise Failure('installHost')
            if not raw.startswith(b'{'):
                raise Failure('engineInspect')
            return core_usage(state,sid,json.loads(raw))
    return ssh.tunnel_session(directory,sid,host,tokens,None,False,None,monitor=inspect)


def install_engine(directory,state,tokens,d,*,stream=False):
    sid=d.get('id')
    engine_host(state,tokens,sid)
    subset=dict(servers=state['servers'],tunnels=state.get('tunnels',{}))
    return worker.invoke('install','download',directory,subset,tokens,sid,d,stream=stream)


def _install_engine(directory,state,tokens,d,report=None):
    from version import VERSION
    sid,name,source=d.get('id'),d.get('engine'),d.get('source')
    check(d.get('confirm') is True and name in ('lightnet-link','backpack'))
    check(source in ('panel','github','url'))
    host=engine_host(state,tokens,sid)
    url=''
    if source=='github':
        url=('https://github.com/AminMGMT/BackPack/releases/download/v2.1.0/backpack_linux_amd64.tar.gz'
             if name=='backpack' else
             f'https://raw.githubusercontent.com/sasantech/lightnet-panel/v{VERSION}/benchmark/service/lightnet-link')
    elif source=='url':
        url=d.get('url')
        if not isinstance(url,str) or not re.fullmatch(r'https://[^\s#@]{1,2048}',url) or not url.isascii():
            raise Failure('engineDownload')
    if ssh.agent_gateway.native(host):
        if source=='url':
            raise Failure('agentSource')
        if name=='lightnet-link':
            url=''  # Use only the bundled, locally pinned binary.
    bundled=engine_bytes(name) if name=='lightnet-link' else None
    size=len(bundled) if bundled is not None else 36535496

    def send(transport,sock):
        if report:
            report('inspect')
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(85)
            ssh.task(channel,'engine',shlex.join(['python3','-I','-c',Path(engine_install.__file__).read_text()]))
            channel.sendall((json.dumps(['core',{'progress':bool(report)}])+'\n'+json.dumps([name,size,ENGINES[name],url])+'\n').encode())
            stream=channel.makefile('rb')
            def read_status():
                # Relay only known stages and bounded byte counters from the peer.
                for _ in range(256):
                    line=stream.readline(64).strip()
                    match=re.fullmatch(rb'(download|verify|install|check) ([0-9]{1,9}) ([0-9]{1,9})',line)
                    if not match or not report:
                        return line
                    stage,count,total=match.groups()
                    report(stage.decode(),int(count),int(total))
                raise Failure('installFailed')
            if report and url:
                report('download')
            status=read_status()
            if status==b'need' and not url:
                data=bundled if bundled is not None else engine_bytes(name)
                last=-1
                for offset in range(0,len(data),65536):
                    channel.sendall(data[offset:offset+65536])
                    sent=min(offset+65536,len(data))
                    tick=sent*100//len(data)
                    if report and tick!=last:
                        report('upload',sent,len(data))
                        last=tick
                status=read_status()
            if status in (b'engineDownload',b'installHost'):
                raise Failure(status.decode())
            if status not in (b'current',b'installed'):
                raise Failure('installFailed')
            return {'status':status.decode()}
    return ssh.tunnel_session(directory,sid,host,tokens,None,False,lambda _:False,monitor=send)


def remove_engine(directory,state,tokens,d):
    sid=d.get('id')
    engine_host(state,tokens,sid)
    subset=dict(servers=state['servers'],tunnels=state.get('tunnels',{}))
    return worker.invoke('remove','stop',directory,subset,tokens,sid,d)


def _remove_engine(directory,state,tokens,d):
    sid,name=d.get('id'),d.get('engine')
    host=engine_host(state,tokens,sid)
    check(d.get('confirm') is True and name in CORE_HISTORY)
    key,checksum=d.get('key'),d.get('digest')
    check(key in (name,'alternate' if name=='lightnet-link' else 'legacy'))
    check(checksum in CORE_HISTORY[name] or checksum==ENGINES[name])
    def remove(transport,sock):
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(20)
            ssh.task(channel,'engine',shlex.join(['python3','-I','-c',Path(engine_install.__file__).read_text()]))
            channel.sendall((json.dumps(['removeCore',[name,key,checksum]])+'\n').encode())
            result=channel.makefile('rb').readline(64).strip()
            if result in (b'engineBusy',b'engineChanged',b'installHost'):
                raise Failure(result.decode())
            if result!=b'removed':
                raise Failure('engineRemovalFailed')
            return {'status':'removed'}
    return ssh.tunnel_session(directory,sid,host,tokens,None,False,None,monitor=remove)
