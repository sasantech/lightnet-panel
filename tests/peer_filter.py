"""Only run in a new network namespace with loopback up."""
import socket
import subprocess
from pathlib import Path
from bench_worker import peer_only,BenchError

if {name for _,name in socket.if_nameindex()}!={'lo'}:
    raise RuntimeError('Isolated network required')


def rules():
    return subprocess.check_output(['iptables','-S','INPUT'])


for proto,port in [('tcp',46123),('udp',47659)]:
    baseline=rules()
    kind=socket.SOCK_STREAM if proto=='tcp' else socket.SOCK_DGRAM
    addr=('127.0.0.1',port)
    try:
        with peer_only(addr[0],'127.0.0.2',port,proto):
            with socket.socket(type=kind) as listener:
                if proto=='tcp':
                    listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                listener.bind(addr)
                listener.settimeout(.4)
                if proto=='tcp':
                    listener.listen()
                for ip in ['127.0.0.3','127.0.0.2']:
                    with socket.socket(type=kind) as client:
                        client.bind((ip,0))
                        client.settimeout(.4)
                        try:
                            client.connect(addr)
                            client.send(b'test')
                            if proto=='tcp':
                                with listener.accept()[0] as connection:
                                    data=connection.recv(4)
                            else:
                                data=listener.recv(4)
                            assert ip=='127.0.0.2' and data==b'test'
                        except socket.timeout:
                            assert ip=='127.0.0.3'
                raise InterruptedError()
    except InterruptedError:
        pass
    assert rules()==baseline
    with socket.socket(type=kind) as busy:
        if proto=='tcp':
            busy.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        busy.bind(addr)
        if proto=='tcp':
            busy.listen()
        try:
            with peer_only(addr[0],'127.0.0.2',port,proto):
                raise AssertionError()
        except BenchError as e:
            assert str(e)=='portBusy'
    assert rules()==baseline
    print(proto,port,'peer allowed, other denied, cleanup and busy OK')
