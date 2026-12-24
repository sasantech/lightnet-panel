import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
import cloud_ops as cloud
from cloud_ops import H,D,L


class CloudOps(unittest.TestCase):
    def setUp(self):
        self.pub=Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.OpenSSH,PublicFormat.OpenSSH).decode()
        self.page=dict(meta=dict(pagination=dict(next_page=None)),pages=1)
        self.spec=dict(name="vm-one",rid="12",region="de",image="99",key="12",plan="plan-one",public=self.pub)

    def test_management_requests(self):
        for provider in [H,D,L]:
            for cmd in sorted(cloud.WRITES):
                with self.subTest(provider=provider,cmd=cmd),patch('adapters.call') as api:
                    key=dict(id=12,name='vm-one',public_key=self.pub)
                    replies=[dict(id=13,root_pass="sensitive")]
                    if cmd=='deleteKey' or (provider==L and cmd=='create'):
                        replies.insert(0,dict(data=[key],ssh_keys=[key],**self.page))
                    api.side_effect=replies
                    result=cloud.request(provider,'secret',dict(cmd=cmd,**self.spec))
                    if cmd=='rebuild' and provider==L:
                        self.assertEqual(result.pop('initialPassword'),api.call_args.args[3]['root_pass'])
                    self.assertEqual(result,dict(accepted=True,reference=13))
                    url,token,method,body=api.call_args.args
                    root=cloud.ROOT[provider]+(cloud.KEYS if cmd in ('deleteKey','addKey') else cloud.SERVERS)[provider]
                    self.assertTrue(url.startswith(root))
                    self.assertEqual(method,'DELETE' if cmd in ('delete','deleteKey') else 'POST')
                    if method=='DELETE':
                        self.assertEqual(url,root+'/12')
                    if cmd=='create':
                        self.assertEqual(body.get('ssh_keys') or body['authorized_keys'],[self.pub] if provider==L else [12])
                    if cmd=='rebuild':
                        self.assertEqual(url,root+'/12'+{H:'/actions/rebuild',D:'/actions',L:'/rebuild'}[provider])
                        self.assertEqual(body['image'],99 if provider==H else '99')
                        if provider==D:
                            self.assertEqual(body['type'],'rebuild')
                    if cmd=='resize':
                        self.assertIs(body[{H:'upgrade_disk',D:'disk',L:'allow_auto_disk_resize'}[provider]],False)
                    if cmd=='reboot':
                        self.assertEqual(url,root+'/12'+{H:'/actions/reboot',D:'/actions',L:'/reboot'}[provider])

    def test_catalog(self):
        row=dict(id='small',name='small',slug='small',disk=80,memory=4096,vcpus=2,available=True,
                 regions=['fra1'],price_hourly=.01,price_monthly=8,price=dict(monthly=7,hourly=.01),
                 region_prices=[dict(id='de',monthly=8,hourly=.01)])
        hetzner=dict(name='small',disk=80,cores=2,memory=4,prices=[dict(location='de',
                     price_monthly=dict(gross='8'),price_hourly=dict(gross='0.01'))])
        for provider,rows in [
            (H,[dict(locations=[dict(name='de',country='DE',city='Berlin')]),dict(pricing=dict(currency='EUR')),dict(server_types=[hetzner]),dict(images=[])]),
            (D,[dict(sizes=[row]),dict(images=[])]),
            (L,[dict(data=[dict(id='de',label='DE',country='de',capabilities=['Linodes'])]),dict(data=[row]),dict(data=[])])]:
            with patch('adapters.call',side_effect=[dict(r,**self.page) for r in rows]):
                catalog=cloud.request(provider,'secret',dict(cmd='catalog'))
                plan,=catalog['plans']
                self.assertEqual(catalog['countries'][plan['region']],'DE')
                self.assertEqual((float(plan['monthly']),plan['ramGB'],plan['currency']),(8,4,'EUR' if provider==H else 'USD'))

    def test_reject_bad_inputs(self):
        with patch('adapters.call') as api:
            for op in [dict(cmd='delete',rid='../1'),dict(cmd='addKey',name='key',public='private'),dict(cmd='shell')]:
                with self.assertRaises(cloud.Failure):
                    cloud.request(D,'secret',op)
            api.assert_not_called()

    def test_create_without_ssh(self):
        for provider in [H,D,L]:
            with self.subTest(provider=provider),patch('adapters.call') as api:
                api.return_value={H:dict(server=dict(id=42),root_password='initial'),
                                  D:dict(droplet=dict(id=42)),L:dict(id=42)}[provider]
                result=cloud.request(provider,'secret',dict(cmd='create',name='test-one',region='de',image='99',plan='small'))
                self.assertEqual(result['reference'],42)
                self.assertEqual(api.call_count,1)
                body=api.call_args.args[3]
                self.assertFalse(set(body) & {'ssh_keys','authorized_keys','user_data'})
                if provider==H:
                    self.assertEqual(result['initialPassword'],'initial')
                elif provider==L:
                    self.assertEqual(result['initialPassword'],body['root_pass'])
                    self.assertGreaterEqual(len(body['root_pass']),24)
                else:
                    self.assertNotIn('initialPassword',result)

    def test_delete_confirmation(self):
        with patch('requests.request') as http:
            for provider in [H,D,L]:
                for status in (200,404,403,500):
                    http.return_value.status_code=status
                    operation=dict(cmd='absent',rid='45')
                    if status in (403,500):
                        with self.assertRaises(cloud.Failure):
                            cloud.request(provider,'test',operation)
                    else:
                        self.assertIs(cloud.request(provider,'test',operation),status==404)
                    self.assertEqual(http.call_args.args,('GET',cloud.ROOT[provider]+cloud.SERVERS[provider]+'/45'))
