"""Client for the maintenance backup socket."""
import json
import socket
from adapters import Failure

SOCKET='/updater/backups.sock'


def fetch(action, data):
    request={'action':'read' if action=='download' else action}
    if action in ('read','delete','download'):
        request.update(name=data['name'],revision=data['revision'])
    wire=json.dumps(request).encode()+b'\n'
    if len(wire)>512:
        raise Failure('backupUnavailable')
    stream=None
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(15)
            conn.connect(SOCKET)
            conn.sendall(wire)
            stream=conn.makefile('rb')
        info=json.loads(stream.readline(4<<20))
        if action=='download':
            # The WSGI server closes the socket-backed reader after streaming.
            size=info['size']
            reader,stream=stream,None
            return reader,size
        if action!='read':
            return info
        if info['size']>128<<20:
            raise Failure('backupSize')
        body=stream.read(info['size'])
        if len(body)!=info['size']:
            raise ValueError()
        return body
    except (OSError,ValueError,KeyError):
        raise Failure('backupUnavailable') from None
    finally:
        if stream is not None:
            stream.close()
