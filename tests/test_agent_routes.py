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
