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

    def test_core_invalid_source(self):
        with patch('socket.create_connection') as connect:
            for url in ['http://example.org/file','https://127.0.0.1/x','https://169.254.169.254/x','https://10.0.0.1/x','https://example.org:8080/x']:
                with self.assertRaises(ValueError):
                    inst.fetch_binary(url,3,'bad')
            connect.assert_not_called()

    def test_core_permissions(self):
        data=dict(id='id',engine='backpack',confirm=True,source='panel')
        host={'sshChecked':True}
        state={'servers':{'id':host}}
        with patch.object(links.ssh,'open_session') as session:
            for fields in [dict(confirm=False),dict(engine='control.py'),dict(source='url',url='file:///tmp/x')]:
                with self.assertRaises(Failure):
                    links.install_engine('.',state,{'ssh:id':'token'},dict(data,**fields))
            with self.assertRaises(Failure):
                links.install_engine('.',state,{},data)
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
