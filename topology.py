"""Read-only topology snapshots. Never reserve or update a tunnel record."""
import ipaddress
import json
import re
import shlex
import time

import inventory
import monitoring
import agent_gateway

# One ephemeral SSH channel per host, shared by viewers. No files are installed.
WATCH = r'''
import concurrent.futures, re, json, pathlib, socket, subprocess, sys, time

def inspect(job, meta):
    key, family, peer, port, probe = job
    unit = 'lightnet-'+family+'@'+key+'.service'
    try:
        state = subprocess.check_output(
            ['systemctl','show','--property=ActiveState','--value',unit],
            timeout=2,stderr=subprocess.DEVNULL).strip()
        if state in (b'inactive',b'failed'):
            meta['failed']=True
        if state in (b'inactive', b'failed', b'deactivating'):
            return 'down'
        if state == b'activating':
            return 'connecting'
        if state != b'active':
            return 'unknown'
        cfg = json.loads((pathlib.Path('/etc/lightnet-links')/key/'config.json').read_text())
        if cfg.get('Peer') != peer:
            return 'unknown'
        if family in ('native','tun','bpnet','bpl3'):
            dev = 'ln'+(key[:12] if family=='native' else str(port))
            if family in ('bpnet','bpl3'):
                dev=cfg.get('Device','')
                if dev not in ('bp'+key[:9],'bpawg'+key[:9]):
                    return 'unknown'
            if not (pathlib.Path('/sys/class/net')/dev).exists():
                return 'down'
            try:
                base=pathlib.Path('/sys/class/net')/dev/'statistics'
                meta['bytes']=[int((base/(k+'_bytes')).read_text()) for k in ('rx','tx')]
            except (OSError,ValueError):
                pass
            if probe:
                if cfg.get('Other')!=probe:
                    return 'unknown'
                result = subprocess.run(['ping','-n','-I',dev,'-c','1','-W','1',probe],
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=2)
                if result.returncode in (0,1):
                    meta['lost']=result.returncode
                match=re.search(rb'time=([0-9.]+)\s*ms',result.stdout)
                if result.returncode==0 and match:
                    return ['up','ICMP',float(match[1])]
                return {0:'up',1:'down'}.get(result.returncode,'unknown')
        elif probe=='session':
            # Reverse connections maintain a persistent client connection.
            remote = socket.inet_aton(peer)[::-1].hex().upper()+':%04X'%port
            with open('/proc/net/tcp') as f:
                if not any(r.split()[2:4]==[remote,'01'] for r in f):
                    return 'down'
            try:
                stats=subprocess.check_output(['ss','-tinH','dst',peer+':'+str(port)],
                                              timeout=1,stderr=subprocess.DEVNULL)
                match=re.search(rb'\brtt:([0-9.]+)/',stats)
                if match:
                    return ['up','RTT',float(match[1])]
            except (OSError,subprocess.SubprocessError,ValueError):
                pass
        elif probe=='tcp':
            # Direct TCP connects on demand, so an idle socket table is normal.
            if cfg.get('Address')!=peer+':'+str(port) or not cfg.get('Source'):
                return 'unknown'
            try:
                started=time.monotonic()
                with socket.create_connection((peer,port),timeout=1.5):
                    return ['up','TCP',(time.monotonic()-started)*1000]
            except OSError:
                return 'down'
        return 'up'
    except Exception:
        return 'unknown'

previous={}
def sample(job):
    meta={}
    status=inspect(job,meta)
    key,family=job[:2]
    if family in ('link','backpack','bpraw') and (status=='up' or isinstance(status,list)):
        try:
            unit='lightnet-'+family+'@'+key+'.service'
            data=subprocess.check_output(['systemctl','show','-p','IPAccounting,IPIngressBytes,IPEgressBytes,InvocationID',unit],
                                         timeout=2,stderr=subprocess.DEVNULL)
            fields=dict(line.split('=',1) for line in data.decode().splitlines())
            if fields.get('IPAccounting')=='yes':
                meta['bytes']=[int(fields[k]) for k in ('IPIngressBytes','IPEgressBytes')]
                meta['generation']=fields.get('InvocationID')
        except Exception:
            pass
    values=meta.pop('bytes',None)
    generation=meta.pop('generation',None)
    if values and all(0<=n<2**63 for n in values):
        now=time.monotonic()
        old=previous.get(key)
        if old and old[2]==generation and 0.5<now-old[0]<35 and all(a>=b for a,b in zip(values,old[1])):
            meta['rate']=[round((a-b)*8/(now-old[0])/1000000,5) for a,b in zip(values,old[1])]
        previous[key]=(now,values,generation)
        meta['totals']=values
    else:
        previous.pop(key,None)
    return dict(meta,state=status) if meta else status

with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    for line in sys.stdin:
        if len(line)>262144:
            break
        jobs=json.loads(line)
        if not isinstance(jobs,list) or len(jobs)>1024:
            break
        if any(not re.fullmatch('[a-f0-9]{24}',key) or family not in
               ('link','native','tun','bpnet','bpraw','bpl3','backpack')
               or not isinstance(port,int) or not 1<=port<=65535
               for key,family,peer,port,probe in jobs):
            break
        result=dict(zip((j[0] for j in jobs),pool.map(sample,jobs)))
        print(json.dumps(result),flush=True)
        time.sleep(2)
'''
COMMAND = 'python3 -u -c '+shlex.quote(WATCH)


