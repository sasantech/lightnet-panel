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
