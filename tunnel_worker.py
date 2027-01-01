"""One disposable SSH client per control operation. No secrets in argv."""
from contextvars import ContextVar
from pathlib import Path
import json
import marshal
import socket
import subprocess
import sys
import time
import threading

from adapters import Failure

deadline = ContextVar('ssh_deadline', default=None)
OPERATION_LIMIT = 80
LIMITS = dict(download=90, check=25, install=60, status=20, stop=25, start=30, cleanup=25)


def execute(command, payload, seconds):
    if seconds <= 0:
        raise Failure('operationTimeout')
    try:
        # run() kills and reaps the client even during DNS, handshake or sendall.
        reply = subprocess.run(command, input=payload, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=seconds, check=True)
        result = json.loads(reply.stdout)
    except subprocess.TimeoutExpired:
        raise Failure('operationTimeout') from None
    except (OSError, ValueError, subprocess.CalledProcessError):
        raise Failure('sshFailed') from None
    if 'error' in result:
        raise Failure(result['error'])
    return result['data']


def stream_install(command,payload,seconds):
    # Keep SSH credentials on stdin. The deadline covers blocked reads and writes.
    with subprocess.Popen(command+['progress'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as child:
        timer=threading.Timer(seconds,child.kill)
        timer.start()
        try:
            with child.stdin:
                child.stdin.write(payload)
            for line in child.stdout:
                event=json.loads(line)
                if 'stage' in event:
                    yield event
                elif 'error' in event:
                    raise Failure(event['error'])
                elif event.get('data',{}).get('status') in ('installed','current'):
                    yield event
                    return
            raise Failure('operationTimeout' if child.wait()==-9 else 'installFailed')
        finally:
            timer.cancel()
            if child.poll() is None:
                child.kill()


def invoke(name, stage, directory, data, tokens, sid, *args,stream=False):
    end = min(deadline.get() or float('inf'), time.monotonic()+LIMITS[stage])
    key = 'ssh:'+sid
    # Marshal only local Python arguments, including binary engine files, over
    # a private pipe. Never deserialize SSH replies with marshal.
    payload = marshal.dumps((name, str(directory), data, {key:tokens[key]} if key in tokens else {}, args))
    runner=stream_install if stream and name=='install' else execute
    return runner([sys.executable,'-B',str(Path(__file__).resolve())], payload, end-time.monotonic())


# Each operation owns its own authenticated clients. No sharing across requests.
sessions = ContextVar('operation_clients', default=None)
EDIT_LIMIT = 150
CUTOVER_RESERVE = 45


class Client:
    def __init__(self):
        self.sock, child = socket.socketpair()
        with child:
            self.proc = subprocess.Popen(
                [sys.executable, '-B', str(Path(__file__).resolve()), 'session'],
                stdin=child, stdout=child, stderr=subprocess.DEVNULL)

    def close(self):
        self.sock.close()
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()

    def exchange(self, request, end):
        def limit():
            left = end-time.monotonic()
            if left <= 0:
                raise TimeoutError
            self.sock.settimeout(left)
        try:
            payload = marshal.dumps(request)
            limit()
            self.sock.sendall(payload)
            line = bytearray()
            while not line.endswith(b'\n'):
                limit()
                chunk = self.sock.recv(512)
                if not chunk or len(line)>1024:
                    raise Failure('sshFailed')
                line.extend(chunk)
            result = json.loads(line)
        except TimeoutError:
            raise Failure('operationTimeout') from None
        except (OSError, ValueError):
            raise Failure('sshFailed') from None
        if 'error' in result:
            raise Failure(result['error'])
        return result['data']


def session_call(directory, host, tokens, sid, action, key, files, seconds):
    pool = sessions.get()
    end = min(deadline.get(), time.monotonic()+seconds)
    if end <= time.monotonic():
        raise Failure('operationTimeout')
    if sid not in pool:
        pool[sid] = Client()
        token = 'ssh:'+sid
        init = (str(directory), host, {token:tokens[token]} if token in tokens else {}, sid, key, seconds>LIMITS[action])
    else:
        init = None
    try:
        return pool[sid].exchange((init, action, files), end)
    except Exception:
        pool.pop(sid).close()
        raise


def serve_session():
    import links
    stream = sys.stdin.buffer
    init, first, payload = marshal.load(stream)
    directory, host, tokens, sid, key, slow = init

    def serve(transport, sock):
        transport.set_keepalive(8)
        action, files = first, payload
        while True:
            result = links.control(transport, sock, host, action, key, files)
            print(json.dumps(dict(data=result)), flush=True)
            del files
            _, action, files = marshal.load(stream)
    try:
        links.ssh.open_session(directory, sid, host, tokens, None, False, None, monitor=serve, slow=slow)
    except Failure as exc:
        print(json.dumps(dict(error='operationTimeout' if isinstance(exc.__context__, TimeoutError) else str(exc))), flush=True)


if __name__ == '__main__':
    if sys.argv[1:] == ['session']:
        serve_session()
        sys.exit(0)
    import links
    import tunnel_recovery
    methods = dict(remote=links._remote, cleanup=links._cleanup_host,
                   install=links._install_engine, inspect=links._engine_status,
                   remove=links._remove_engine, recovery=tunnel_recovery._start_side)
    name, directory, data, tokens, args = marshal.load(sys.stdin.buffer)
    try:
        options={}
        if name=='install' and sys.argv[1:]==['progress']:
            def report(stage,count=0,total=0):
                print(json.dumps(dict(stage=stage,count=count,total=total)),flush=True)
            options['report']=report
        result = dict(data=methods[name](directory, data, tokens, *args,**options))
    except Failure as exc:
        # open_session normalizes socket exceptions to sshFailed/offline.
        result = dict(error='operationTimeout' if isinstance(exc.__context__, TimeoutError) else str(exc))
    except TimeoutError:
        result = dict(error='operationTimeout')
    print(json.dumps(result))
