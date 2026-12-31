"""Private host helper. The web container can only check or apply the fixed main release."""
import json
import os
from pathlib import Path
import re
import socketserver
import subprocess
import threading
import tempfile
import signal
import time
import urllib.request

SOCKET = Path('/run/lightnet-updater/control.sock')
REPO = 'https://github.com/sasantech/lightnet-panel.git'
lock = threading.Lock()
state = dict(status='idle', latest='', commit='', checked=0)


def release():
    head = subprocess.check_output(['git', '-c', 'credential.helper=', 'ls-remote', REPO, 'refs/heads/main'],
                                   timeout=12, text=True).split()[0]
    if not re.fullmatch('[0-9a-f]{40}', head):
        raise ValueError('invalid revision')
    url = f'https://raw.githubusercontent.com/sasantech/lightnet-panel/{head}/version.py'
    with urllib.request.urlopen(url, timeout=10) as response:
        match = re.fullmatch(r'VERSION = "([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})"', response.read(128).decode().strip())
    if not match:
        raise ValueError('invalid release')
    return head, match[1]


def release_notes(version):
    tag = 'v' + version
    url = 'https://api.github.com/repos/sasantech/lightnet-panel/releases/tags/' + tag
    try:
        with urllib.request.urlopen(url, timeout=8) as response:
            data = json.loads(response.read(256 * 1024))
        if (isinstance(data, dict) and data.get('tag_name') == tag
                and not data.get('draft') and not data.get('prerelease')
                and isinstance(data.get('body'), str)):
            return data['body'].strip()[:3000]
    except (OSError, ValueError):
        pass
    return ''


STEPS = ('check', 'backup', 'source', 'engines', 'download', 'verify', 'install', 'restart', 'health')


def record(line):
    """Only protocol events enter the browser, never shell output or URLs."""
    event = line.strip()
    now = int(time.time())
    with lock:
        run = state['run']
        if event in STEPS:
            run['step'] = event
        elif event in ('rollback', 'restored', 'rollbackFailed'):
            run['rollback'] = event
        elif re.fullmatch(r'bytes [0-9]{1,14} [0-9]{1,14} [0-9]{1,14}', event):
            size, total, speed = map(int, event.split()[1:])
            run.update(size=size, total=total, speed=speed)
            return
        else:
            return
        run['events'].append([now, event])


def install(commit):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'events'
        with path.open('w+', encoding='ascii') as events:
            proc = subprocess.Popen(['bash', 'setup', '--web-update', commit],
                stdin=subprocess.DEVNULL, start_new_session=True,
                env=dict(os.environ, LIGHTNET_PROGRESS=str(path)))
            deadline = time.monotonic()+1800
            try:
                while True:
                    finished = proc.poll() is not None
                    for line in events:
                        record(line)
                    if finished:
                        if proc.returncode:
                            raise subprocess.CalledProcessError(proc.returncode, 'setup')
                        return
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    time.sleep(.25)
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()


def finish(status):
    with lock:
        state['status'] = status
        run = state['run']
        run.update(result=status, ended=int(time.time()))
        run['events'].append([run['ended'], status])


def worker(command, commit):
    try:
        if command == 'check':
            head, version = release()
            notes = release_notes(version)
            with lock:
                state.update(status='ready', latest=version, notes=notes, commit=head, checked=int(time.time()))
        else:
            install(commit)
            finish('done')
    except Exception as error:
        print(command, type(error).__name__, flush=True)
        if command == 'check':
            with lock:
                state.update(status='checkFailed')
        else:
            finish('failed')


def snapshot():
    data = state.copy()
    if 'run' in data:
        run = data['run'] = dict(state['run'], events=list(state['run']['events']), steps=STEPS)
        run['elapsed'] = max(0, run.get('ended', int(time.time()))-run['started'])
    return data


def request(command, expected=None):
    with lock:
        if state['status'] in ('checking','updating'):
            return snapshot()
        if command == 'apply':
            if expected!=state['commit'] or state['status'] != 'ready' or time.time()-state['checked'] > 600:
                return dict(status='expired')
            now = int(time.time())
            state.update(status='updating', run=dict(started=now, target=state['latest'],
                         step='check', result='updating', events=[[now, 'check']]))
        elif command == 'check':
            state.update(status='checking', latest='', commit='', notes='')
        else:
            return snapshot()
        threading.Thread(target=worker, args=(command,state['commit']), daemon=True).start()
        return snapshot()


class Handler(socketserver.StreamRequestHandler):
    timeout=3

    def handle(self):
        line=self.rfile.readline(64)
        if not re.fullmatch(rb'(?:check|status|apply [0-9a-f]{40})\n',line):
            return
        self.wfile.write(json.dumps(request(*line.decode().split())).encode()+b'\n')


if __name__ == '__main__':
    SOCKET.unlink(missing_ok=True)
    with socketserver.UnixStreamServer(str(SOCKET), Handler) as server:
        os.chown(SOCKET,10001,-1)
        os.chmod(SOCKET,0o600)
        server.serve_forever()
