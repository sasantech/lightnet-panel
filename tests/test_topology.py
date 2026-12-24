import time
import unittest
from unittest.mock import patch

import topology


class LiveGraph(unittest.TestCase):
    def test_sides(self):
        key="a"*24
        profile=dict(kind="Lightnet",source="a",destination="b",transport="tcp",
                     direction="reverse",status="running",port=46123,forward=8000,target=8080)
        state=dict(accounts={},servers={s:dict(sshChecked=123,address=addr)
            for s,addr in [('a','1.1.1.1'),('b','8.8.8.8')]},tunnels={key:profile})
        tokens={'ssh:a':'a','ssh:b':'b'}
        with patch("monitoring.snapshot") as snapshot:
            for a,b,want in [('connecting','up','connecting'),('up','up','running'),('down','up','partial'),
                             ('up','unknown','unknown'),('up','up','running')]:
                snapshot.return_value={s:dict(checked=time.time(),links={key:value})
                                       for s,value in [('a',a),('b',b)]}
                result=topology.snapshot('',state,tokens,True,{})
                self.assertEqual(result['links'][key]['status'],want)
                self.assertEqual(snapshot.call_args.kwargs['jobs']['b'][0][-1],'session')
                self.assertEqual(profile['status'],'running')
            profile['status']='stopped'
            topology.snapshot('',state,tokens,True,{})
            self.assertEqual(snapshot.call_args.kwargs['jobs'],{})

            profile['status']='running'
            for age,expected in [(0,18.75),(30,None)]:
                snapshot.return_value={s:dict(checked=time.time()-age,links={key:value})
                                       for s,value in [('a','up'),('b',['up','RTT',18.75])]}
                link=topology.snapshot('',state,tokens,True,{})['links'][key]
                self.assertEqual(link.get('ping'),expected)

    def test_watcher(self):
        import subprocess,sys,json
        job=['a'*24,'link','192.0.2.1',46123,None]
        # No SSH, system services or real peers.
        code=topology.WATCH.replace('time.sleep(2)','pass').replace('for line in sys.stdin:',"""
    subprocess.check_output=lambda *a,**kw:b'active'
    pathlib.Path.read_text=lambda *a:'{"Peer":"192.0.2.1"}'
    for line in sys.stdin:""")
        raw=subprocess.check_output([sys.executable,'-c',code],input=json.dumps([job]),text=True,timeout=4)
        self.assertEqual(json.loads(raw),{job[0]:'up'})
