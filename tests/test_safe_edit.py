"""Simulate slow links and failed handshakes without contacting a server."""
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from adapters import Failure
import links
import tunnel_worker as worker


class SafeEdit(unittest.TestCase):
    def setUp(self):
        self.hosts={sid:dict(address=ip,sshChecked=123) for sid,ip in
                    zip('abc',('8.8.8.8','1.1.1.1','9.9.9.9'))}
        self.old=dict(kind='Backpack',transport='stealth',direction='reverse',source='a',
                      destination='b',port=46123,portForward='8081',forward=8081,target=8081,status='running',armed=True)
        self.calls=[]
        self.enterContext(patch('links.release',return_value={'backpack':b'fake'}))
        self.enterContext(patch('links.helper_bytes',return_value=b'fake'))

    def apply(self,fail=None):
        self.draft=dict(self.old,status='stopped',portForward='8083',forward=8083,target=8083,destination='c')
        def remote(directory,hosts,tokens,sid,action,key,files):
            self.calls.append((sid,action))
            if fail:
                fail(sid,action)
            return 'running' if action=='start' or (action=='status' and sid!='c') else 'stopped'
        with patch('links.remote',side_effect=remote):
            return links.operate('.',self.hosts,{},self.draft,'a'*24,'restart',lambda _:True,
                                 lambda:None,previous=self.old)

    def test_old_and_new_must_be_reachable(self):
        for mode in ('stealth','tcpmux'):
            self.old['transport']=mode
            for host,action in [('a','check'),('c','check'),('c','install'),('b','status'),('a','status'),('c','status')]:
                self.calls.clear()
                def fail(sid,op):
                    if (sid,op)==(host,action):
                        raise Failure('operationTimeout')
                self.assertEqual(self.apply(fail)['error'],'operationTimeout')
                self.assertEqual(self.calls.count((host,action)),1 if action=='install' else 2)
                self.assertFalse(any(op in ('stop','start') for _,op in self.calls))
                for key in ('status','portForward','destination','armed'):
                    self.assertEqual(self.draft[key],self.old[key])
                stage=self.draft['operationStage']
                self.assertEqual(stage['address'],self.hosts[host]['address'])
                self.assertTrue(stage['preserved'])

    def test_only_read_retries(self):
        limits=[]
        def transient(sid,op):
            if (sid,op)==('a','check'):
                limits.append(links.stage_seconds.get())
                if len(limits)==1:
                    raise Failure('sshFailed')
        self.assertEqual(self.apply(transient)['status'],'running')
        self.assertGreater(limits[1],limits[0])
        self.assertEqual(self.calls.count(('a','stop')),1)
        self.assertLess(self.calls.index(('c','status')),self.calls.index(('a','stop')))
        self.calls.clear()
        def denied(sid,op):
            raise Failure('sshAuth')
        self.assertEqual(self.apply(denied)['error'],'sshAuth')
        self.assertEqual(len(self.calls),1)

    def test_reserve_exhausted(self):
        with patch.object(worker,'EDIT_LIMIT',worker.CUTOVER_RESERVE):
            self.assertEqual(self.apply()['error'],'operationTimeout')
        self.assertFalse(self.calls)
        self.assertTrue(self.draft['operationStage']['preserved'])

    def test_session_reused_and_reaped(self):
        # Exercise the actual child IPC protocol, replacing only SSH and control.
        code="""
import links,tunnel_worker
from unittest.mock import Mock
def connect(*args,monitor,slow):
    assert slow
    return monitor(Mock(),Mock())
def control(transport,sock,host,action,key,files):
    if action=='status':
        assert transport.ready is True
        return 'running'
    transport.ready=True
    return 'checked'
links.ssh.open_session=connect
links.control=control
tunnel_worker.serve_session()
"""
        popen=subprocess.Popen
        with patch.object(worker.subprocess,'Popen',side_effect=lambda args,**kw:popen([sys.executable,'-c',code],**kw)):
            client=worker.Client()
        try:
            end=time.monotonic()+6
            init=('.',self.hosts['a'],{},'a','a'*24,True)
            self.assertEqual(client.exchange((init,'check',{'engine':b'x'*500000}),end),'checked')
            self.assertEqual(client.exchange((None,'status',None),end),'running')
        finally:
            client.close()
        self.assertIsNotNone(client.proc.poll())

    def test_expired_session_is_discarded(self):
        clients={}
        scope=worker.sessions.set(clients)
        timer=worker.deadline.set(time.monotonic()+3)
        popen=subprocess.Popen
        try:
            with patch.object(worker.subprocess,'Popen',side_effect=lambda args,**kw:popen(
                    [sys.executable,'-c','import time; time.sleep(20)'],**kw)):
                with self.assertRaisesRegex(Failure,'operationTimeout'):
                    worker.session_call('.',self.hosts['a'],{},'a','check','a'*24,{},.2)
            self.assertFalse(clients)
        finally:
            worker.sessions.reset(scope)
            worker.deadline.reset(timer)

    def test_two_status_reads_one_ssh_login(self):
        import base64
        import hashlib
        import json
        import os
        import socket
        import tempfile
        from concurrent.futures import ThreadPoolExecutor
        import paramiko
        import server_access
        from tests.ssh_fixture import Echo

        class Peer(Echo):
            def check_channel_exec_request(self,channel,command):
                return command==b'/usr/local/libexec/lightnet-control'

            def run(self):
                conn,_=self.listener.accept()
                with paramiko.Transport(conn) as transport:
                    transport.add_server_key(self.key)
                    transport.start_server(server=self)
                    for _ in range(2):
                        with transport.accept(6) as channel:
                            channel.settimeout(4)
                            req=json.loads(channel.makefile('rb').readline())
                            if req['action']!='status':
                                return
                            channel.sendall(b'running\n')
                            channel.shutdown_write()
                    # Keep the mock SSH transport alive until the client reads
                    # the second reply, just like a persistent SSH server.
                    self.received.wait(8)

        peer=Peer('fixture')
        self.addCleanup(peer.listener.close)
        host=dict(address='127.0.0.1',sshUser='tester',sshPort=peer.endpoint[1][1])
        pin='SHA256:'+base64.b64encode(hashlib.sha256(peer.key.asbytes()).digest()).decode().rstrip('=')
        data=dict(identity=server_access.identity(host),password='fixture',pin=pin)
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as listener:
            path=folder+'/connector'
            listener.bind(path)
            listener.listen()
            listener.settimeout(5)
            def connect():
                with listener.accept()[0] as channel:
                    channel.settimeout(3)
                    packet=json.loads(channel.recv(1024))
                    self.assertTrue(packet['slow'])
                    with socket.create_connection(peer.endpoint[1],timeout=3) as local:
                        socket.send_fds(channel,[b'ok'],[local.fileno()])
            token=server_access.vault(folder).encrypt(json.dumps(data).encode()).decode()
            with patch.dict(os.environ,LIGHTNET_SSH_SOCKET=path),ThreadPoolExecutor(1) as pool:
                connector=pool.submit(connect)
                clients={}
                scope=worker.sessions.set(clients)
                deadline=worker.deadline.set(time.monotonic()+8)
                try:
                    for _ in range(2):
                        result=worker.session_call(folder,host,{'ssh:a':token},'a','status','a'*24,None,40)
                        self.assertEqual(result,'running')
                    peer.received.set()
                    connector.result(timeout=3)
                    self.assertEqual(peer.logins,1)
                finally:
                    worker.sessions.reset(scope)
                    worker.deadline.reset(deadline)
                    for client in clients.values():
                        client.close()
