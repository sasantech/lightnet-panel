import io
import unittest
from unittest.mock import patch
import links
import path_test
from adapters import Failure


class EngineAccess(unittest.TestCase):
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
