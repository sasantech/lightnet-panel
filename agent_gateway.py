"""Private rendezvous for enrolled agents and the panel's tunnel and SSH clients.

Only the HTTP side is proxied by nginx. The local side is a Unix socket in
the app's private tmpfs, including for the short-lived tunnel workers.
"""
from contextlib import closing
from http.server import BaseHTTPRequestHandler
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import threading

from adapters import Failure

PROTOCOL='lightnet-ssh'
TUNNELS='lightnet-tunnels'
LOCAL='/tmp/lightnet-agent-client.sock'
PUBLIC='/ipc/lightnet-agent.sock'


class Gateway:
    def __init__(self,connect):
        self.connect=connect
        self.condition=threading.Condition()
        self.idle={}
        self.active={}

    def authorized(self,secret):
        with closing(self.connect()) as db:
            row=db.execute("select sid,binding from agents where secret=?",(secret,)).fetchone()
            if not row:
                return None
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
        sid,binding=row
        host=state['servers'].get(sid,{})
        if host.get('agentPaired') and host.get('agentBinding')==binding and host.get('accessMode')!='ssh':
            return sid,binding,host

    def close(self,sid=None):
        with self.condition:
            for key,entry in list(self.idle.items()):
                if sid is None or sid==key[0]:
                    del self.idle[key]
                    entry['event'].set()
            for sock,key in list(self.active.items()):
                if sid is None or sid==key:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    self.active.pop(sock)
                    sock.close()

class Enrollment(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):
        pass

    def finish_reply(self,status):
        self.send_response(status)
        self.send_header('Content-Length','0')
        self.send_header('Connection','close')
        self.end_headers()

    def quality_reply(self):
        key = self.headers.get('Sec-WebSocket-Key', '')
        try:
            valid = len(base64.b64decode(key, validate=True)) == 16
        except ValueError:
            valid = False
        if (not valid or self.request_version != 'HTTP/1.1'
                or self.headers.get('Upgrade','').lower() != 'websocket'
                or self.headers.get('Sec-WebSocket-Version') != '13'
                or 'upgrade' not in self.headers.get('Connection','').lower().replace(' ','').split(',')):
            return self.finish_reply(400)
        digest = hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
        self.send_response(101)
        self.send_header('Connection','Upgrade')
        self.send_header('Upgrade','websocket')
        self.send_header('Sec-WebSocket-Accept',base64.b64encode(digest).decode())
        self.end_headers()
        self.wfile.write(b'\x81\x02ok\x88\x02\x03\xe8')

    def do_GET(self):
        self.close_connection=True
        if self.path == '/agent/check-wss':
            return self.quality_reply()
        auth=self.headers.get('Authorization','')
        if (self.path!='/agent/ssh' or self.headers.get('Upgrade') not in (PROTOCOL,TUNNELS) or
                not re.fullmatch('Bearer [a-f0-9]{64}',auth)):
            return self.finish_reply(401)
        secret=hashlib.sha256(auth[7:].encode()).hexdigest()
        hub=self.server.hub
        identity=hub.authorized(secret)
        if not identity:
            return self.finish_reply(403)
        sid,binding,host=identity
        port=self.headers.get('Lightnet-Port')
        protocol=self.headers['Upgrade']
        slot=(sid,protocol)
        if protocol==TUNNELS:
            if not native(host):
                return self.finish_reply(409)
        elif (host.get('agentTunnels') and not {'terminal','reboot'}.intersection(host.get('agentPermissions',[]))) or not host.get('agentPermissions') or port!=str(host.get('sshPort',22)) or port!=str(host.get('agentPort')):
            return self.finish_reply(409)
        peer=str(ipaddress.ip_address(self.headers['X-Real-IP']))
        item=dict(event=threading.Event(),binding=binding,secret=secret,peer=peer,port=port,
                  sock=self.connection,ready=threading.Event())
        with hub.condition:
            if slot in hub.idle:
                return self.finish_reply(409)
            hub.idle[slot]=item
            hub.condition.notify_all()
        item['event'].wait(20)
        with hub.condition:
            if hub.idle.get(slot) is item:
                del hub.idle[slot]
            if not item.get('accepted'):
                return self.finish_reply(204)
        self.send_response(101)
        self.send_header('Connection','Upgrade')
        self.send_header('Upgrade',protocol)
        self.end_headers()
        item['ready'].set()
        item['sent'].wait(6)


