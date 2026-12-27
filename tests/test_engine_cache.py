import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bench_worker as worker


def digest(data):
    return hashlib.sha256(data).hexdigest()


class CacheTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.start = self.root/'installed'
        self.enterContext(patch.multiple(worker, BIN=str(self.root/'bin'),
                                         SERVICE_LINK=str(self.start), CACHE=str(self.root/'cache')))

    def transfer(self, expected, data=b''):
        output = io.StringIO()
        source = SimpleNamespace(buffer=io.BytesIO(data))
        with patch.dict(worker.ENGINES, {'lightnet-link':digest(expected)}), \
             patch.object(worker.sys, 'stdin', source), redirect_stdout(output):
            path = worker.prepare('lightnet-link')
        self.assertEqual(Path(path).read_bytes(), expected)
        return output.getvalue()

    def test_two_hosts(self):
        for host in ('a','b'):
            with patch.object(worker,'CACHE',str(self.root/host)):
                self.assertEqual(self.transfer(b'old',b'3\nold'),'need\n')
                self.assertEqual(self.transfer(b'old'),'')
                with self.assertRaises(worker.BenchError):
                    self.transfer(b'new',b'3\nbad')
                with self.assertRaises(worker.BenchError):
                    self.transfer(b'new',b'3\nn')
                self.assertEqual(self.transfer(b'old'),'')
                self.assertEqual(self.transfer(b'new',b'3\nnew'),'need\n')
                self.assertEqual(self.transfer(b'new'),'')

    def test_installed(self):
        self.start.write_bytes(b'old')
        self.start.chmod(0o755)
        self.assertEqual(self.transfer(b'old'),'')
        self.assertFalse(Path(worker.CACHE).exists())

    def test_symlink(self):
        Path(worker.CACHE).symlink_to(self.root)
        with self.assertRaises(worker.BenchError):
            self.transfer(b'old',b'3\nold')

    def test_partial(self):
        installed = self.root/'bin'/'bp210'
        installed.mkdir(parents=True)
        (installed/'a').write_bytes(b'a')
        (installed/'a').chmod(0o755)
        output = io.StringIO()
        source = SimpleNamespace(buffer=io.BytesIO(b'b'))
        helpers = {key:(1,digest(key.encode())) for key in 'ab'}
        with patch.object(worker,'HELPERS',helpers,create=True), \
             patch.object(worker.sys,'stdin',source), redirect_stdout(output):
            for _ in range(2):
                directory = Path(worker.prepare_helpers(helpers))
                self.assertEqual((directory/'a').read_bytes(),b'a')
                self.assertEqual((directory/'b').read_bytes(),b'b')
        self.assertEqual(output.getvalue(),'need:b\n')
