"""Integration check for the supplied executables. Run only via bench_isolated.sh."""
from pathlib import Path
import glob
import json
import shlex
import socket
import subprocess

import path_test as probe

# Kernel GRE/IPIP modules can add inactive devices in a fresh namespace.
for _,name in socket.if_nameindex():
    if name!='lo' and (name not in {'gre0','tunl0','gretap0','erspan0'} or
                       int(Path('/sys/class/net',name,'flags').read_text(),16)&1):
        raise RuntimeError('Requires isolated loopback')
if len(Path('/proc/net/route').read_text().splitlines())!=1:
    raise RuntimeError('Unexpected route')


class Channel:
    def settimeout(self, seconds):
        self.timeout = seconds

    def exec_command(self, cmd):
        self.proc = subprocess.Popen(shlex.split(cmd),stdout=subprocess.PIPE,stdin=subprocess.PIPE)

    def makefile(self, mode):
        return self.proc.stdout

    def sendall(self, data):
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def shutdown_write(self):
        self.proc.stdin.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.shutdown_write()
        self.proc.wait(timeout=self.timeout)


class Local:
    def open_session(self, timeout):
        return Channel()


engine = 'lightnet-link' if Path('/opt/lightnet/bin/lightnet-link').exists() else 'backpack'
directions=next(f['directions'] for f in probe.TUNNEL_CATALOG.values() if f['engine']==engine)
for i,(mode,direction) in enumerate((m,d) for m in probe.MODES[engine] for d in directions):
    if mode=='vision' and not globals().get('tls_ready'):
        # The test container has no uplink. Both the TLS site and the
        # transport run on its loopback, with the name set by --add-host.
        import ssl, threading, tempfile, links
        assert socket.gethostbyname('lightnet.invalid')=='127.0.0.1'
        def serve(listener,ctx):
            while True:
                conn,_=listener.accept()
                with conn:
                    conn.settimeout(1)
                    try:
                        with ctx.wrap_socket(conn,server_side=True) as tls:
                            tls.sendall(bytes.fromhex('000000040000000000'))  # HTTP/2 SETTINGS
                            tls.recv(200)
                    except OSError:
                        pass
        with tempfile.TemporaryDirectory() as folder:
            for filename,content in links.certificates(['127.0.0.1']*2,0,True)[0].items():
                (Path(folder)/filename).write_text(content)
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(Path(folder)/'host.crt',Path(folder)/'host.key')
            ctx.set_alpn_protocols(['h2'])
        listener=socket.create_server(('127.0.0.1',443))
        threading.Thread(target=serve,args=(listener,ctx),daemon=True).start()
    port = 31000+i
    with probe.ExitStack() as stack:
        receiver = stack.enter_context(probe.start(Local(),probe.scripts(mode)[0],port+100,'a'*48,'temporary'))
        assert probe.line(receiver)==b'ready'
        probe.temporary(stack,Local(),Local(),'127.0.0.1',port,engine,mode,port+100,direction=direction,domain='lightnet.invalid')
        with probe.start(Local(),probe.scripts(mode)[1],port,'a'*48,'temporary') as client:
            assert json.loads(probe.line(client))[1]>0
    assert not glob.glob('/tmp/lightnet-*')
    for x in (46123,port,port+100):
        with socket.create_server(('127.0.0.1',x)):
            pass
    if mode in probe.UDP_MODES:
        with socket.socket(type=socket.SOCK_DGRAM) as udp:
            udp.bind(('127.0.0.1',46123))
    print(mode,direction,'OK',flush=True)

try:
    with probe.ExitStack() as stack:
        probe.temporary(stack,Local(),Local(),'127.0.0.1',32333,engine,'tcp',32334)
        raise InterruptedError()
except InterruptedError:
    pass
assert not glob.glob('/tmp/lightnet-*')
with socket.create_server(('127.0.0.1',46123)) as busy:
    try:
        with probe.ExitStack() as stack:
            probe.temporary(stack,Local(),Local(),'127.0.0.1',32333,engine,'tcp',32334)
    except probe.Failure:
        pass
    assert busy.fileno()>=0 and not glob.glob('/tmp/lightnet-*')
print('Cancellation and occupied port OK')
