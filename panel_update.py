import json
import socket
from version import VERSION


def exchange(command):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(4)
        conn.connect('/updater/control.sock')
        conn.sendall(command.encode()+b'\n')
        with conn.makefile('rb') as stream:
            return json.loads(stream.readline(65536))


def request(data):
    command=data.get('action')
    if command not in ('status','check','apply'):
        return {'status':'invalid','current':VERSION}
    try:
        if command=='apply':
            info=exchange('status')
            if (data.get('confirm') is not True or info['status']!='ready'
                or info['commit']!=data.get('commit')
                or tuple(map(int,info['latest'].split('.'))) <= tuple(map(int,VERSION.split('.')))):
                return {'status':'expired','current':VERSION}
            command+=' '+info['commit']
        result=exchange(command)
        return dict(result,current=VERSION)
    except (OSError,ValueError,KeyError):
        return {'status':'unavailable','current':VERSION}
