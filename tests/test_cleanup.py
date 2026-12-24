import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import tunnel_cleanup as cleanup


class Cleanup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.key='a'*24
        self.peer='192.0.2.2'
        self.folder=self.root/self.key
        self.other=self.root/('b'*24)
        for folder in (self.folder,self.other):
            folder.mkdir()
            for name in cleanup.FILES:
                (folder/name).write_text(json.dumps({'Peer':self.peer}))
        self.inactive='LoadState=loaded\nActiveState=inactive\nUnitFileState=disabled\n'

    def test_isolated_and_repeatable(self):
        with patch.object(cleanup,'system',return_value=self.inactive) as system:
            cleanup.cleanup(self.root,self.key,[self.peer],False)
            self.assertTrue(self.folder.exists())
            for _ in range(2):
                cleanup.cleanup(self.root,self.key,[self.peer],True)
                self.assertFalse(self.folder.exists())
                self.assertEqual({p.name for p in self.other.iterdir()},cleanup.FILES)
            for call in system.call_args_list:
                self.assertTrue(call.args[-1].endswith('@'+self.key+'.service'))
                self.assertEqual(call.args[0],'show')

    def test_reject_foreign_files_and_active_units(self):
        for state in ('active','activating','deactivating'):
            with patch.object(cleanup,'system',return_value=self.inactive.replace('inactive',state)):
                with self.assertRaises(ValueError):
                    cleanup.cleanup(self.root,self.key,[self.peer],True)
        with self.assertRaises(ValueError):
            cleanup.cleanup(self.root,self.key,['192.0.2.1'],True)
        with self.assertRaises(ValueError):
            cleanup.cleanup(self.root,'../'+self.key,[self.peer],True)
        (self.folder/'host.key').unlink()
        (self.folder/'host.key').symlink_to(self.other/'host.key')
        with self.assertRaises(ValueError):
            cleanup.cleanup(self.root,self.key,[self.peer],True)
        self.assertTrue((self.other/'host.key').is_file())
        self.assertTrue((self.folder/'config.json').is_file())
