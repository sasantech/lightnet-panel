import unittest
from unittest.mock import patch
import adapters
import cloud_ops
from vm_cloud import DOPRAX, MANAGE

UID='187030b1-dd8d-4a50-95bb-7dd0ca4acf1c'


def fixture(url,token,method='GET',body=None,**params):
    if method!='GET':
        raise AssertionError('Unexpected write')
    responses={
        '/projects':[dict(hash='project',name='Test Project')],
        '/projects/project/servers':[dict(hash='vm',name='fixture',status='running',password='private',
            location=dict(id=1,name='Berlin',country='DE'),ips=[dict(ip='192.0.2.3')])],
        '/servers/locations':[dict(id=1,name='Berlin',country='DE')],
        '/servers/plans/1':[dict(id=2,name='Micro',cpu=1)],
        '/servers/os_images':[dict(id=3,name='Ubuntu')],
        '/v2/services/instances/list/':[dict(service_id=UID)],
        '/v2/services/instances/'+UID+'/':dict(service=dict(service_id=UID,name='fixture',status='running'),
                                              access=dict(public_ipv4='192.0.2.4',password='private')),
        '/v3/catalogue/plans/':[dict(plan='P1',locations=[dict(name='Poland',code='provm_1')],
                                    monthly_price='7.950',currency='USD',cpu=1)]
    }
    for provider in (MANAGE,DOPRAX):
        root=adapters.providers[provider].url
        if url.startswith(root+'/'):
            return dict(success=True,data=responses[url[len(root):]])
    raise AssertionError('Unexpected API origin')


class VMCloud(unittest.TestCase):
    def test_legacy_doprax_reader(self):
        import provision
        rows={UID:dict(name='fixture')}
        with patch('provider_bridge.fetch',side_effect=[adapters.Failure('invalid'),rows]) as fetch:
            self.assertEqual(provision.manage_import('sock','example',[UID],DOPRAX),(rows,{}))
            fetch.assert_called_with('sock',DOPRAX,'example')

    def test_inventory_and_catalog(self):
        for provider,rid,code in [(MANAGE,'project.vm','DE'),(DOPRAX,UID,'PL')]:
            with patch('adapters.call',side_effect=fixture):
                rows=adapters.inventory(provider,'example')
                self.assertNotIn('private',str(rows))
                self.assertEqual(rows[rid]['name'],'fixture')
                catalog=cloud_ops.request(provider,'example',dict(cmd='catalog'))
                self.assertEqual(list(catalog['countries'].values()),[code])
                self.assertEqual(len(catalog['plans']),1)

    def test_manage_rate(self):
        from vm_cloud import manage_rate
        def rate(primary,alternate):
            return manage_rate(dict(a=primary,b=alternate),'a','b')
        self.assertEqual(rate(None,' 710,000 '),'710000')
        self.assertEqual(rate('',1181),1181)
        self.assertEqual(rate(0,1181),0)
        self.assertIsNone(rate('unknown',None))

    def test_manage_indexed_catalog(self):
        def indexed(url,*args,**kwargs):
            if url.endswith('/servers/locations'):
                return {'5':dict(id=1,name='Berlin')}
            if url.endswith('/servers/plans/1'):
                return {'2':dict(id=20,name='SF-1',price_per_month=710000,price_per_hour=1181,
                                 params=dict(vcpu=1,ram=1073741824,disk=25))}
            return fixture(url,*args,**kwargs)
        with patch('adapters.call',side_effect=indexed):
            catalog=cloud_ops.request(MANAGE,'example',dict(cmd='catalog'))
        self.assertEqual(catalog['regions'],{'1':'Berlin'})
        self.assertEqual(catalog['plans'],[dict(id='20',name='SF-1',region='1',currency=None,
            vcpus=1,ramGB=1,diskGB=25,monthly=710000,hourly=1181)])

    def test_headers(self):
        for provider,header in [(MANAGE,{'Authorization':'Bearer example','Accept':'application/json'}),
                                (DOPRAX,{'X-API-Key':'example'})]:
            with patch('requests.request') as http:
                http.return_value.status_code=200
                http.return_value.json.return_value=dict(data=[])
                self.assertEqual(adapters.inventory(provider,'example'),{})
                self.assertEqual(http.call_args.kwargs['headers'],header)
                self.assertFalse(http.call_args.kwargs['allow_redirects'])

    def test_operations(self):
        for provider,rid in [(MANAGE,'project.vm'),(DOPRAX,UID)]:
            dop=provider==DOPRAX
            prefix='/v2/services/instances/'+UID+'/'
            with patch('adapters.call') as api:
                def run(cmd,**fields):
                    return cloud_ops.request(provider,'example',dict(cmd=cmd,rid=rid,**fields))
                api.return_value=dict(service_id=UID) if dop else dict(data=dict(hash='vm',password='once'))
                result=run('create',project='project',name='vm-test',plan='P1' if dop else '2',
                           region='provm_1' if dop else '1',image='default' if dop else '3')
                self.assertEqual(result['reference'],rid)
                self.assertEqual(api.call_args.args[2],'POST')
                self.assertEqual(api.call_args.args[3]['plan'],'P1' if dop else 2)
                api.return_value=dict(success=True)
                for cmd,action in [('reboot','reboot' if dop else 'restart'),('shutdown','stop'),('powerOn','start'),('delete','delete')]:
                    self.assertTrue(run(cmd)['accepted'])
                    url,_,method,body=api.call_args.args
                    if dop:
                        self.assertTrue(url.endswith(prefix+'operations/'))
                        self.assertEqual(body['action'],action)
                    elif cmd=='delete':
                        self.assertEqual(method,'DELETE')
                        self.assertTrue(url.endswith('/projects/project/servers/vm'))
                    else:
                        self.assertTrue(url.endswith('/server-action/vm/'+action))
                run('snapshot',name='snap')
                self.assertTrue(api.call_args.args[0].endswith(prefix+'snapshots/' if dop else '/servers/vm/snapshots'))
                api.return_value=dict(data=[dict(name='snap')])
                self.assertEqual(run('copies')[0]['name'],'snap')
                api.return_value=True
                self.assertTrue(run('absent'))
                self.assertTrue(api.call_args.kwargs['check_absent'])
                if not dop:
                    run('resize',plan='4')
                    self.assertEqual(api.call_args.args[3],{'plan':4})
                    run('rebuild',image='5')
                    self.assertEqual(api.call_args.args[3],{'os':5})

    def test_block_invalid(self):
        with patch('adapters.call') as api:
            for provider,cmd,rid in [(MANAGE,'delete','aa.../vm'),(DOPRAX,'delete','123'),
                                     (DOPRAX,'rebuild',UID),(MANAGE,'keys','project.vm')]:
                with self.assertRaises(adapters.Failure):
                    cloud_ops.request(provider,'example',dict(cmd=cmd,rid=rid))
            api.assert_not_called()
