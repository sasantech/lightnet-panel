import json
import unittest
from unittest.mock import MagicMock,patch

import tunnel_logs as logs
from adapters import Failure


class Journal(unittest.TestCase):
    def test_scoped_stream(self):
        key='b'*24
        v=dict(kind='Lightnet',transport='tcp')
        unit=logs.unit_name(key,v)
        with self.assertRaises(Failure):
            logs.unit_name(key+'*',v)
        stream=MagicMock()
        channel=stream.open_session.return_value.__enter__.return_value
        data=b''.join((json.dumps(dict(MESSAGE=m,__REALTIME_TIMESTAMP='12000'))+'\n').encode()
                      for m in ['Started','token=confidential'])
        channel.recv.side_effect=[data[:10],data[10:],b'']
        item=dict(expires=float('inf'),rows=[])
        def session(*args,monitor):
            monitor(stream,None)
        with patch.object(logs.ssh,'open_session',side_effect=session):
            logs.follow('', 'sid', {},'fixture',unit,item)
        self.assertTrue(channel.exec_command.call_args.args[0].endswith(' lightnet-link@'+key+'.service'))
        self.assertEqual(item['rows'],[[12,'Started'],[12,'[redacted]']])
        self.assertFalse(item['running'])

    def test_skip_sample(self):
        key='c'*24
        state=dict(servers={'x':dict(sample=True,sshChecked=1),'y':{}},accounts={},
                   tunnels={key:dict(kind='Lightnet',transport='tcp',source='x',destination='y')})
        with patch.object(logs._pool,'submit') as submit:
            result=logs.snapshot('',state,{'ssh:x':'fixture'},key)
            self.assertEqual(result['source']['status'],'unverified')
            submit.assert_not_called()
