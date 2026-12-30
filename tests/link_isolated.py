"""Two real service processes, isolated loopback network, no remote access."""
import concurrent.futures
import ssl
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import links
from inventory import LIGHTNET_MODES

# Loaded Linux tunnel drivers add dormant fallback devices to every namespace.
for _,name in socket.if_nameindex():
    if name!='lo':
        assert name in {'gre0','tunl0','gretap0','erspan0'}
        assert not int(Path('/sys/class/net',name,'flags').read_text(),16)&1
assert len(Path('/proc/net/route').read_text().splitlines())==1

class Echo(socketserver.BaseRequestHandler):
    def handle(self):
        while data:=self.request.recv(65536):
            self.request.sendall(data)

def exchange(i):
    payload=os.urandom(200000+i)
    with socket.create_connection(('127.0.0.1',32312),4) as c:
        c.sendall(payload)
        c.shutdown(socket.SHUT_WR)
        assert c.makefile('rb').read()==payload

def run(folder):
    proc=subprocess.Popen(['/tmp/link'],env=dict(os.environ,CREDENTIALS_DIRECTORY=str(folder)))
    time.sleep(.15)
    assert proc.poll() is None
    return proc

def stop(proc):
    proc.terminate()
    proc.wait(timeout=3)

with socketserver.ThreadingTCPServer(('127.0.0.1',32313),Echo) as echo:
    threading.Thread(target=echo.serve_forever,daemon=True).start()
    for mode,direction,preset in ((m,d,p) for m in LIGHTNET_MODES for d in ('direct','reverse') for p in ('balance','turbo','aggressive','auto')):
        with tempfile.TemporaryDirectory() as root:
            profile=dict(performance=preset,direction=direction,port=32311,forward=32312,target=32313,transport=mode)
            pair=links.credentials(profile,['127.0.0.1','127.0.0.2'] if direction=='direct' else ['127.0.0.2','127.0.0.1'])
            paths=[Path(root)/k for k in ('src','dst')]
            for path,files in zip(paths,pair):
                path.mkdir()
                for key,value in files.items():
                    (path/key).write_text(value)
            if direction=='direct':
                dst=run(paths[1])
                src=run(paths[0])
            else:
                src=run(paths[0])
                dst=run(paths[1])
            try:
                tls=ssl.create_default_context(cadata=pair[0]['ca.crt'])
                for source in (() if mode=='quic' else ('127.0.0.1','127.0.0.3')):
                    if source.endswith('.3'):
                        client=paths[int(direction=='reverse')]
                        tls.load_cert_chain(client/'host.crt',client/'host.key')
                    try:
                        with socket.create_connection(('127.0.0.2',32311),2,source_address=(source,0)) as plain:
                            with tls.wrap_socket(plain,server_hostname='127.0.0.2') as outsider:
                                outsider.sendall(b'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n')
                                assert not outsider.recv(1)
                    except (ssl.SSLError,ConnectionResetError,BrokenPipeError):
                        pass
                with concurrent.futures.ThreadPoolExecutor(4) as pool:
                    list(pool.map(exchange,range(8)))
                stop(dst)
                dst=run(paths[1])
                time.sleep(.25)
                exchange(1)
            finally:
                stop(src)
                stop(dst)
            print(mode,direction,preset,'concurrency, EOF, reconnect OK',flush=True)
    echo.shutdown()
