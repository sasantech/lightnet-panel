"""SSH access for inventory records. One Gunicorn worker owns the live PTYs."""
import base64
import hashlib
import ipaddress
import json
import os
import secrets
import socket
import threading
import time

import agent_gateway
import maxminddb
import paramiko
from adapters import Failure, check
from inventory import vault


def locate(ip):
    try:
        with maxminddb.open_database("/opt/vendor/dbip-country.mmdb") as reader:
            return (reader.get(ip) or {}).get("country_code", "")
    except (OSError,ValueError):
        return ""


def target(server):
    for family, _, _, _, addr in socket.getaddrinfo(server["address"],server["sshPort"],type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(addr[0])
        if ip.is_global and not ip.is_multicast and not ip.is_reserved and not getattr(ip,"ipv4_mapped",None):
            return family, addr
    raise Failure("publicOnly")


def identity(server):
    return [server.get(k) for k in ("address","sshPort","sshUser")]


def save_access(directory, sid, old, item, data, tokens):
    user = data.get("sshUser",old.get("sshUser","")).strip()
    port = data.get("sshPort",old.get("sshPort",22))
    if type(port) is not int or not 1 <= port <= 65535:
        raise Failure("sshPort")
    password = data.get("sshPassword","")
    item.update(sshUser=user,sshPort=port)
    changed = identity(old)!=identity(item)
    key = "ssh:"+sid
    if data.get("forget"):
        tokens.pop(key,None)
        item.update(sshUser="",sshCountry="",sshChecked=None)
        disconnect(sid=sid)
        return
    if password:
        if not user or len(user)>128 or len(password)>2048:
            raise Failure("sshUser")
        payload = dict(identity=identity(item), password=password)
        if not changed and key in tokens:
            payload["pin"] = read_access(directory,sid,item,tokens).get("pin")
        tokens[key] = vault(directory).encrypt(json.dumps(payload).encode()).decode()
    elif changed and key in tokens:
        raise Failure("reenter")
    elif user and key not in tokens:
        raise Failure("reenter")
    if changed or password:
        item.update(sshCountry="",sshChecked=None)
        disconnect(sid=sid)


def read_access(directory,sid,server,tokens):
    key = "ssh:"+sid
    if key not in tokens:
        raise Failure("reenter")
    details = json.loads(vault(directory).decrypt(tokens[key].encode()))
    if details["identity"] != identity(server):
        raise Failure("reenter")
    return details


_sessions = {}
_lock = threading.RLock()


def disconnect(owner=None,sid=None,expired=False):
    with _lock:
        for ticket,(who,key,channel,last) in list(_sessions.items()):
            if owner and owner!=who or sid and sid!=key:
                continue
            if expired and time.monotonic()-last<90:
                continue
            del _sessions[ticket]
            channel.transport.close()


def reap():
    while True:
        time.sleep(20)
        disconnect(expired=True)


def connection(sid,server,scope,slow=False):
    mode=server.get('accessMode','auto' if server.get('agentBinding') else 'ssh')
    grants=server.get('agentPermissions',[])
    if mode!='ssh':
        if not grants or (scope!='verify' and scope not in grants):
            if mode=='agent':
                raise Failure('agentDenied')
        elif server.get('agentPaired') and server.get('agentBinding'):
            try:
                return agent_gateway.acquire(sid,server,scope)
            except Failure as exc:
                if mode!='auto' or str(exc)!='agentOffline' or not server.get('sshChecked'):
                    raise
        elif mode=='agent':
            raise Failure('agentOffline')
    # Never retry authentication errors, changed keys, or a dispatched command.
    return direct(server,slow)


def direct(server,slow):
    connector = os.getenv("LIGHTNET_SSH_SOCKET")
    if connector:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
            client.settimeout(28 if slow else 16)
            client.connect(connector)
            endpoint={k:server[k] for k in ("address","sshPort")}
            if slow:
                endpoint['slow']=True
            client.sendall(json.dumps(endpoint).encode())
            reply, fds, _, _ = socket.recv_fds(client,16,1)
            if reply == b"offline":
                raise Failure("offline")
            if not fds:
                raise Failure("publicOnly" if reply == b"denied" else "sshFailed")
            sock = socket.socket(fileno=fds[0])
    else:
        family,addr = target(server)
        sock = socket.socket(family,socket.SOCK_STREAM)
        sock.settimeout(12 if slow else 6)
        try:
            sock.connect(addr)
        except (ConnectionRefusedError,TimeoutError):
            sock.close()
            raise Failure("offline") from None
        except OSError:
            sock.close()
            raise
    return sock


def open_session(directory,sid,server,tokens,owner,terminal,confirm,monitor=None,workspace=None,*,slow=False):
    access = read_access(directory,sid,server,tokens)
    if monitor and not access.get("pin"):
        raise Failure("unverified")
    transport = sock = None
    keep = False
    try:
        scope='terminal' if terminal else 'reboot' if monitor is reboot else 'tunnels' if monitor else 'verify'
        sock=connection(sid,server,scope,slow)
        addr=sock.getpeername()
        route='agent' if isinstance(sock,agent_gateway.AgentSocket) else 'ssh'
        transport = paramiko.Transport(sock)
        if route=="agent":
            transport.set_keepalive(15)
        transport.auth_timeout = 16 if slow else 8
        transport.start_client(timeout=transport.auth_timeout)
        key = transport.get_remote_server_key()
        digest = base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        pin = "SHA256:"+digest
        if access.get("pin") and access["pin"]!=pin:
            raise Failure("keyChanged")
        if not access.get("pin"):
            preview = dict(id=sid,host=server["address"],ip=addr[0],port=addr[1],
                           username=server["sshUser"],fingerprint=pin,route=route)
            if not confirm(preview):
                return preview
        transport.auth_password(server["sshUser"],access["password"],fallback=False)
        if not transport.is_authenticated():
            raise Failure("sshAuth")
        if monitor:
            return monitor(transport,sock)
        access["pin"]=pin
        tokens["ssh:"+sid]=vault(directory).encrypt(json.dumps(access).encode()).decode()
        country=locate(addr[0])
        server.update(sshCountry=country,sshChecked=int(time.time()))
        if not terminal:
            return dict(country=country,route=route)
        check(workspace is None or isinstance(workspace,str) and len(workspace)==36)
        channel=transport.open_session(timeout=6)
        channel.panel_route=route
        channel.panel_workspace=workspace
        channel.panel_output=bytearray()
        channel.get_pty(term="xterm-256color")
        channel.invoke_shell()
        channel.settimeout(3)
        ticket=secrets.token_urlsafe(32)
        with _lock:
            disconnect(owner=owner,sid=sid)
            if len(_sessions)>=8:
                raise Failure("busySSH")
            if not getattr(reap,"started",False):
                threading.Thread(target=reap,daemon=True).start()
                reap.started=True
            _sessions[ticket]=(owner,sid,channel,time.monotonic())
            keep=True
        return dict(ticket=ticket,country=country,route=route)
    except paramiko.AuthenticationException:
        raise Failure("sshAuth") from None
    except (paramiko.SSHException,OSError,EOFError):
        raise Failure("sshFailed") from None
    finally:
        if not keep:
            if transport:
                transport.close()
            elif sock:
                sock.close()


def exchange(owner,data):
    if "resume" in data:
        workspace=data["resume"]
        check(isinstance(workspace,str) and len(workspace)==36)
        with _lock:
            disconnect(expired=True)
            return dict(tabs=[dict(ticket=ticket,id=sid,route=channel.panel_route,output=base64.b64encode(channel.panel_output).decode())
                              for ticket,(who,sid,channel,_) in _sessions.items()
                              if who==owner and channel.panel_workspace==workspace and not channel.closed])
    ticket=data["ticket"]
    with _lock:
        row=_sessions.get(ticket)
        if not row or row[0]!=owner:
            raise Failure("closed")
        _,sid,channel,last=row
        if data.get("close") or time.monotonic()-last>90:
            disconnect(owner,sid)
            return {"closed":True}
        _sessions[ticket]=(owner,sid,channel,time.monotonic())
    try:
        if data.get("cols"):
            check(1<=data["cols"]<=500 and 1<=data["rows"]<=200)
            channel.resize_pty(data["cols"],data["rows"])
        if data.get("input"):
            check(len(data["input"])<=32768)
            channel.sendall(data["input"].encode())
        output=channel.recv(65536) if channel.recv_ready() else b""
        with _lock:
            if data.get("clear"):
                channel.panel_output.clear()
            if output:
                channel.panel_output.extend(output)
                del channel.panel_output[:-131072]
        return dict(output=base64.b64encode(output).decode(),closed=channel.closed and not channel.recv_ready())
    except (OSError,EOFError,paramiko.SSHException):
        disconnect(owner,sid)
        raise Failure("closed") from None


def reboot(transport, sock):
    """Report only an acknowledged systemd request, never assume a disconnect means success."""
    command = ('if [ "$(id -u)" = 0 ]; then systemctl --no-block reboot; '
               'else sudo -n systemctl --no-block reboot; fi && echo accepted || echo rejected')
    try:
        with transport.open_session(timeout=5) as channel:
            channel.settimeout(8)
            channel.exec_command(command)
            reply = channel.makefile("rb").readline(32).strip()
    except (OSError, EOFError, paramiko.SSHException):
        raise Failure("rebootUnknown") from None
    if reply == b"rejected":
        raise Failure("rebootDenied")
    if reply != b"accepted":
        raise Failure("rebootUnknown")
    return {"accepted": True}


def tunnel_ready(server):
    return agent_gateway.native(server) or bool(server.get('sshChecked'))


class TunnelSession:
    """One typed operation per authenticated Agent stream, no exec or PTY."""
    def __init__(self,sock):
        self.socket=sock

    def open_session(self,timeout):
        self.socket.settimeout(timeout)
        return self.socket

    def close(self):
        self.socket.close()


def task(channel,operation,ssh_command):
    if isinstance(channel,agent_gateway.AgentSocket):
        channel.sendall(operation.encode('ascii')+b'\n')
    else:
        channel.exec_command(ssh_command)


def tunnel_session(directory,sid,server,tokens,owner,terminal,confirm,monitor):
    if agent_gateway.native(server):
        try:
            sock=agent_gateway.acquire(sid,server,'native')
        except Failure as exc:
            if (server.get('accessMode')!='auto' or str(exc)!='agentOffline'
                    or not server.get('sshChecked') or not tokens.get('ssh:'+sid)):
                raise
            server=dict(server,accessMode='ssh')
        else:
            with sock:
                if sock.getpeername()[0]!=server['address']:
                    raise Failure('linkIP')
                try:
                    return monitor(TunnelSession(sock),sock)
                except OSError as exc:
                    raise Failure('agentOffline') from exc
    return open_session(directory,sid,server,tokens,owner,terminal,confirm,monitor=monitor)
