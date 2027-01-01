import unittest
from unittest.mock import patch

import agent_api
import server_access as ssh
from adapters import Failure


class Routes(unittest.TestCase):
    def setUp(self):
        self.host=dict(agentPaired=True,agentBinding='abc',accessMode='agent',
                       sshChecked=1,agentPermissions=['terminal','tunnels'])

    @patch('server_access.direct')
    @patch('agent_gateway.acquire')
    def test_strict(self,agent,direct):
        for scope in ('verify','terminal','tunnels'):
            self.assertIs(ssh.connection('s',self.host,scope),agent.return_value)
            agent.assert_called_with('s',self.host,scope)
        with self.assertRaisesRegex(Failure,'agentDenied'):
            ssh.connection('s',self.host,'reboot')
        agent.side_effect=Failure('agentOffline')
        with self.assertRaisesRegex(Failure,'agentOffline'):
            ssh.connection('s',self.host,'terminal')
        direct.assert_not_called()

    @patch('server_access.direct')
    @patch('agent_gateway.acquire')
    def test_auto(self,agent,direct):
        self.host.update(accessMode='auto')
        agent.side_effect=Failure('agentOffline')
        self.assertIs(ssh.connection('s',self.host,'terminal'),direct.return_value)
        direct.reset_mock()
        agent.side_effect=Failure('keyChanged')
        with self.assertRaisesRegex(Failure,'keyChanged'):
            ssh.connection('s',self.host,'terminal')
        agent.side_effect=Failure('agentOffline')
        self.host.pop('sshChecked')
        with self.assertRaisesRegex(Failure,'agentOffline'):
            ssh.connection('s',self.host,'terminal')
        direct.assert_not_called()
        self.host.update(accessMode='ssh')
        agent.reset_mock()
        ssh.connection('s',self.host,'terminal')
        agent.assert_not_called()

    @patch('monitoring.snapshot',return_value={})
    @patch('agent_api.snapshot')
    def test_metrics(self,agent,direct):
        hosts={'a':self.host,'b':dict(self.host,accessMode='auto'),'c':dict(self.host,accessMode='ssh')}
        agent.side_effect=lambda db,state,out:out.update(a={'status':'offline'},b={'status':'offline'})
        result=agent_api.monitor(None,None,dict(servers=hosts),{'ssh:b':'token'},True)
        self.assertEqual(set(direct.call_args.args[1]['servers']),{'b','c'})
        self.assertEqual(result['a']['status'],'offline')

    @patch('server_access.open_session')
    @patch('agent_gateway.acquire')
    def test_native_fallback_only_before_dispatch(self,acquire,legacy):
        from unittest.mock import MagicMock
        host=dict(self.host,agentTunnels=True,address='192.0.2.1')
        def dispatch():
            return ssh.tunnel_session('.', 's',host,{'ssh:s':'fixture'},None,False,None,monitor)
        monitor=MagicMock()
        acquire.side_effect=Failure('agentOffline')
        with self.assertRaisesRegex(Failure,'agentOffline'):
            dispatch()
        legacy.assert_not_called()
        host.update(accessMode='auto')
        dispatch()
        self.assertEqual(legacy.call_args.args[2]['accessMode'],'ssh')
        legacy.reset_mock()
        acquire.side_effect=None
        acquire.return_value.getpeername.return_value=('192.0.2.2',0)
        with self.assertRaisesRegex(Failure,'linkIP'):
            dispatch()
        monitor.assert_not_called()
        acquire.return_value.getpeername.return_value=('192.0.2.1',0)
        monitor.side_effect=OSError()
        with self.assertRaisesRegex(Failure,'agentOffline'):
            dispatch()
        monitor.assert_called_once()
        legacy.assert_not_called()

    def test_agent_rejects_unpinned_engines(self):
        import io,json,engine_install
        from pathlib import Path
        for data in [['lightnet-link',50,'b'*64,''],['lightnet-link',50,'a'*64,'https://example.test/other']]:
            with self.assertRaises(ValueError):
                engine_install.install_core(Path('/unused'),io.BytesIO(json.dumps(data).encode()),pins={'lightnet-link':'a'*64})
