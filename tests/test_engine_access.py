import io
import unittest
from unittest.mock import patch
import links
import path_test
from adapters import Failure


class EngineAccess(unittest.TestCase):
    def test_performance_file(self):
        import tempfile
        from pathlib import Path
        from subprocess import CompletedProcess
        from benchmark.service import control
        key='a'*24
        def system(cmd,**kwargs):
            result=b'disabled' if 'is-enabled' in cmd else b'inactive'
            return CompletedProcess(cmd,0,result)
        with tempfile.TemporaryDirectory() as temp, patch.object(control,'Path',return_value=Path(temp)), patch.object(control.subprocess,'run',side_effect=system):
            target=Path(temp)/key/'runtime.env'
            for preset,limit in [('balance',64),('turbo',128),('aggressive',192),('auto',None)]:
                files={'config.json':'{"Mode":"tcp"}','ca.crt':'','host.crt':'','host.key':'','performance':preset}
                control.control(dict(action='start',id=key,files=files))
                if limit:
                    self.assertEqual(target.read_text(),f'GOMEMLIMIT={limit}MiB\n')
                else:
                    self.assertFalse(target.exists())

    def test_pinned_builtin(self):
        real=links.Path.read_bytes
        def read(path):
            if str(path).startswith('/opt/lightnet/bin'):
                raise PermissionError
            return real(path)
        with patch.object(links.Path,'read_bytes',read):
            binary=links.engine_bytes('lightnet-link')
            self.assertEqual(links.engine_install.digest(binary),links.ENGINES['lightnet-link'])
            with self.assertRaisesRegex(Failure,'engineAccess'):
                links.engine_bytes('backpack')

    def test_stage_diagnostics(self):
        for error,expected in [(PermissionError(),'engineAccess'),(FileNotFoundError(),'missingEngine'),(b'invalid','wrongEngine')]:
            with self.subTest(expected=expected),path_test.ExitStack() as stack,patch.object(path_test,'start') as start:
                channel=start.return_value.__enter__.return_value
                channel.makefile.return_value=io.BytesIO(b'need\n')
                with patch.object(links.Path,'read_bytes',side_effect=[error]),self.assertRaisesRegex(Failure,expected):
                    path_test.stage(stack,None,'backpack',{},None)
                self.assertEqual(channel.sendall.call_count,1)

    def test_staged_remote_requires_no_local_backpack(self):
        with path_test.ExitStack() as stack,patch.object(path_test,'start') as start,patch.object(links,'engine_bytes') as read:
            channel=start.return_value.__enter__.return_value
            channel.makefile.return_value=io.BytesIO(b'staged\n')
            path_test.stage(stack,None,'backpack',{},None)
            read.assert_not_called()
