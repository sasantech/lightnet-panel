import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import time

import tunnel_recovery as recovery
import live_status
import topology
from adapters import Failure


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.key='a'*24
        self.v=dict(kind='Lightnet',status='running')
        self.state=dict(tunnels={self.key:self.v})
        self.root=self.enterContext(tempfile.TemporaryDirectory())
        self.db=lambda:sqlite3.connect(self.root+'/db')
        with self.db() as db:
            db.executescript('create table config(k text primary key,v text);create table audit(a,b,c,d,e);')
            db.execute("insert into config values('tokens','{}')")
        self.worker=recovery.Recovery(self.root,self.db)
        self.now=int(time.time())
        self.clock=self.enterContext(patch('tunnel_recovery.time.time',return_value=self.now))
        self.start=self.enterContext(patch('tunnel_recovery.start_side',return_value='queued'))
        self.spawn=self.enterContext(patch('tunnel_recovery.threading.Thread'))
        self.spawn.side_effect=lambda target,args,daemon:type('Inline',(),{'start':lambda _:target(*args)})()
        self.policy=dict(enabled=True,limit=2,delay=30)
        recovery.configure(self.v,self.policy)
        self.save()

    def save(self):
        with self.db() as db:
            db.execute("insert or replace into config values('state',?)",(json.dumps(self.state),))

    def observe(self,sec,status='partial',sides=(1,)):
        self.clock.return_value=self.now+sec
        row=dict(status=status,checked=self.now+sec,failedSides=list(sides))
        self.worker.observe(self.state,{self.key:row})
        return row

    def test_limit_cooldown_and_reset(self):
        self.observe(0)
        self.observe(0)
        self.start.assert_not_called()
        self.observe(10)
        self.assertEqual(self.start.call_args.args[-1],1)
        self.observe(20)
        self.assertEqual(self.start.call_count,1)
        self.worker=recovery.Recovery(self.root,self.db)
        for t in range(30,100,10):
            self.observe(t)
        self.assertEqual(self.start.call_count,2)
        for t in range(100,171,10):
            self.observe(t,'running',())
        self.observe(180)
        self.observe(190)
        self.assertEqual(self.start.call_count,3)

    def test_no_false_start(self):
        for t in range(0,40,10):
            self.observe(t,'partial',())
        self.observe(40)
        self.observe(50,'unknown',())
        self.observe(60)
        self.start.assert_not_called()
        with self.db() as db:
            db.execute("update config set v=? where k='state'",(json.dumps(dict(tunnels={self.key:dict(self.v,status='stopped')})),))
        self.observe(70)
        self.start.assert_not_called()
        for field in [dict(status='stopped'),dict(manualStop=True),dict(armed=False),dict(recovery={})]:
            self.assertFalse(recovery.policy(dict(self.v,**field)))

    def test_bounds(self):
        for invalid in [dict(limit=0),dict(delay=1),dict(enabled='true'),dict(limit=True)]:
            with self.assertRaises(Failure):
                recovery.configure(self.v,dict(self.policy,**invalid))

    def test_only_confirmed_failed_service(self):
        cfg=dict(kind='Lightnet',source='a',destination='b',transport='tcp',status='running',port=46123,forward=8000,target=8080)
        state=dict(accounts={},servers={s:dict(sshChecked=123,address=addr)
            for s,addr in [('a','1.1.1.1'),('b','8.8.8.8')]},tunnels={self.key:cfg})
        with patch('monitoring.snapshot') as snapshot:
            def read(a,b):
                snapshot.return_value={s:dict(checked=self.now,links={self.key:value}) for s,value in zip('ab',[a,b])}
                return topology.snapshot('',state,{'ssh:a':'a','ssh:b':'b'},True,None)['links'][self.key]
            self.assertNotIn('failedSides',read('down','up'))
            self.assertNotIn('failedSides',read(dict(state='down',failed=True),None))
            self.assertEqual(read('up',dict(state='down',failed=True))['failedSides'],[1])

    def test_quality(self):
        hist={}
        for i in range(3):
            row=dict(checked=self.now+i,status='running',ping=10+2*i,lost=int(i==1),probeTime=i,rate=[1,2])
            hist=live_status.LiveStatus.track(row,dict(history=hist))
        self.assertEqual((row['loss'],row['jitter'],row['observations']),(33.3,2,3))
        self.assertEqual(row['trend'][-1][2:],[1,2])
        down=dict(checked=self.now+5,status='partial')
        hist=live_status.LiveStatus.track(down,dict(history=hist))
        self.assertEqual(down['availability'],75)
        resumed=dict(checked=self.now+15,status='running')
        live_status.LiveStatus.track(resumed,dict(history=hist))
        self.assertEqual(resumed['duration'],10)

    def test_real_watcher_math_with_counter_reset(self):
        # Exercise the actual embedded collector with only the OS calls replaced.
        ns={}
        exec(topology.WATCH.split('with concurrent.futures.ThreadPoolExecutor')[0],ns)
        job=[self.key,'link','192.0.2.1',46123,None]
        def counter(rx,tx,identity):
            return f'IPAccounting=yes\nIPIngressBytes={rx}\nIPEgressBytes={tx}\nInvocationID={identity}\n'.encode()
        with patch.object(ns['pathlib'].Path,'read_text',return_value='{"Peer":"192.0.2.1"}'), \
             patch.object(ns['time'],'monotonic',side_effect=[1,3,5,7]), \
             patch.object(ns['subprocess'],'check_output',side_effect=[
                 b'active',counter(0,0,'a'),b'active',counter(2000000,1000000,'a'),
                 b'active',counter(10,20,'a'),b'active',counter(500,500,'b')]):
            self.assertNotIn('rate',ns['sample'](job))
            self.assertEqual(ns['sample'](job)['rate'],[8,4])
            self.assertNotIn('rate',ns['sample'](job))
            self.assertNotIn('rate',ns['sample'](job))

    def test_remote_start_scope(self):
        import io
        from contextlib import redirect_stdout
        import sys
        for enabled,state,want in [(b'enabled',b'failed',True),(b'enabled',b'active',False),
                                   (b'disabled',b'inactive',False)]:
            with patch('pathlib.Path.read_text',return_value='{"Mode":"tcp","Peer":"192.0.2.1"}'), \
                 patch.object(sys,'stdin',io.StringIO(json.dumps([self.key,'192.0.2.1']))), \
                 patch('subprocess.check_output',side_effect=[enabled,state,b'']) as command, \
                 redirect_stdout(io.StringIO()):
                try:
                    exec(recovery.START,{})
                except SystemExit:
                    self.assertEqual(enabled,b'disabled')
                for call in command.call_args_list:
                    self.assertEqual(call.args[0][-1],'lightnet-link@'+self.key+'.service')
                self.assertEqual(any('start' in c.args[0] for c in command.call_args_list),want)
