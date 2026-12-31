"""Inventory storage rules and offline provider samples."""
import ipaddress
import os
import re
from pathlib import Path

import pycountry
from cryptography.fernet import Fernet

import backpack_config
import adapters
from adapters import Failure


def vault(directory):
    # Stored outside SQLite and LN01 exports. Keep this file when moving a volume.
    path = Path(directory) / "credentials.key"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "wb") as file:
            file.write(Fernet.generate_key())
    return Fernet(path.read_bytes())


def encrypt(directory, token):
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]{1,2048}", token):
        raise Failure("credentials")
    return "enc:v1:" + vault(directory).encrypt(token.encode()).decode()


def decrypt(directory, token):
    if token and token.startswith("enc:v1:"):
        return vault(directory).decrypt(token[7:].encode()).decode()
    return token  # Existing installations may have previously stored raw tokens.


def address(value):
    value = value.strip().lower().rstrip(".")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        parts = value.split(".")
        if (len(value) > 253 or parts[-1].isdigit() or
                not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in parts)):
            raise Failure("address")
        return value


def server(old, data):
    label = data["label"].strip()
    if not 0 < len(label) <= 80:
        raise Failure("label")
    notes = data.get("notes", old.get("notes", ""))
    if not isinstance(notes, str) or len(notes) > 5000:
        raise Failure("notes")
    item = dict(old, label=label, notes=notes)
    if not old.get("account"):
        country, region = data.get("country","").strip().upper(), data.get("region","").strip()
        if country and (not re.fullmatch("[A-Z]{2}", country) or not pycountry.countries.get(alpha_2=country)):
            raise Failure("country")
        if len(region) > 100:
            raise Failure("region")
        provider = data.get("provider", old.get("provider", "Manual")).strip() or "Manual"
        if len(provider) > 80:
            raise Failure("provider")
        item.update(provider=provider, country=country, region=region, manual=True,
                    address=address(data["address"]), status=old.get("status", "unknown"))
    if "agent" in data:
        if old.get("agent") and old["agent"] != data["agent"]:
            raise Failure("invalid")
        item["agent"] = adapters.endpoint(data["agent"]) if data["agent"] else ""
    if "publicKey" in data:
        item["publicKey"] = data["publicKey"]
    return item


def discover(account, token, bridge=None):
    provider = account["provider"]
    if provider not in adapters.providers:
        raise Failure("provider")
    if account.get("fixture"):
        index = list(adapters.providers).index(provider)
        return {str(i): dict(provider=provider, name=f"sample-{provider.lower()}-{i}",
                             region=region, country=country, status="unknown", sample=True, vcpus=2, ramGB=4, diskGB=80,
                             address=f"198.51.100.{10*index+i}")
                for i, (country, region) in enumerate([("DE","Berlin"),("NL","Amsterdam")],1)}
    if bridge:
        import provider_bridge
        return provider_bridge.fetch(bridge,provider,token)
    return adapters.inventory(provider, token)


# Keys are stable on disk. Labels belong to Lightnet, not a wire compatibility claim.
TUNNEL_CATALOG = {
    'Lightnet': dict(title='backhaul',engine='lightnet-link',directions=['direct','reverse'],
                     modes={'tcp':'TCP','tcp-smux':'TCPMux','tcp-yamux':'XTCPMux',
                            'ws':'WSS','ws-smux':'WSSMux','ws-yamux':'XWSMux','quic':'QUIC','tun':'TUN'},
                     ipx={'tcp':'TCP','udp':'UDP · QUIC','gre':'GRE','ipip':'IPIP'}),
    'Backpack': dict(title='Backpack',engine='backpack',directions=['reverse'],
                     version='2.1.0',activeOnly=['pck','xdi','pck-direct'],ipx=backpack_config.DIRECT, modes={'tcp':'TCP','tcpmux':'TCPMux','ws':'WS','wsmux':'WSMux','quic':'QUIC',
                       'wss':'WSS','wssmux':'WSSMux','stealth':'Stealth','kcp':'KCP + FEC','udp':'UDP','native':'Native','xhttp':'XHTTP','vision':'Vision','pck':'PCK','xdi':'XDI','pck-direct':'PCK Direct','tun':'Direct · L3'}),
}
SERVICE_MODES=tuple(TUNNEL_CATALOG['Lightnet']['modes'])
UDP_MODES=('quic','kcp','udp')
TRIAL_MODES={v['engine']:tuple(k for k in v['modes'] if k!='tun' and k not in v.get('activeOnly',())) for v in TUNNEL_CATALOG.values()}
LIGHTNET_MODES=TRIAL_MODES['lightnet-link']


def vision_domain(data):
    value=data.get('visionDomain','')
    if not isinstance(value,str) or len(value)>253 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',value.lower()):
        raise Failure('visionDomain')
    return value.lower()


