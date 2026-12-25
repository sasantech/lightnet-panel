"""Management of panel-managed, fixed-endpoint Lightnet services."""
import datetime
from pathlib import Path
import shlex
import engine_install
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
import server_access as ssh


def credentials(profile,addresses):
    pairs=inventory.forward_pairs(profile) if profile['transport']!='tun' else []
    reverse=inventory.direction(profile)=='reverse'
    if profile.get('kind')=='Backpack':
        mode=profile['transport']
        check(mode in inventory.TUNNEL_CATALOG['Backpack']['modes'])
        address=f"{addresses[0]}:{profile['port']}"
        token=secrets.token_hex(32)
        common=f'transport="{mode}"\ntoken="{token}"\nlog_level="error"\n'
        ports=json.dumps([f'127.0.0.1:{src}={dst}' for src,dst in pairs])
        server='[server]\n'+common+f'bind_addr="{address}"\nports={ports}\n'
        client='[client]\n'+common+f'remote_addr="{address}"\n'
        return [{'config.json':json.dumps(dict(Mode='backpack',Peer=addresses[1-i])),
                 'backpack.toml':text} for i,text in enumerate((server,client))]
    now=datetime.datetime.now(datetime.timezone.utc)
    def subject(label):
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,label)])
    def cert(key,label):
        return (x509.CertificateBuilder().subject_name(subject(label)).issuer_name(subject('Lightnet'))
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=365)))
    ca=ed25519.Ed25519PrivateKey.generate()
    root=cert(ca,'Lightnet').add_extension(x509.BasicConstraints(True,0),True).sign(ca,None)
    files=[]
    listener=0 if reverse else 1
    for i in (0,1):
        usage=ExtendedKeyUsageOID.SERVER_AUTH if i==listener else ExtendedKeyUsageOID.CLIENT_AUTH
        key=ed25519.Ed25519PrivateKey.generate()
        leaf=(cert(key,addresses[i]).add_extension(x509.ExtendedKeyUsage([usage]),True)
              .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(addresses[i]))]),False)
              .sign(ca,None))
        cfg=dict(Source=i!=listener,Reverse=reverse,Address=f"{addresses[listener]}:{profile['port']}",Peer=addresses[1-i],
                 Mode=profile['transport'])
        if profile['transport']=='tun':
            cfg.update(Port=profile['port'],MTU=profile['mtu'],IPX=profile.get('ipxProfile') or 'tcp',Outer=addresses[i],
                       Inner=profile['tunRemote' if i else 'tunLocal'],
                       Other=profile['tunLocal' if i else 'tunRemote'])
        else:
            cfg.update(Port=pairs[0][i])
            if len(pairs)>1:
                cfg['Ports']=[pair[i] for pair in pairs]
        if cfg.get('IPX') in ('gre','ipip'):
            files.append({'config.json':json.dumps(cfg)})
            continue
        files.append({'config.json':json.dumps(cfg),'ca.crt':root.public_bytes(pem.Encoding.PEM).decode(),
                      'host.crt':leaf.public_bytes(pem.Encoding.PEM).decode(),
                      'host.key':key.private_bytes(pem.Encoding.PEM,pem.PrivateFormat.PKCS8,pem.NoEncryption()).decode()})
    return files


def engine_bytes(name):
    check(name in ENGINES)
    paths=[Path('/opt/lightnet/bin')/name]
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


def release(profile):
    folder=Path(__file__).parent/'benchmark/service'
    # The control helper queries the base template before the first start.
    names=['control.py','lightnet-link@.service']
    if profile['kind']=='Backpack':
        names+=['lightnet-backpack@.service','backpack']
    elif profile.get('ipxProfile') in ('gre','ipip'):
        names+=['lightnet-native@.service','native.py']
    else:
        names+=['lightnet-link']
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


def provision(channel,action,payload):
    manifest={k:[len(v),engine_install.digest(v)] for k,v in payload.items()}
    channel.exec_command(shlex.join(['python3','-I','-c',Path(engine_install.__file__).read_text()]))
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


def remote(directory,servers,tokens,sid,action,key,files=None):
    def send(transport,sock):
        if sock.getpeername()[0]!=servers[sid]['address']:
            raise Failure('linkIP')
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(18)
            if action in ('check','install'):
                return provision(channel,action,files)
            channel.exec_command('/usr/local/libexec/lightnet-control')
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
            channel.shutdown_write()
            result=channel.makefile('rb').readline(64).strip().decode()
            if result=='backpackMissing':
                raise Failure(result)
            if result not in ('running','stopped','unknown'):
                raise Failure('serviceFailed' if result else 'helperMissing')
            return result
    return ssh.open_session(directory,sid,servers[sid],tokens,None,False,None,monitor=send)