class Local(socketserver.BaseRequestHandler):
    def handle(self):
        hub=self.server.hub
        self.request.settimeout(4)
        try:
            sid,binding,scope=json.loads(self.request.makefile('rb').readline(1024))
            slot=(sid,TUNNELS if scope=='native' else PROTOCOL)
            with hub.condition:
                if not hub.condition.wait_for(lambda:slot in hub.idle,timeout=2):
                    return
                item=hub.idle[slot]
                if item['binding']!=binding:
                    return
            identity=hub.authorized(item['secret'])
            if not identity or identity[:2]!=(sid,binding):
                return
            host=identity[2]
            grants=host.get('agentPermissions',[])
            if scope=='native':
                if not native(host):
                    return
            elif not grants or (scope!='verify' and scope not in grants) or item['port']!=str(host['sshPort']):
                return
            with hub.condition:
                if hub.idle.get(slot) is not item:
                    return
                if sum(key==sid for key in hub.active.values())>=16:
                    return
                # Track the pending handoff too, so a concurrent revocation
                # closes it even while nginx is completing the upgrade.
                guard=item['sock'].dup()
                hub.active[guard]=sid
                del hub.idle[slot]
                item.update(accepted=True,sent=threading.Event())
                item['event'].set()
            try:
                try:
                    if not item['ready'].wait(3) or hub.authorized(item['secret'])!=identity:
                        return
                    with hub.condition:
                        if guard not in hub.active:
                            return
                        socket.send_fds(self.request,[item['peer'].encode()],[guard.fileno()])
                finally:
                    item['sent'].set()
                # Worker exit also releases the private control connection.
                self.request.settimeout(None)
                self.request.recv(1)
            finally:
                with hub.condition:
                    if hub.active.pop(guard,None):
                        try:
                            guard.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                        guard.close()
        except (OSError,ValueError,TypeError):
            return


class Listener(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    # The descriptor has been transferred to Paramiko. Closing a duplicate
    # is safe, shutdown() here would also tear down the authenticated session.
    def shutdown_request(self,request):
        request.close()


def start(connect):
    hub=Gateway(connect)
    for path,handler in [(LOCAL,Local),(PUBLIC,Enrollment)]:
        Path(path).unlink(missing_ok=True)
        server=Listener(path,handler)
        os.chmod(path,0o600)
        server.hub=hub
        threading.Thread(target=server.serve_forever,daemon=True).start()
    return hub


class AgentSocket(socket.socket):
    def __init__(self,fd,control,peer,port):
        super().__init__(fileno=fd)
        self.control=control
        self.peer=(peer,port)

    def getpeername(self):
        # Trusted ingress address set by nginx, never a self-reported address.
        return self.peer

    def close(self):
        super().close()
        self.control.close()


def acquire(sid,host,scope):
    control=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        control.settimeout(6)
        control.connect(LOCAL)
        control.sendall(json.dumps([sid,host['agentBinding'],scope]).encode()+b'\n')
        address,fds,_,_=socket.recv_fds(control,80,1)
        if not fds:
            raise OSError()
        sock=AgentSocket(fds[0],control,address.decode(),host.get('sshPort',22))
        sock.settimeout(6)
        return sock
    except OSError:
        control.close()
        raise Failure('agentOffline') from None

def native(host):
    return bool(host.get('agentPaired') and host.get('agentBinding') and host.get('agentTunnels')
                and host.get('accessMode')!='ssh' and 'tunnels' in host.get('agentPermissions',[]))
