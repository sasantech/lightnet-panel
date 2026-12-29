"""Loopback TLS endpoint for isolated Vision checks."""
def serve_tls():
    # The test container has no uplink. Both the TLS site and the
    # transport run on its loopback, with the name set by --add-host.
    import ssl, threading, tempfile, links, socket
    from pathlib import Path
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
