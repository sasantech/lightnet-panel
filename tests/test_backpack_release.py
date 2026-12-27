"""No network or real service manager required."""
from pathlib import Path
import io
import json
import tempfile
import tomllib
import unittest
from unittest.mock import patch

import bp_assets
import engine_install
import inventory
import links
import path_test
import tunnel_logs
from adapters import Failure
from personal import backpack


class BackpackRelease(unittest.TestCase):
    def setUp(self):
        self.catalog=inventory.TUNNEL_CATALOG['Backpack']
        self.hosts={k:dict(address=v,sshChecked=True) for k,v in zip('ab',('8.8.8.8','1.1.1.1'))}
        self.base=dict(source='a',destination='b',kind='Backpack',port=46123,forward=8080,target=9090)
        self.key='b'*24

    def test_pins_and_bad_archive(self):
        self.assertEqual(links.ENGINES['backpack'],backpack.BINARY)
        self.assertEqual(self.catalog['version'],'2.1.0')
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/backpack.NAME
            target.write_bytes(b'old')
            with patch.object(backpack,'download',side_effect=lambda p:p.write_bytes(b'invalid')):
                with self.assertRaises(ValueError):
                    backpack.install(Path(d))
            self.assertEqual(target.read_bytes(),b'old')
            self.assertEqual(list(Path(d).iterdir()),[target])

    def test_side_specific_install_limits(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            manifest=dict(bp_assets.HELPERS,backpack=(36535496,backpack.BINARY))
            self.assertEqual(set(engine_install.needed(root,manifest)),set(manifest))
            self.assertNotEqual(engine_install.FILES['backpack'][0],'opt/lightnet/bin/backpack')
            with self.assertRaises(ValueError):
                engine_install.needed(root,{'control.py':(36535496,backpack.BINARY)})
            digest=engine_install.digest(b'old')
            item=dict(backpack=(3,digest))
            engine_install.apply(root,item,['backpack'],io.BytesIO(b'old'),lambda:None)
            self.assertFalse(engine_install.needed(root,item))
            with self.assertRaises(ValueError):
                engine_install.apply(root,item,['backpack'],io.BytesIO(b'bad'),lambda:None)
            self.assertFalse(engine_install.needed(root,item))

    def test_catalog_and_service(self):
        for mode in self.catalog['ipx']:
            cfg=inventory.profile(dict(self.base,transport='tun',ipxProfile=mode,mtu=1360,
               visionDomain='owned.example',**(dict(tunLocal='fd11::1',tunRemote='fd11::2') if mode=='sit' else {})),self.hosts)
            self.assertEqual(cfg['direction'],'direct')
            self.assertTrue(inventory.managed(cfg))
            with patch.object(links,'engine_bytes',return_value=b'fixture'):
                payload=links.release(cfg)
            unit=tunnel_logs.unit_name(self.key,cfg).replace(self.key,'')
            self.assertIn(unit,payload)
            files=links.credentials(cfg,['192.0.2.1','192.0.2.2'],self.key)
            for pair in files:
                meta=json.loads(pair['config.json'])
                self.assertIn('lightnet-'+meta['Mode']+'@.service',payload)
                self.assertTrue(tomllib.loads(pair['backpack.toml']))
        for mode in self.catalog['activeOnly']:
            self.assertNotIn(mode,path_test.MODES['backpack'])
            cfg=inventory.profile(dict(self.base,transport=mode),self.hosts)
            self.assertEqual(cfg['direction'],'direct' if mode=='pck-direct' else 'reverse')

    def test_native_updates_only_its_dependencies(self):
        received=[]
        def remote(directory,servers,tokens,sid,action,tid,files):
            if action=='install':
                received.append((sid,set(files).intersection(bp_assets.HELPERS)))
            return 'running' if action=='start' else 'stopped'
        tunnel=dict(self.base,transport='native',status='stopped')
        with patch.object(links,'engine_bytes',return_value=b'fake'),patch.object(links,'helper_bytes',return_value=b'fixture'),patch.object(links,'remote',side_effect=remote):
            result=links.operate('',self.hosts,{},tunnel,self.key,'start',lambda _:True,lambda:None)
        self.assertEqual(result['status'],'running')
        self.assertEqual(received,[('a',{'sing-box','libcronet.so'}),('b',{'naive'})])
        self.assertEqual(tunnel['lastEngineVersion'],'2.1.0')
        self.assertNotIn('private_key',json.dumps(tunnel))

    def test_validation(self):
        for values in (dict(transport='vision',visionDomain='bad:443'),
                       dict(transport='tun',ipxProfile='awg',mtu=1460),
                       dict(transport='tun',ipxProfile='sit',tunLocal='::1',tunRemote='::2'),
                       dict(transport='tun',ipxProfile='ipip',direction='reverse'),
                       dict(transport='pck-direct',direction='reverse')):
            with self.assertRaises(Failure):
                inventory.profile(dict(self.base,**values),self.hosts)
