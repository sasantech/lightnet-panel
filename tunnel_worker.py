"""One disposable SSH client per control operation. No secrets in argv."""
from contextvars import ContextVar
from pathlib import Path
import json
import marshal
import subprocess
import sys
import time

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


def invoke(name, stage, directory, data, tokens, sid, *args):
    end = min(deadline.get() or float('inf'), time.monotonic()+LIMITS[stage])
    key = 'ssh:'+sid
    # Marshal only local Python arguments, including binary engine files, over
    # a private pipe. Never deserialize SSH replies with marshal.
    payload = marshal.dumps((name, str(directory), data, {key:tokens[key]} if key in tokens else {}, args))
    return execute([sys.executable,'-B',str(Path(__file__).resolve())], payload, end-time.monotonic())


if __name__ == '__main__':
    import links
    import tunnel_recovery
    methods = dict(remote=links._remote, cleanup=links._cleanup_host,
                   install=links._install_engine, inspect=links._engine_status,
                   remove=links._remove_engine, recovery=tunnel_recovery._start_side)
    name, directory, data, tokens, args = marshal.load(sys.stdin.buffer)
    try:
        result = dict(data=methods[name](directory, data, tokens, *args))
    except Failure as exc:
        # open_session normalizes socket exceptions to sshFailed/offline.
        result = dict(error='operationTimeout' if isinstance(exc.__context__, TimeoutError) else str(exc))
    except TimeoutError:
        result = dict(error='operationTimeout')
    print(json.dumps(result))
