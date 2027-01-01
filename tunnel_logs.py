"""Bounded, read-only journal streams for verified Lightnet hosts."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import re
import shlex
import socket
import threading
import time

import inventory
import server_access as ssh
from adapters import check, Failure

_lock = threading.Lock()
_streams = {}
_pool = ThreadPoolExecutor(max_workers=12, thread_name_prefix='journal')
_sensitive = re.compile(r'password|passwd|secret|token|authorization|cookie|api.?key|private.?key|bearer |://[^/ ]+@|[A-Za-z0-9+/=_-]{48,}', re.I)


def entry(line):
    row = json.loads(line)
    message = row.get('MESSAGE')
    if not isinstance(message,str):
        return None
    if _sensitive.search(message):
        message = '[redacted]'
    return [int(row['__REALTIME_TIMESTAMP'])//1000, re.sub(r'[\x00-\x1f\x7f]', ' ',message)[:640]]


def unit_name(key,v):
    check(re.fullmatch('[a-f0-9]{24}',key) and inventory.managed(v))
    family='backpack' if v['kind']=='Backpack' else 'link'
    if family=='backpack' and v.get('transport') in inventory.TUNNEL_CATALOG['Backpack']['activeOnly']:
        family='bpraw'
    if v.get('transport')=='tun':
        family='native' if v.get('ipxProfile') in ('gre','ipip') else 'tun'
        if v['kind']=='Backpack':
            family='bpl3' if v.get('ipxProfile') in ('xdi','sni') else 'bpnet'
    return f'lightnet-{family}@{key}.service'


# Stop the reader on SSH EOF even when the journal has no new messages.
_READER = """
import select, subprocess, sys
p=subprocess.Popen(['/usr/bin/journalctl','--no-pager','--quiet','-f','-n','50',
                    '-o','json','--output-fields=MESSAGE','-u',sys.argv[1]],
                   stdin=subprocess.DEVNULL)
try:
    while p.poll() is None:
        if select.select([sys.stdin],[],[],1)[0]:
            break
finally:
    if p.poll() is None:
        p.terminate()
        p.wait()
"""


def follow(directory,sid,server,token,unit,item):
    def watch(transport,sock):
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(1)
            ssh.task(channel,"logs "+unit,shlex.join(['python3','-I','-c',_READER,unit]))
            buf=b''
            with _lock:
                item['status']='live'
            while time.monotonic()<item['expires']:
                try:
                    chunk=channel.recv(16384)
                except socket.timeout:
                    continue
                if not chunk:
                    raise Failure('logUnavailable')
                *lines,buf=(buf+chunk).split(b'\n')
                if len(buf)>65536:
                    raise Failure('logUnavailable')
                for line in lines:
                    value=entry(line)
                    if value:
                        with _lock:
                            item['rows'].append(value)
    try:
        ssh.tunnel_session(directory,sid,server,{'ssh:'+sid:token},None,False,None,monitor=watch)
    except Exception:
        with _lock:
            item['status']='logUnavailable'
    finally:
        with _lock:
            item['retry']=time.monotonic()+5 if item['status']=='logUnavailable' else 0
            item['running']=False
            if time.monotonic()>=item['expires']:
                item['rows'].clear()


def snapshot(directory,state,tokens,key):
    v=state['tunnels'].get(key)
    check(v)
    unit=unit_name(key,v)
    result={}
    with _lock:
        now=time.monotonic()
        for k,item in list(_streams.items()):
            if not item['running'] and now>=item['expires']:
                del _streams[k]
        for side in ('source','destination'):
            sid=v[side]
            server=state['servers'][sid]
            token=tokens.get('ssh:'+sid)
            if ((not ssh.agent_gateway.native(server) and (not token or not server.get('sshChecked'))) or server.get('sample')
                    or (sid in ('1','2') and 'lab' in state['accounts'])):
                result[side]=dict(status='unverified',rows=[])
                continue
            k=(directory,unit,sid,tuple(ssh.identity(server)),server.get('agentBinding'),ssh.agent_gateway.native(server),hashlib.sha256((token or '').encode()).digest())
            item=_streams.get(k)
            if not item:
                if len(_streams)>=12:
                    result[side]=dict(status='logUnavailable',rows=[])
                    continue
                item=_streams[k]=dict(rows=deque(maxlen=80),running=False,retry=0)
            item['expires']=now+5
            if not item['running'] and now>=item['retry']:
                item['running']=True
                item['status']='pending'
                item['rows'].clear()
                _pool.submit(follow,directory,sid,server,token,unit,item)
            result[side]=dict(status=item['status'],rows=list(item['rows']))
    return result
