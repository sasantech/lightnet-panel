"""Linux-only outbound SSH connector. No TCP listener or access to panel data."""
import json
import os
import socket
import socketserver
from pathlib import Path

from adapters import Failure
from server_access import target

PATH = "/ipc/connect.sock"


class Connector(socketserver.BaseRequestHandler):
    def handle(self):
        client = self.request
        client.settimeout(4)
        try:
            server = json.loads(client.recv(2048))
            port = server["sshPort"]
            if type(port) is not int or not 1 <= port <= 65535:
                return
            family, addr = target(server)
            with socket.socket(family, socket.SOCK_STREAM) as peer:
                limit=12 if server.get('slow') is True else 6
                peer.settimeout(limit)
                try:
                    peer.connect(addr)
                except (ConnectionRefusedError,TimeoutError):
                    client.send(b"offline")
                    return
                # Do not release a socket to the app until SSH identification.
                peer.setblocking(True)
                import struct
                peer.setsockopt(socket.SOL_SOCKET,socket.SO_RCVTIMEO,struct.pack("ll",limit,0))
                banner = peer.recv(8,socket.MSG_PEEK | socket.MSG_WAITALL)
                if banner == b"SSH-2.0-":
                    peer.setsockopt(socket.SOL_SOCKET,socket.SO_RCVTIMEO,struct.pack("ll",0,0))
                    socket.send_fds(client,[b"ok"],[peer.fileno()])
        except Failure:
            client.send(b"denied")
        except (OSError,ValueError,TypeError,KeyError):
            return


if __name__ == "__main__":
    os.umask(0o077)
    Path(PATH).unlink(missing_ok=True)
    with socketserver.ThreadingUnixStreamServer(PATH,Connector) as service:
        service.serve_forever()
