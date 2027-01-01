from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
import engine_install as inst
import links
from adapters import Failure


class Install(unittest.TestCase):
    def test_update(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            names=['control.py','lightnet-link']
            reload=Mock()
            def apply(data,hook=reload,bad=False):
                manifest={k:(len(v),inst.digest(v)) for k,v in zip(names,data)}
                diff=inst.needed(root,manifest)
                if diff:
                    stream=BytesIO(b'bad' if bad else b''.join(data[names.index(n)] for n in diff))
                    inst.apply(root,manifest,diff,stream,hook)
                return diff
            self.assertEqual(apply([b'a',b'b']),names)
            self.assertFalse(apply([b'a',b'b']))
            reload.assert_called_once()
            self.assertEqual(apply([b'a',b'new']),names[1:])
            with self.assertRaises(ValueError):
                apply([b'c',b'd'],bad=True)
            with self.assertRaises(OSError):
                apply([b'c',b'd'],Mock(side_effect=[OSError(),None]))
            self.assertFalse(apply([b'a',b'new']))

    def test_order(self):
        hosts={k:dict(address=v,sshChecked=True) for k,v in zip('ab',['1.1.1.1','8.8.8.8'])}
        item=dict(kind='Lightnet',status='stopped',transport='tcp',source='a',destination='b',forward=8080,target=9090,port=46123)
        def run(action='start',confirmed=True):
            return links.operate('',hosts,{},item,'a'*24,action,lambda _:confirmed,lambda:None)
        with patch('links.remote') as remote:
            run(confirmed=False)
            remote.assert_not_called()
            remote.side_effect=['checked',Failure('installHost')]
            self.assertEqual(run()['status'],'stopped')
            self.assertEqual([x.args[4] for x in remote.call_args_list],['check','check'])
            remote.reset_mock()
            remote.side_effect=['checked','checked','installed','current','stopped','stopped','running','running']
            self.assertEqual(run()['status'],'running')
            self.assertEqual([x.args[4] for x in remote.call_args_list],['check','check','install','install','status','status','start','start'])
            remote.reset_mock()
            remote.side_effect=['running','running']
            run('status')
            self.assertEqual([x.args[4] for x in remote.call_args_list],['status','status'])

    def test_upload(self):
        channel=Mock()
        channel.makefile.return_value=BytesIO(b'["control.py"]\ninstalled\n')
        self.assertEqual(links.provision(channel,'install',{'control.py':b'new','lightnet-link':b'current'}),'installed')
        self.assertEqual(channel.sendall.call_count,2)
        channel.sendall.assert_called_with(b'new')

    def test_core_only(self):
        import json
        def request(data,url=''):
            header=['lightnet-link',len(data),inst.digest(data),url]
            return BytesIO(json.dumps(header).encode()+b'\n'+data)
        with TemporaryDirectory() as d,patch('builtins.print'),patch.object(inst,'fetch_binary') as fetch:
            root=Path(d)
            self.assertEqual(inst.install_core(root,request(b'old')),'installed')
            self.assertEqual(inst.install_core(root,request(b'old','https://example.org/bin')),'current')
            fetch.assert_not_called()
            fetch.side_effect=ValueError()
            self.assertEqual(inst.install_core(root,request(b'new','https://example.org/bin')),'engineDownload')
            target=root/inst.FILES['lightnet-link'][0]
            self.assertEqual(target.read_bytes(),b'old')
            fetch.side_effect=None
            fetch.return_value=BytesIO(b'new')
            self.assertEqual(inst.install_core(root,request(b'new','https://example.org/bin')),'installed')
            self.assertEqual(target.read_bytes(),b'new')
            self.assertFalse((root/'etc').exists())

    def test_core_progress_and_integrity(self):
        import json
        with TemporaryDirectory() as d,patch('builtins.print'):
            header=json.dumps(['lightnet-link',3,inst.digest(b'abc'),'']).encode()+b'\n'
            events=[]
            with self.assertRaises(ValueError):
                inst.install_core(Path(d),BytesIO(header+b'bad'),events.append)
            self.assertEqual(events,['verify'])
            events.clear()
            self.assertEqual(inst.install_core(Path(d),BytesIO(header+b'abc'),events.append),'installed')
            self.assertEqual(events,['verify','install','check'])

    def test_download_progress(self):
        for size in (4,None):
            events=[]
            with patch('socket.getaddrinfo',return_value=[(0,0,0,0,('8.8.8.8',443))]), \
                 patch('ssl.create_default_context'),patch('socket.create_connection'), \
                 patch('http.client.HTTPSConnection') as conn:
                response=conn.return_value.getresponse.return_value
                response.status=200
                response.length=size
                response.read1.side_effect=[b'ab',b'cd',b'']
                result=inst.fetch_binary('https://example.test/engine',4,inst.digest(b'abcd'),lambda *v:events.append(v))
                self.assertEqual(result.read(),b'abcd')
                self.assertEqual(events[0],('download',2,size or 0))
                if size:
                    self.assertEqual(events[-1],('download',4,4))

    def test_stream_worker(self):
        import sys
        import tunnel_worker as worker
        script="""import sys,json,time
sys.stdin.buffer.read()
print(json.dumps(dict(stage='upload',count=1,total=2)),flush=True)
print(json.dumps(dict(data=dict(status='installed'))),flush=True)
"""
        stream=worker.stream_install([sys.executable,'-c',script],b'private',3)
        self.assertEqual(list(stream),[dict(stage='upload',count=1,total=2),dict(data=dict(status='installed'))])
        with self.assertRaisesRegex(Failure,'operationTimeout'):
            list(worker.stream_install([sys.executable,'-c','import time;time.sleep(5)'],b'',0.2))
        with self.assertRaisesRegex(Failure,'installFailed'):
            list(worker.stream_install([sys.executable,'-c','pass'],b'',2))
        with self.assertRaisesRegex(Failure,'invalid'):
            list(links.install_engine('.',dict(servers={'id':dict(sshChecked=True)}),
                 {'ssh:id':'token'},dict(id='id',confirm=False),stream=True))

    def test_core_invalid_source(self):
        with patch('socket.create_connection') as connect:
            for url in ['http://example.org/file','https://127.0.0.1/x','https://169.254.169.254/x','https://10.0.0.1/x','https://example.org:8080/x']:
                with self.assertRaises(ValueError):
                    inst.fetch_binary(url,3,'bad')
            connect.assert_not_called()

    def test_backhaul_install_manifest(self):
        import json
        from unittest.mock import MagicMock
        binary=links.engine_bytes('lightnet-link')
        state={'servers':{'id':{'sshChecked':True}}}
        for source in ('github','url','panel'):
            transport=MagicMock()
            channel=transport.open_session.return_value.__enter__.return_value
            events=[]
            reply=b'need\n' if source=='panel' else b'download 100 200\n'
            channel.makefile.return_value=BytesIO(reply+b'verify 0 0\ninstall 0 0\ncheck 0 0\ninstalled\n')
            with patch.object(links.ssh,'open_session',side_effect=lambda *a,monitor: monitor(transport,None)):
                links._install_engine('.',state,{'ssh:id':'token'},dict(id='id',engine='lightnet-link',
                    confirm=True,source=source,url='https://example.org/bin'),report=lambda *v:events.append(v))
            self.assertEqual([x[0] for x in events[-3:]],['verify','install','check'])
            self.assertEqual(events[-4],('upload',len(binary),len(binary)) if source=='panel' else ('download',100,200))
            header,*body=[call.args[0] for call in channel.sendall.call_args_list]
            self.assertEqual(json.loads(header.splitlines()[1])[:3],['lightnet-link',len(binary),inst.digest(binary)])
            self.assertEqual(b''.join(body),binary if source=='panel' else b'')

    def test_core_permissions(self):
        data=dict(id='id',engine='backpack',confirm=True,source='panel')
        host={'sshChecked':True}
        state={'servers':{'id':host}}
        with patch.object(links.ssh,'open_session') as session:
            for fields in [dict(confirm=False),dict(engine='control.py'),dict(source='url',url='file:///tmp/x')]:
                with self.assertRaises(Failure):
                    links._install_engine('.',state,{'ssh:id':'token'},dict(data,**fields))
            with self.assertRaises(Failure):
                links._install_engine('.',state,{},data)
            session.assert_not_called()

    def test_core_inventory(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(inst.inspect_cores(root),{})
            target=root/inst.FILES['lightnet-link'][0]
            target.parent.mkdir(parents=True)
            binary=links.engine_bytes('lightnet-link')
            target.write_bytes(binary)
            target.chmod(0o755)
            cache=root/'opt/lightnet-test-engines/backpack'
            cache.parent.mkdir(parents=True)
            cache.write_bytes(b'cache')
            cache.chmod(0o555)
            def status():
                return links.core_status(inst.inspect_cores(root))
            self.assertEqual(status()['lightnet-link']['status'],'current')
            self.assertEqual(status()['backpack']['status'],'missing')
            self.assertTrue(status()['backpack']['cached'])
            target.chmod(0o644)
            self.assertEqual(status()['lightnet-link']['status'],'repair')
            target.unlink()
            target.symlink_to(cache)
            with self.assertRaises(ValueError):
                inst.inspect_cores(root)

    def test_version_selection(self):
        legacy='46a7251c864e6b15021abe75255764ee07360d1b86af80e6b36b45b6aed176a8'
        files={'legacy':[legacy,True]}
        self.assertEqual(links.core_status(files)['backpack']['status'],'update')
        files['backpack']=['a'*64,True]
        self.assertEqual(links.core_status(files)['backpack']['status'],'unknown')
        files['backpack']=[links.ENGINES['backpack'],True]
        pack=links.core_status(files)['backpack']
        self.assertEqual((pack['status'],pack['installed']),('current','2.1.0'))

    def test_remove_busy_or_uncertain(self):
        with TemporaryDirectory() as d,patch.object(inst.subprocess,'run') as command:
            root=Path(d)
            for name in ('lightnet-link','backpack'):
                target=root/inst.FILES[name][0]
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(b'engine')
                request=[name,name,inst.digest(b'engine')]
                for state in (b'active',b'activating',b'deactivating',b'reloading'):
                    command.return_value.stdout=b'unit loaded '+state+b' running'
                    self.assertEqual(inst.remove_core(root,request),'engineBusy')
                    self.assertTrue(target.exists())
                command.side_effect=OSError()
                with self.assertRaises(OSError):
                    inst.remove_core(root,request)
                command.side_effect=None
                self.assertTrue(target.exists())

    def test_remove_only_selected(self):
        with TemporaryDirectory() as d,patch.object(inst.subprocess,'run') as command:
            root=Path(d)
            command.return_value.stdout=b'unit loaded inactive dead'
            paths=[root/inst.FILES[k][0] for k in ('lightnet-link','backpack','control.py')]
            paths.extend([root/'etc/lightnet-links/test/config.json',root/'opt/lightnet-test-engines/lightnet-link'])
            for path in paths:
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b'engine')
            request=['lightnet-link','lightnet-link',inst.digest(b'previous')]
            self.assertEqual(inst.remove_core(root,request),'engineChanged')
            request[2]=inst.digest(b'engine')
            self.assertEqual(inst.remove_core(root,request),'removed')
            self.assertFalse(paths[0].exists())
            for path in paths[1:]:
                self.assertEqual(path.read_bytes(),b'engine')

    def test_kernel_blocks_running_executable(self):
        import subprocess
        import shutil
        with TemporaryDirectory() as d,patch.object(inst,'core_busy',return_value=False):
            root=Path(d)
            target=root/inst.FILES['backpack'][0]
            target.parent.mkdir(parents=True)
            shutil.copy('/bin/sleep',target)
            request=['backpack','backpack',inst.digest(target.read_bytes())]
            with subprocess.Popen([str(target),'15']) as child:
                try:
                    self.assertEqual(inst.remove_core(root,request),'engineBusy')
                    self.assertTrue(target.exists())
                finally:
                    child.terminate()
            self.assertEqual(inst.remove_core(root,request),'removed')

    def test_reject_unconfirmed_or_unknown_removal(self):
        state={'servers':{'s':{'sshChecked':True}}}
        with patch.object(links.ssh,'open_session') as session:
            for fields in [dict(confirm=False),dict(key='control.py'),dict(digest='0'*64)]:
                data=dict(id='s',engine='backpack',key='backpack',confirm=True,digest=links.ENGINES['backpack'])
                data.update(fields)
                with self.assertRaises(Failure):
                    links._remove_engine('.',state,{'ssh:s':'token'},data)
            session.assert_not_called()

    def test_usage_by_server_and_engine(self):
        state=dict(servers={'a':dict(label='Tehran'),'b':dict(name='Berlin'),'c':{}},tunnels={})
        base=dict(kind='Lightnet',source='a',destination='b',transport='tcp',port=443,status='stopped')
        state['tunnels'].update(first=base,other=dict(base,source='c'),
            native=dict(base,transport='tun',ipxProfile='gre'),
            second=dict(base,kind='Backpack',target=8080,source='b',destination='a'))
        with patch.object(inst.subprocess,'run') as command:
            command.side_effect=[Mock(stdout=b'lightnet-link@first.service loaded active running\n'),
                                 Mock(stdout=b'lightnet-backpack@second.service loaded inactive dead\n')]
            report=dict(files={},usage=inst.inspect_usage())
        result=links.core_usage(state,'a',report)
        link=result['lightnet-link']
        self.assertTrue(link['busy'])
        self.assertEqual(link['tunnels'],[dict(id='first',source='Tehran',destination='Berlin',
                                                mode='TCP',port=443,status='active')])
        self.assertFalse(result['backpack']['busy'])
        self.assertEqual(result['backpack']['tunnels'][0]['status'],'stopped')
        self.assertEqual(result['backpack']['tunnels'][0]['source'],'Berlin')

    def test_unknown_and_unlisted_services(self):
        with patch.object(inst.subprocess,'run') as command:
            command.side_effect=[OSError(),Mock(stdout=b'lightnet-bpraw@extra.service loaded activating start\n')]
            report=dict(files={},usage=inst.inspect_usage())
        result=links.core_usage(dict(servers={},tunnels={}), 'a',report)
        self.assertFalse(result['lightnet-link']['usageKnown'])
        self.assertTrue(result['backpack']['busy'])
        self.assertEqual(result['backpack']['tunnels'],[dict(id='extra',status='changing')])

    def test_usage_poll_skips_binary_inspection(self):
        import json
        from unittest.mock import MagicMock
        channel=MagicMock()
        channel.__enter__.return_value=channel
        transport=Mock()
        transport.open_session.return_value=channel
        state=dict(servers={'s':dict(sshChecked=True)},tunnels={})
        with patch.object(links.ssh,'open_session',side_effect=lambda *a,monitor:monitor(transport,None)), \
                patch.object(links,'core_status',side_effect=AssertionError):
            for units,busy in [([],False),([['abc','active']],True),([],False)]:
                report=dict(usage={'backpack':units,'lightnet-link':[]})
                channel.makefile.return_value=BytesIO(json.dumps(report).encode())
                data=links._engine_status('.',state,{'ssh:s':'token'},dict(id='s',usageOnly=True))
                self.assertEqual(json.loads(channel.sendall.call_args.args[0]),['inspectUsage',{}])
                self.assertEqual(data['backpack']['busy'],busy)
                self.assertNotIn('removal',data['backpack'])
