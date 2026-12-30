"""Generate paired Backpack v2.1.0 files. Private keys never go into inventory."""
from base64 import b64encode
import json
import secrets
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from adapters import check

DIRECT = {'awg':'AmneziaWG','masque':'MASQUE','xdi':'XDI','sni':'SNI','gre':'GRE','ip6gre':'IP6GRE','fou-gre':'FOU-GRE',
          'xgre':'XGRE','gue-ipip':'GUE-IPIP','ipip':'IPIP','sit':'SIT'}
PORTLESS = ('gre','ip6gre','xgre','ipip','sit')


# BackPack v2.1.0 internal/manage/{tunnelspec/preset,l3preset}.go.
# The reverse engine reads the actual knobs, not the preset label.
def tuning(mode, preset, client=False):
    if preset == 'auto':
        return {}
    levels = ('balance', 'turbo', 'aggressive')
    check(preset in levels)
    level = levels.index(preset)
    mib = 1 << 20
    buf = (4, 8, 32)[level] * mib
    if mode == 'tun':
        return dict(preset=preset, txqueuelen=(1024, 4096, 16384)[level],
                    sockbuf=buf, qdisc='fq_codel')
    if mode == 'pck-direct':
        return dict(preset=preset)
    plain = mode in ('tcp', 'tcpmux', 'ws', 'wss', 'wsmux', 'wssmux')
    kcp = mode in ('kcp', 'xdi', 'pck')
    mux = kcp or mode in ('tcpmux', 'wsmux', 'wssmux')
    values = dict(preset=preset, nodelay=True, keepalive_period=75 if plain else (75,75,60)[level])
    if not plain:
        values.update(so_rcvbuf=buf, so_sndbuf=buf)
    if client:
        if plain:
            pool = (8 if mux else 4, 8, 32)[level]
            values.update(dial_timeout=10, retry_interval=3)
        else:
            pool = ((4,8,16) if mux else (4,16,32))[level]
        values.update(connection_pool=pool, aggressive_pool=preset=='aggressive')
    else:
        values.update(channel_size=((1024,2048,4096) if plain else (2048,4096,8192))[level],
                      heartbeat=((40,40,20) if plain else (40,40,25))[level])
    if mux:
        values['mux_session' if client else 'mux_con'] = ((8,8,4) if plain else (4,8,16))[level]
        # The spelling of mux_recievebuffer is part of the engine's TOML schema.
        values.update(mux_version=1 if plain else 2,
                      mux_framesize=32768 if plain else (32768,32768,65535)[level],
                      mux_recievebuffer=4*mib if plain else (4,16,32)[level]*mib,
                      mux_streambuffer=65536 if plain else (mib//4,2*mib,16*mib)[level])
    if kcp:
        window = (512,1024,2048)[level]
        values.update(kcp_mtu=1250, kcp_interval=10, kcp_resend=2, kcp_nodelay=1,
                      kcp_nocongestion=1, kcp_acknodelay=True, kcp_sndwnd=window,
                      kcp_rcvwnd=window, kcp_datashards=10, kcp_parityshards=level+2)
    return values


def device(key, mode):
    return ('bpawg' if mode=='awg' else 'bp') + key[:9]


def table(name, **values):
    return '[' + name + ']\n' + ''.join(f'{k}={json.dumps(v)}\n' for k,v in values.items())


def encoded(data):
    return b64encode(data).decode('ascii')


def direct(profile, addresses, key):
    mode=profile['ipxProfile']
    check(mode in DIRECT and len(key)==24)
    peers=[profile['tunLocal'],profile['tunRemote']]
    dev=device(key,mode)
    l3=tuning("tun",profile.get("performance","auto"))
    mtu=profile['mtu']
    token=secrets.token_hex(32)
    if mode=='awg':
        keys=[X25519PrivateKey.generate() for _ in peers]
        psk=encoded(secrets.token_bytes(32))
        headers=secrets.SystemRandom().sample(range(5,2**32),4)
        params=table('awg.obfuscation',s1=16,s2=24,s3=16,s4=16,
                     header_protection_key=encoded(secrets.token_bytes(32)),
                     **{'h'+str(i+1):str(v) for i,v in enumerate(headers)})
    files=[]
    for i,local in enumerate(peers):
        peer=peers[1-i]
        if mode=='awg':
            text=table('awg',interface=dev,address=local+'/32',peer_address=peer+'/32',
                       listen_port=profile['port'] if i else 0,
                       endpoint='' if i else f"{addresses[1]}:{profile['port']}",
                       private_key=encoded(keys[i].private_bytes_raw()),
                       peer_public_key=encoded(keys[1-i].public_key().public_bytes_raw()),
                       preshared_key=psk,mtu=mtu,keepalive=0 if i else 25)+params
        elif mode in ('xdi','sni'):
            domain=dict(sni_domain=profile['visionDomain']) if mode=='sni' else {}
            text=table('l3',**l3,carrier=mode,mode='listen' if i else 'dial',
                       addr=f"{addresses[1]}:{profile['port']}",token=token,iface=dev,
                       local_ip=local+'/32',peer_ip=peer,mtu=mtu,**domain)
        elif mode=='masque':
            tls=dict(masque_cert='host.crt',masque_key='host.key') if i else dict(masque_ca='ca.crt',masque_server_name=addresses[1])
            text=table('l3',**l3,carrier=mode,mode='listen' if i else 'dial',
                       addr=f"{addresses[1]}:{profile['port']}",token=token,iface=dev,
                       masque_target=f"127.0.0.1:{49000+int(key[:8],16)%16000}",
                       local_ip=local+'/32',peer_ip=peer,mtu=mtu,**tls)
        elif mode in ('gre','ip6gre'):
            text=table('l3',**l3,carrier=mode,mode='listen' if i else 'dial',
                       addr=addresses[1-i],gre_local=addresses[i],iface=dev,
                       gre_key=int(token[:7],16) or 1,local_ip=local+'/32',peer_ip=peer,mtu=mtu)
        else:
            text=table('kernel',method=mode,role='kharej' if i else 'iran',
                       interface=dev,local_addr=addresses[i],remote_addr=addresses[1-i],
                       local_ip=local+('/128' if mode=='sit' else '/32'),peer_ip=peer,
                       token=token,mtu=mtu,port=0 if mode in PORTLESS else profile['port'])
        meta=dict(Mode='bpl3' if mode in ('xdi','sni') else 'bpnet',Peer=addresses[1-i],Other=peer,Device=dev,Local=local,Carrier=mode)
        files.append({'config.json':json.dumps(meta),'backpack.toml':text})
    return files


def https(mode,addresses,port,ports,tls,domain=None,*,bind="127.0.0.1",preset="auto"):
    """Managed helpers only expose their authenticated listener, never a public proxy."""
    import uuid
    import base64
    endpoint=f'{addresses[0]}:{port}'
    inner=secrets.choice([p for p in range(48000,49000) if p!=port and p not in dict(ports)])
    local=f'127.0.0.1:{inner}'
    common=dict(transport='tcp',token=secrets.token_hex(32),peer_auth='required',
                skip_optz=True,log_level='error')
    configs=[table('server',bind_addr=local,ports=[f'{bind}:{a}={b}' for a,b in ports],**common,**tuning("tcp",preset)),
             table('client',remote_addr=local,**common,**tuning("tcp",preset,True))]
    options=[dict(listen=endpoint),dict(server=endpoint)]
    if mode=='native':
        shared=dict(username=secrets.token_hex(12),password=secrets.token_hex(24))
    else:
        shared=dict(mode=mode,uuid=str(uuid.uuid4()),server_name=domain if mode=='vision' else 'lightnet.invalid')
    if mode=='vision':
        private=X25519PrivateKey.generate()
        def encode(data):
            return base64.urlsafe_b64encode(data).decode().rstrip('=')
        shared.update(short_id=secrets.token_hex(8))
        options[0].update(target=domain+':443',private_key=encode(private.private_bytes_raw()))
        options[1].update(public_key=encode(private.public_key().public_bytes_raw()))
    else:
        if mode=='xhttp':
            shared.update(path='/'+secrets.token_hex(16))
        options[0].update(certificate='@CRED@host.crt',key='@CRED@host.key')
        options[1].update(ca_file='@CRED@ca.crt')
    result=[]
    for i,role in enumerate(('server','client')):
        command=('sing-box','naive')[i] if mode=='native' else 'xray'
        configs[i]+=table(role+('.naive' if mode=='native' else '.xray'),
                          binary='@BIN@/'+command,**options[i],**shared)
        meta=dict(Mode='backpack',Peer=addresses[1-i],Helper=mode,Side=i)
        files={'config.json':json.dumps(meta),'backpack.toml':configs[i]}
        if mode!='vision':
            files.update({k:v for k,v in tls[i].items() if (k=='ca.crt')==bool(i)})
        result.append(files)
    return result
