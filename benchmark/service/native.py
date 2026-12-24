#!/usr/bin/python3
"""Manage one kernel point-to-point interface, with explicit ownership checks."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess
import sys


def ip(*args):
    return subprocess.check_output(['ip',*args],timeout=4)


def change(op,key,config):
    if not re.fullmatch('[a-f0-9]{24}',key) or op not in ('up','down','status'):
        raise ValueError()
    name='ln'+key[:12]
    marker='lightnet-'+key
    links=json.loads(ip('-j','-d','link','show'))
    existing=next((x for x in links if x['ifname']==name),None)
    if existing and existing.get('ifalias')!=marker:
        raise ValueError('Interface name already in use')
    if op=='down':
        if existing:
            ip('link','del','dev',name)
        return
    if op=='status':
        if not existing or 'UP' not in existing['flags']:
            raise ValueError('Interface down')
        return
    if existing:
        raise ValueError('Interface exists')
    mode=config['IPX']
    if mode not in ('ipip','gre'):
        raise ValueError()
    local,peer,inner,other=[ipaddress.IPv4Address(config[k]) for k in ('Outer','Peer','Inner','Other')]
    mtu=config['MTU']
    if not inner.is_private or not other.is_private or inner==other or local==peer or not 576<=mtu<=1476:
        raise ValueError()
    if any(str(addr['local']) in (str(inner),str(other)) for link in json.loads(ip('-j','-4','addr'))
           for addr in link['addr_info']):
        raise ValueError('Address in use')
    for addr in (inner,other):
        routes=json.loads(ip('-j','-4','route','show','table','all','match',str(addr)))
        if any(r.get('dst')!='default' for r in routes):
            raise ValueError('Address overlaps existing route')
    ip('link','add','name',name,'type',mode,'local',str(local),'remote',str(peer),'ttl','64')
    try:
        ip('link','set','dev',name,'alias',marker)
        ip('addr','add',str(inner),'peer',str(other)+'/32','dev',name)
        ip('link','set','dev',name,'mtu',str(mtu),'up')
    except Exception:
        ip('link','del','dev',name)
        raise


if __name__=='__main__':
    op,key=sys.argv[1:]
    if not re.fullmatch('[a-f0-9]{24}',key):
        raise SystemExit(2)
    cfg=json.loads((Path('/etc/lightnet-links')/key/'config.json').read_text()) if op=='up' else {}
    change(op,key,cfg)
