import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters import Failure
import links
import tunnel_worker as worker


class WorkerTests(unittest.TestCase):
    def test_kill_and_reap(self):
        with tempfile.TemporaryDirectory() as folder:
            pid=Path(folder)/'pid'
            code="import os,sys,time;open(sys.argv[1],'w').write(str(os.getpid()));time.sleep(60)"
            start=time.monotonic()
            with self.assertRaisesRegex(Failure,'operationTimeout'):
                worker.execute([sys.executable,'-c',code,str(pid)],b'',0.6)
            self.assertLess(time.monotonic()-start,4)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pid.read_text()),0)

    def test_pipe_and_deadline(self):
        args=('.',{'a':{}},{},'a','install','a'*24,{'engine':b'x'*100000})
        with self.assertRaisesRegex(Failure,'reenter'):
            links.remote(*args)
        with patch.object(worker,'deadline') as end:
            end.get.return_value=time.monotonic()-1
            with self.assertRaisesRegex(Failure,'operationTimeout'):
                links.remote(*args)

    def test_unresponsive_ssh_connector(self):
        import json
        import socket
        from concurrent.futures import ThreadPoolExecutor
        import server_access
        host=dict(address='192.0.2.1',sshUser='test',sshPort=22)
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX) as listener:
            path=folder+'/connector'
            listener.bind(path)
            listener.listen()
            listener.settimeout(4)
            access=dict(identity=server_access.identity(host),password='dummy',pin='test')
            token=server_access.vault(folder).encrypt(json.dumps(access).encode()).decode()
            with patch.dict(os.environ,LIGHTNET_SSH_SOCKET=path), patch.dict(worker.LIMITS,start=2), ThreadPoolExecutor(1) as pool:
                job=pool.submit(links.remote,folder,{'a':host},{'ssh:a':token},'a','start','a'*24,{})
                with listener.accept()[0] as peer:
                    peer.settimeout(4)
                    self.assertIn(b'192.0.2.1',peer.recv(1024))
                    with self.assertRaisesRegex(Failure,'operationTimeout'):
                        job.result(timeout=4)
                    self.assertEqual(peer.recv(1),b'')
