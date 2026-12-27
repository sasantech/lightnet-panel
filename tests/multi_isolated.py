"""Run in the isolated container only. Distinct responses verify routing."""
import os,socket,subprocess,threading,time,tempfile,json
from contextlib import ExitStack
from pathlib import Path
import inventory,links

def respond(sock,port):
    while True:
        try:
            c,_=sock.accept()
        except OSError:
            return
        with c:
            if c.recv(1)==b'?':
                c.sendall(str(port).encode())

def stop(child):
    child.terminate()
    child.wait(timeout=4)

assert len(Path('/proc/net/route').read_text().splitlines())==1
with ExitStack() as servers:
    for port in range(35400,35404):
        sock=servers.enter_context(socket.create_server(('127.0.0.1',port)))
        threading.Thread(target=respond,args=(sock,port),daemon=True).start()
    for kind,family in inventory.TUNNEL_CATALOG.items():
        for direction in family['directions']:
            for mode in inventory.TRIAL_MODES[family['engine']]:
                if mode in ('udp','vision'):
                    continue  # Datagram and external TLS probes have separate checks.
                with ExitStack() as stack:
                    profile=dict(kind=kind,transport=mode,port=35222,direction=direction,
                                 portForward='35300=35400,35301-35303=35401-35403')
                    files=links.credentials(profile,['127.0.0.1']*2)
                    for i in ((0,1) if direction=='reverse' else (1,0)):
                        folder=Path(stack.enter_context(tempfile.TemporaryDirectory()))
                        for k,v in files[i].items():
                            (folder/k).write_text(v.replace('@CRED@',str(folder)+'/').replace('@BIN@','/helpers'))
                        args=['/tmp/link'] if kind=='Lightnet' else ['/tmp/backpack','-c','backpack.toml']
                        proc=subprocess.Popen(args,cwd=folder,env=dict(os.environ,CREDENTIALS_DIRECTORY=str(folder)),
                                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        stack.callback(stop,proc)
                        time.sleep(1.7 if mode in ('native','xhttp') else .45)
                        assert proc.poll() is None
                    for j in (3,1,0,2):
                        with socket.create_connection(('127.0.0.1',35300+j),5) as conn:
                            conn.sendall(b'?')
                            assert conn.makefile('rb').read(5)==str(35400+j).encode()
                    print(kind,direction,mode,'OK',flush=True)