def frame(channel,stream,jobs):
    channel.sendall((json.dumps(jobs)+'\n').encode())
    data=json.loads(stream.readline(65536))
    return dict(status='online',links=data)


def snapshot(directory,state,tokens,enabled,after):
    servers=state['servers']
    jobs={}
    result={}
    pairs={}
    for key,v in state['tunnels'].items():
        if not inventory.managed(v):
            continue
        row=result[key]=dict(status=v.get('status','unknown'),checked=v.get('checked'),error=v.get('error',''))
        if row['status'] in ('stopped','changing'):
            continue
        row.update(status='unknown',checked=None,error='')
        if not enabled or not re.fullmatch('[a-f0-9]{24}',key):
            continue
        try:
            cfg=inventory.profile(v,servers)
            ids=[cfg['source'],cfg['destination']]
            ips=[ipaddress.ip_address(servers[i]['address']) for i in ids]
            if not inventory.managed(cfg) or any(not ip.is_global or ip.is_multicast for ip in ips):
                continue
            if any(servers[i].get('sample') or
                   (not agent_gateway.native(servers[i]) and (not servers[i].get('sshChecked') or 'ssh:'+i not in tokens)) or (i in ('1','2') and 'lab' in state['accounts']) for i in ids):
                continue
            mode=cfg['transport']
            family='backpack' if cfg['kind']=='Backpack' else 'link'
            if mode=='tun':
                family='native' if cfg.get('ipxProfile') in ('gre','ipip') else 'tun'
                if cfg['kind']=='Backpack':
                    family='bpl3' if cfg.get('ipxProfile') in ('xdi','sni') else 'bpnet'
                probes=[cfg['tunRemote'],None]
            elif family=='backpack' and mode in inventory.TUNNEL_CATALOG['Backpack']['activeOnly']:
                family='bpraw'
                probes=[None,None]
            elif mode in inventory.UDP_MODES:
                probes=[None,None]
            elif inventory.direction(cfg)=='reverse':
                probes=[None,'session']
            else:
                probes=['tcp',None]
            pairs[key]=ids
            for i,sid in enumerate(ids):
                jobs.setdefault(sid,[]).append([key,family,str(ips[1-i]),cfg['port'],probes[i]])
        except (ValueError,KeyError,TypeError,inventory.adapters.Failure):
            continue
    hosts=monitoring.snapshot(directory,state,tokens,enabled,after,jobs=jobs)
    for key,ids in pairs.items():
        sides=[hosts.get(sid,{}) for sid in ids]
        states=[item.get('links',{}).get(key) if time.time()-item.get('checked',0)<(25 if monitoring.background else 10) else None
                for item in sides]
        meta=[x if isinstance(x,dict) else {} for x in states]
        states=[x.get('state') if isinstance(x,dict) else x for x in states]
        for field in ('rate','totals'):
            values=meta[0].get(field)
            if isinstance(values,list) and len(values)==2 and all(type(n) in (float,int) and 0<=n<2**63 for n in values):
                result[key][field]=values
        if meta[0].get('lost') in (0,1):
            result[key].update(lost=meta[0]['lost'],probeTime=sides[0]['checked'])
        sample=next((x for x in states if isinstance(x,list) and len(x)==3 and x[0]=='up'
                     and x[1] in ('ICMP','RTT','TCP') and type(x[2]) in (int,float) and 0<=x[2]<60000),None)
        states=[x[0] if isinstance(x,list) and x else x for x in states]
        if 'down' in states:
            status='partial'
        elif 'connecting' in states or any(item.get('status')=='pending' for item in sides):
            status='connecting'
        else:
            status='running' if states==['up','up'] else 'unknown'
        if status=='running' and sample:
            result[key].update(ping=round(sample[2],2),measurement=sample[1])
        checked=min(v.get('checked',0) for v in sides)
        if status=='partial':
            checked=max(v.get('checked',0) for v,x in zip(sides,states) if x=='down')
        if status=='partial' and all(x in ('down','up') for x in states):
            failed=[i for i in (0,1) if meta[i].get('failed') is True and states[i]=='down']
            if failed:
                result[key]['failedSides']=failed
        result[key].update(status=status,checked=checked)
    return dict(links=result,after={sid:v.get('revision') for sid,v in hosts.items()})
