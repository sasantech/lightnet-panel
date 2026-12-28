"""Allowlisted provider transport. No URL or HTTP method accepted from callers."""
import json
import os
import socket
import socketserver
import re
import requests
import threading
import time

import adapters
import cloud_ops
import cdn_ops

MAX = 8*1024*1024
ERRORS = {'rate','remote','credentials','missing','badKey','invalid','cloudUncertain','cloudRejected','cdnChanged','cdnRejected'}


def fetch(path,provider,token,operation=None):
    if not token:
        raise adapters.Failure('missing')
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(35)
            conn.connect(path)
            conn.sendall(json.dumps([provider,token,operation]).encode()+b'\n')
            with conn.makefile('rb') as stream:
                result=json.loads(stream.readline(MAX))
        if result.get('error'):
            raise adapters.Failure(result['error'] if result['error'] in ERRORS else 'remote')
        return result['rows']
    except (OSError,ValueError,KeyError):
        raise adapters.Failure('cloudUncertain' if operation and operation.get('cmd') in cloud_ops.WRITES|{'apply'} else 'remote') from None


def telegram(token,operation):
    adapters.check(re.fullmatch(r'[0-9]{5,16}:[a-zA-Z0-9_-]{25,100}',token))
    text,chat=operation['text'],operation['chat']
    adapters.check(isinstance(text,str) and 0<len(text)<=1024 and isinstance(chat,str) and len(chat)<=40)
    with requests.Session() as session:
        session.trust_env=False
        result=session.post('https://api.telegram.org/bot'+token+'/sendMessage',
                            json={'chat_id':chat,'text':text,'link_preview_options':{'is_disabled':True}},
                            timeout=(4,9),allow_redirects=False)
        adapters.check(result.status_code==200 and result.json().get('ok') is True)
    return True


class Handler(socketserver.StreamRequestHandler):
    timeout=8

    def handle(self):
        try:
            provider,token,operation=json.loads(self.rfile.readline(32768))
            adapters.check(isinstance(token,str) and token)
            deadline=time.monotonic()+26
            if provider=='telegram':
                rows=telegram(token,operation)
            elif provider in adapters.cdn_providers:
                rows=cdn_ops.request(provider,token,operation,deadline)
            else:
                adapters.check(provider in adapters.providers)
                rows=(adapters.inventory(provider,token,deadline=deadline) if operation is None
                      else cloud_ops.request(provider,token,operation,deadline))
            response=json.dumps(dict(rows=rows)).encode()
            adapters.check(len(response)<MAX)
        except Exception as exc:
            code=str(exc) if isinstance(exc,adapters.Failure) and str(exc) in ERRORS else 'remote'
            response=json.dumps(dict(error=code)).encode()
        self.wfile.write(response+b'\n')


class Bridge(socketserver.ThreadingUnixStreamServer):
    slots=threading.BoundedSemaphore(6)
    def process_request(self,request,address):
        if not self.slots.acquire(False):
            self.shutdown_request(request)
            return
        super().process_request(request,address)

    def process_request_thread(self,request,address):
        try:
            super().process_request_thread(request,address)
        finally:
            self.slots.release()

    def handle_error(self,request,address):
        # Never log request bodies, headers or exception text.
        pass


if __name__=='__main__':
    path='/ipc/inventory.sock'
    os.umask(0o077)
    if os.path.exists(path):
        os.unlink(path)
    with Bridge(path,Handler) as server:
        server.serve_forever()