def operate(directory,servers,tokens,tunnel,key,action,confirm,reserve):
    check(re.fullmatch('[a-f0-9]{24}',key) and inventory.managed(tunnel))
    check(action in ('start','stop','restart','status'))
    profile=inventory.profile(tunnel,servers)
    check(inventory.managed(profile))
    ids=[profile['source'],profile['destination']]
    addresses=[servers[k]['address'] for k in ids]
    for sid,addr in zip(ids,addresses):
        server=servers[sid]
        if server.get('sample') or not server.get('sshChecked'):
            raise Failure('unverified')
        try:
            ip=ipaddress.IPv4Address(addr)
        except ValueError:
            raise Failure('linkIP')
        if not ip.is_global or ip.is_multicast:
            raise Failure('linkIP')
    family=inventory.TUNNEL_CATALOG[profile['kind']]
    reverse=inventory.direction(profile)=='reverse'
    preview=dict(action=action,engine=family['title'],direction=inventory.direction(profile),listener='source' if reverse else 'destination',mode=family['modes'][profile['transport']],source=addresses[0],destination=addresses[1],
                 port=profile['port'],protocol='UDP' if profile['transport']=='quic' else 'TCP')
    if profile['transport']=='tun':
        ipx=profile.get('ipxProfile') or 'tcp'
        preview['ipx']=ipx.upper()
        if ipx in ('gre','ipip'):
            for field in ('port','listener','direction'):
                preview.pop(field)
            preview.update(protocol='GRE (47)' if ipx=='gre' else 'IPIP (4)',encrypted=False)
        elif ipx=='udp':
            preview.update(protocol='QUIC (UDP)')
        preview.update(localIPv4=profile['tunLocal'],peerIPv4=profile['tunRemote'],mtu=profile['mtu'],
                       route='peer /32 only')
    else:
        preview.update(portForward=profile['portForward'])
    if action in ('start','restart'):
        preview['automaticInstall']=True
    if action!='status' and not confirm([key,tunnel,preview]):
        return preview
    def call(i,op,files=None):
        return remote(directory,servers,tokens,ids[i],op,key,files)
    def stop():
        errors=[]
        for i in (0,1):
            try:
                if call(i,'stop')!='stopped':
                    errors.append('serviceFailed')
            except Exception:
                errors.append('stopFailed')
        if errors:
            raise Failure('stopFailed')
    status=tunnel.get('status','unknown')
    reserve()
    failure=''
    try:
        if action in ('start','restart'):
            payload=release(profile)
            for op in ('check','install'):
                for i in (0,1):
                    call(i,op,payload)
        status='unknown'
        if action in ('restart','stop'):
            stop()
            status='stopped'
        if action in ('start','restart'):
            if any(call(i,'status')!='stopped' for i in (0,1)):
                raise Failure('busy')
            files=credentials(profile,addresses)
            try:
                for i in ((0,1) if reverse else (1,0)):
                    if call(i,'start',files[i])!='running':
                        raise Failure('serviceFailed')
            except Exception:
                stop()
                status='stopped'
                raise
            status='running'
        elif action=='status':
            states=[call(i,'status') for i in (0,1)]
            status=states[0] if states[0]==states[1] else 'partial'
    except Exception as exc:
        failure=str(exc) if isinstance(exc,Failure) else 'serviceFailed'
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
    import tunnel_cleanup
    def send(transport,sock):
        if sock.getpeername()[0]!=host['address']:
            raise Failure('linkIP')
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(20)
            channel.exec_command(shlex.join(['python3','-I','-c',Path(tunnel_cleanup.__file__).read_text()]))
            channel.sendall((json.dumps([key,host['peers'],apply])+'\n').encode())
            channel.shutdown_write()
            reply=channel.makefile('rb').readline(64).strip()
            if reply!=(b'removed' if apply else b'ready'):
                raise Failure('cleanupUnsafe')
    ssh.open_session(directory,sid,servers[sid],tokens,None,False,None,monitor=send)


def remove_instances(directory,servers,tokens,key,hosts):
    from concurrent.futures import ThreadPoolExecutor
    check(re.fullmatch('[a-f0-9]{24}',key))
    for sid,host in hosts.items():
        server=servers[sid]
        if (server.get('sample') or not server.get('sshChecked') or server['address']!=host['address']
                or not ipaddress.IPv4Address(host['address']).is_global):
            raise Failure('cleanupAccess')
    with ThreadPoolExecutor(max_workers=4) as pool:
        for apply in (False,True):
            futures=[pool.submit(cleanup_host,directory,servers,tokens,sid,key,host,apply)
                     for sid,host in hosts.items()]
            if any(f.exception() is not None for f in futures):
                raise Failure('cleanupIncomplete' if apply else 'cleanupUnsafe')
