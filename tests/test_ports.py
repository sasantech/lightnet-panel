import unittest
from inventory import profile, port_conflicts, tunnel_bindings


class Ports(unittest.TestCase):
    def setUp(self):
        self.hosts={k:dict(address=v) for k,v in zip('abcx',('8.8.8.8','1.1.1.1','9.9.9.9','8.8.8.8'))}
        self.base=dict(source='a',destination='b',kind='Lightnet',transport='tcp-smux',
                       direction='reverse',port=46123,portForward='8081-8083')
        self.owner=dict(self.cfg(),name='Primary',status='running')

    def cfg(self,**changes):
        return profile({**self.base,**changes}, self.hosts)

    def match(self,**changes):
        return port_conflicts(self.cfg(**changes),self.hosts,{'first':self.owner})

    def test_sibling_reverse_and_alias(self):
        hits=self.match(kind='Backpack',transport='tcpmux',source='x',destination='c',
                        portForward='8081,8082,8083,8084,8085')
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]['ports'],[8081,8082,8083,46123])
        self.assertEqual(hits[0]['name'],'Primary')
        self.assertEqual(hits[0]['endpoints'],['8.8.8.8','1.1.1.1'])
        self.assertFalse(self.match(source='c'))

    def test_listener_against_forward_and_targets(self):
        self.assertEqual(self.match(port=8082,portForward='46123=9000')[0]['ports'],[8082,46123])
        self.assertFalse(self.match(port=47000,portForward='8800-8802=8081-8083'))
        self.assertEqual(self.match(port=47000,portForward='8080-8082=9000-9002')[0]['ports'],[8081,8082])

    def test_transport(self):
        self.assertFalse(self.match(transport='quic',portForward='9000'))
        self.assertEqual(self.match(transport='quic')[0]['ports'],[8081,8082,8083])
        self.assertFalse(self.match(kind='Backpack',transport='udp'))
        self.assertTrue(self.match(source='b',destination='a',direction='direct',transport='tun',ipxProfile='tcp'))
        self.assertFalse(self.match(transport='tun',ipxProfile='gre',direction='direct'))
        for mode in ('awg','masque','fou-gre','gue-ipip','sni','xdi','sit','ip6gre'):
            extra=dict(visionDomain='example.com') if mode=='sni' else {}
            if mode=='sit':
                extra.update(tunLocal='fd00::1',tunRemote='fd00::2')
            cfg=self.cfg(kind='Backpack',direction='direct',transport='tun',ipxProfile=mode,**extra)
            bindings=tunnel_bindings(cfg,self.hosts)
            expected=0 if mode in ('xdi','sit','ip6gre') else 2 if mode in ('fou-gre','gue-ipip') else 1
            self.assertEqual(len(bindings),expected)
            if expected:
                self.assertIn(('1.1.1.1','TCP' if mode=='sni' else 'UDP',46123),bindings)

    def test_state_and_pending_reservation(self):
        self.owner.update(status='stopped')
        self.assertTrue(self.match()[0]['stopped'])
        self.owner.update(status='changing',pendingProfile=self.cfg(port=49000,portForward='9000'))
        self.assertEqual(self.match(port=49000,portForward='9000')[0]['ports'],[9000,49000])
        self.assertFalse(self.match()[0]['stopped'])
        self.assertFalse(port_conflicts(self.cfg(),self.hosts,{'first':self.owner},'first'))