def direction(data):
    choices=TUNNEL_CATALOG[data.get('kind','Lightnet')]['directions']
    if data.get('kind')=='Backpack' and data.get('transport') in ('tun','pck-direct'):
        choices=['direct']
    value=data.get('direction',choices[0])
    if value not in choices:
        raise Failure('badDirection')
    return value


def managed(v):
    return v['kind']=='Lightnet' or (v['kind']=='Backpack' and 'transport' in v and ('target' in v or v['transport']=='tun'))


# Legacy records remain readable, but are never started implicitly.
BACKHAUL = {
    "tcp":"TCP", "tcpmux":"TCPMux", "ws":"WS", "wss":"WSS",
    "wsmux":"WSMux", "wssmux":"WSSMux", "xtcpmux":"XTCPMux",
    "xwsmux":"XWSMux", "anytls":"AnyTLS", "tun":"TUN", "quic":"QUIC",
}
IPX_PROFILES = ("ipip","gre","icmp","tcp","udp","bip")


RUNNABLE_IPX = tuple(TUNNEL_CATALOG['Lightnet']['ipx'])


def tun_settings(data):
    try:
        local=ipaddress.IPv4Address(str(data.get("tunLocal","10.77.1.1")))
        remote=ipaddress.IPv4Address(str(data.get("tunRemote","10.77.1.2")))
    except ValueError:
        raise Failure("tunAddress") from None
    private=[ipaddress.IPv4Network(prefix) for prefix in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
    if local==remote or not any(local in net and remote in net for net in private):
        raise Failure("tunAddress")
    mtu=data.get("mtu",1400)
    if type(mtu) is not int or not 576<=mtu<=1500:
        raise Failure("tunMTU")
    return dict(tunLocal=str(local),tunRemote=str(remote),mtu=mtu)


def forward_pairs(data):
    raw=data.get('portForward')
    if 'portForward' not in data:
        if any(type(data.get(k)) is not int for k in ('forward','target')):
            raise Failure('badForward')
        raw=f"{data['forward']}={data['target']}"
    if not isinstance(raw,str) or len(raw)>4096:
        raise Failure('badForward')
    def span(value):
        if not re.fullmatch(r'[0-9]{1,5}(?:-[0-9]{1,5})?',value):
            raise Failure('badForward')
        parts=list(map(int,value.split('-')))
        if not 1024<=parts[0]<=parts[-1]<=65535:
            raise Failure('badForward')
        return range(parts[0],parts[-1]+1)
    pairs={}
    for item in raw.replace('،',',').split(','):
        sides=re.sub(r'\s*([=-])\s*',r'\1',item.strip()).split('=')
        left,right=span(sides[0]),span(sides[-1])
        if len(sides)>2 or len(left)!=len(right):
            raise Failure('badForward')
        if len(left)+len(pairs)>256:
            raise Failure('forwardLimit')
        for src,dst in zip(left,right):
            if src in pairs:
                raise Failure('duplicateForward')
            pairs[src]=dst
    return list(pairs.items())


def tunnel_bindings(cfg, servers):
    """Public sockets a managed profile would listen on, excluding dial targets."""
    if not managed(cfg):
        return set()
    mode = cfg['transport']
    carrier = cfg.get('ipxProfile') if mode == 'tun' else mode
    if mode == 'tun' and carrier in backpack_config.PORTLESS:
        return set()

    def address(side):
        value = servers[cfg[side]]['address'].strip()
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            return value.rstrip('.').lower()

    bindings = set()
    if carrier != 'xdi':  # XDI uses ICMP.
        sides = ('source', 'destination') if carrier in ('fou-gre','gue-ipip') else (
            'source' if direction(cfg)=='reverse' else 'destination',)
        proto = 'UDP' if carrier in (*UDP_MODES,'awg','masque','fou-gre','gue-ipip') else 'TCP'
        for side in sides:
            bindings.add((address(side), proto, cfg['port']))
    if mode != 'tun':
        host = address('source')
        proto = 'UDP' if mode=='udp' else 'TCP'
        for port, _ in forward_pairs(cfg):
            bindings.add((host, proto, port))
    return bindings


def port_conflicts(cfg, servers, tunnels, exclude=None):
    requested = tunnel_bindings(cfg, servers)
    if not requested:
        return []
    matches = []
    for key, saved in tunnels.items():
        if key == exclude:
            continue
        profiles = [saved]
        if saved.get('status')=='changing' and saved.get('pendingProfile'):
            profiles.append(saved['pendingProfile'])
        seen = set()
        for other in profiles:
            try:
                overlap = requested.intersection(tunnel_bindings(other, servers)) - seen
                if not overlap:
                    continue
                family = TUNNEL_CATALOG[other['kind']]
                mode = family['modes'][other['transport']]
                if other['transport']=='tun':
                    mode = family['ipx'].get(other.get('ipxProfile'), mode)
                endpoints = [servers[other[k]]['address'] for k in ('source','destination')]
            except (Failure, KeyError, TypeError, ValueError):
                # Legacy records may reference a removed server or an obsolete mode.
                continue
            seen.update(overlap)
            grouped = {}
            for host, proto, port in sorted(overlap):
                grouped.setdefault((host,proto), []).append(port)
            for (host,proto),ports in grouped.items():
                matches.append(dict(id=key, name=other.get('name',''), engine=family['title'],
                                    mode=mode, endpoints=endpoints, address=host, protocol=proto,
                                    ports=ports, stopped=saved.get('status')=='stopped'))
    return sorted(matches, key=lambda match: match['stopped'])


def forward_config(data):
    pairs=forward_pairs(data)
    side=0 if direction(data)=='reverse' else 1
    if any(pair[side]==data['port'] for pair in pairs):
        raise Failure('forwardConflict')
    return dict(forward=pairs[0][0],target=pairs[0][1],
                portForward=data.get('portForward') or str(pairs[0][0])+
                (f'={pairs[0][1]}' if pairs[0][0]!=pairs[0][1] else ''))


def profile(data, servers):
    kind = data["kind"]
    src, dst = data["source"], data["destination"]
    a, b = servers.get(src), servers.get(dst)
    if not a or not b or src == dst or not a["address"] or not b["address"] or a["address"] == b["address"]:
        raise Failure("endpoints")
    def port(k):
        n = data[k]
        if type(n) is not int or not 1024 <= n <= 65535:
            raise Failure("port")
        return n
    config = dict(kind=kind, source=src, destination=dst, port=port("port"))
    performance=data.get('performance','auto')
    adapters.check(performance in ('auto','balance','turbo','aggressive'))
    if performance!='auto':
        config['performance']=performance
    if 'name' in data:
        name=data['name']
        adapters.check(isinstance(name,str) and len(name)<=64 and name.isprintable())
        config['name']=name.strip()
    if kind == "Lightnet":
        adapters.check(data["transport"] in SERVICE_MODES)
        if data['transport']=='tun':
            ipx=data.get('ipxProfile','')
            adapters.check(ipx=='' or ipx in IPX_PROFILES)
            # Old Backhaul records are inert. Never run another encapsulation as TCP.
            if ipx and ipx not in RUNNABLE_IPX:
                config['kind']='Backhaul'
            config.update(transport='tun',ipxProfile=ipx,**tun_settings(data))
            if config['kind']=='Lightnet' and ipx not in ('gre','ipip'):
                config.update(direction=direction(data))
            if ipx in ('gre','ipip') and config['mtu']>1476:
                raise Failure('nativeMTU')
            return config
        config.update(direction=direction(data),transport=data["transport"],**forward_config(data))
    elif kind == "Backpack":
        if 'transport' in data or 'target' in data or 'portForward' in data:
            mode=data.get('transport')
            adapters.check(isinstance(mode,str) and mode in TUNNEL_CATALOG[kind]['modes'])
            if mode=='tun':
                ipx=data.get('ipxProfile')
                adapters.check(isinstance(ipx,str) and ipx in backpack_config.DIRECT)
                if ipx=='sni':
                    config['visionDomain']=vision_domain(data)
                if ipx=='sit':
                    try:
                        ips=[ipaddress.IPv6Address(data[k]) for k in ('tunLocal','tunRemote')]
                    except (ValueError,TypeError,KeyError):
                        raise Failure('bpAddress') from None
                    if ips[0]==ips[1] or any(ip not in ipaddress.ip_network('fc00::/7') or ip.scope_id for ip in ips):
                        raise Failure('bpAddress')
                    options=dict(tunLocal=str(ips[0]),tunRemote=str(ips[1]),mtu=data.get('mtu',1360))
                else:
                    options=tun_settings({'mtu':1360,**data})
                if type(options['mtu']) is not int or not 1280<=options['mtu']<=1380:
                    raise Failure('bpMTU')
                config.update(transport=mode,direction=direction(data),ipxProfile=ipx,**options)
            else:
                config.update(transport=mode,direction=direction(data),**forward_config(data))
                if mode=='vision':
                    config['visionDomain']=vision_domain(data)
        else:
            config.update(forward=port("forward"))
            adapters.check(config["forward"] != config["port"])
    elif kind == "Backhaul":
        transport = data.get("transport","tcp")
        adapters.check(isinstance(transport,str) and transport in BACKHAUL)
        config.update(transport=transport,sourceNet="",destinationNet="")
        if transport=="tun":
            profile = data.get("ipxProfile","")
            adapters.check(profile == "" or profile in IPX_PROFILES)
            config.update(ipxProfile=profile,**tun_settings(data))
            return config
        config.update(forward=port("forward"))
        if config["forward"] == config["port"]:
            raise Failure("port")
    else:
        raise Failure("invalid")
    return config
