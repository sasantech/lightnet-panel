import unittest
from unittest.mock import patch
import adapters
import cdn_ops


class ArvanRecords(unittest.TestCase):
    def test_lowercase_edit_and_proxy(self):
        for kind,field,before,after in [
            ('a','ip','192.0.2.1','192.0.2.2'),
            ('aaaa','ip','2001:db8::1','2001:db8::2'),
            ('cname','host','origin.example.org.','next.example.org.'),
            ('aname','location','origin.example.org.','next.example.org.'),
            ('txt','text','before','after')]:
            with self.subTest(kind=kind),patch('adapters.call') as api:
                address=field=='ip'
                meta={'weight':100,'port':443,'country':'DE'} if address else (
                    {} if kind=='txt' else {'host_header':'example.org','port':443})
                value=dict(meta,**{field:before})
                original=dict(id='row-1',type=kind,name='@' if kind=='aname' else 'app',
                              value=[value] if address else value,ttl=120,cloud=False,
                              is_protected=False,ip_filter_mode={'count':1},upstream_https='auto')
                api.return_value=dict(data=[original])
                def send(cmd,**args):
                    return cdn_ops.request('ArvanCloud','fixture',dict(cmd=cmd,zone='example.org',**args))
                row,=send('records')
                self.assertEqual(row['type'],kind.upper())
                self.assertEqual(row['content'],before)
                self.assertFalse(row['readonly'])
                self.assertEqual(row['name'],'example.org' if kind=='aname' else 'app.example.org')
                for target,cloud in [(after,False),(before,True),(before,False)]:
                    if kind=='txt' and cloud:
                        continue
                    original['cloud']=not cloud and kind!='txt'
                    record=dict(type=row['type'],name=row['name'],content=target,ttl=120,proxied=cloud)
                    api.reset_mock()
                    preview=send('review',rid=row['id'],record=record)
                    self.assertEqual(preview['old']['content'],before)
                    self.assertTrue(all(len(c.args)==2 for c in api.call_args_list))
                    send('apply',rid=row['id'],record=record,digest=preview['digest'])
                    _,_,method,body=api.call_args.args
                    self.assertEqual(method,'PUT')
                    self.assertEqual(body['cloud'],cloud)
                    self.assertEqual(body['name'],original['name'])
                    expected=dict(meta,**{field:target})
                    self.assertEqual(body['value'],[expected] if address else expected)
                    for key in ['ip_filter_mode','upstream_https']:
                        self.assertEqual(body[key],original[key])

    def test_protected_and_multi(self):
        for kind,value,protected,text in [
            ('ns',dict(host='ns1.example.org.'),True,'ns1.example.org.'),
            ('a',[dict(ip='192.0.2.1')],True,'192.0.2.1'),
            ('a',[dict(ip='192.0.2.1'),dict(ip='192.0.2.2')],False,'192.0.2.1, 192.0.2.2')]:
            row=dict(id='row-1',type=kind,name='@',value=value,is_protected=protected)
            with patch('adapters.call',return_value=dict(data=[row])) as api:
                client=adapters.ArvanDNS('fixture')
                record,=client.records('example.org')
                self.assertTrue(record['readonly'])
                self.assertEqual(record['content'],text)
                with self.assertRaises(adapters.Failure):
                    client.change('example.org','row-1',None,lambda _:True)
                self.assertTrue(all(len(c.args)==2 for c in api.call_args_list))
