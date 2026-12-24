"""Private host helper. The web container can only check or apply the fixed main release."""
import json
import os
from pathlib import Path
import re
import socketserver
import subprocess
import threading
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


def worker(command, commit):
    try:
        if command == 'check':
            head, version = release()
            notes = release_notes(version)
            with lock:
                state.update(status='ready', latest=version, notes=notes, commit=head, checked=int(time.time()))
        else:
            subprocess.run(['bash', 'setup', '--web-update', commit], check=True,
                           stdin=subprocess.DEVNULL, timeout=1800)
            with lock:
                state.update(status='done')
    except Exception as error:
        print(command, type(error).__name__, flush=True)
        with lock:
            state.update(status='checkFailed' if command == 'check' else 'failed')


def request(command, expected=None):
    with lock:
        if state['status'] in ('checking','updating'):
            return state.copy()
        if command == 'apply':
            if expected!=state['commit'] or state['status'] != 'ready' or time.time()-state['checked'] > 600:
                return dict(status='expired')
            state['status']='updating'
        elif command == 'check':
            state.update(status='checking', latest='', commit='', notes='')
        else:
            return state.copy()
        threading.Thread(target=worker, args=(command,state['commit']), daemon=True).start()
        return state.copy()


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
