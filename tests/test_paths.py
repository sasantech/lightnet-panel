import json
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch
import path_test as probe


class Paths(unittest.TestCase):
    def test_trial_memory_target(self):
        import bench_worker as worker
        self.assertEqual(worker.performance_env('auto'),{})
        for preset,limit in [('balance',64),('turbo',128),('aggressive',192)]:
            self.assertEqual(worker.performance_env(preset),{'GOMEMLIMIT':f'{limit}MiB'})
        with self.assertRaises(worker.BenchError):
            worker.performance_env('unknown')

    def test_loopback(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=str(sock.getsockname()[1])
        args=[port,'a'*48]
        with subprocess.Popen([sys.executable,'-c',probe.RECEIVER,*args],stdout=subprocess.PIPE) as receiver:
            self.assertEqual(receiver.stdout.readline(),b'ready\n')
            raw=subprocess.check_output([sys.executable,'-c',probe.CLIENT,*args],timeout=10)
            ms,speed=json.loads(raw)
            self.assertGreaterEqual(ms,0)
            self.assertGreater(speed,0)
            self.assertEqual(receiver.wait(timeout=3),0)

    def test_validation(self):
        pair=dict(source='a',destination='b')
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},
                   tunnels={'t':dict(**pair,kind='Backpack',forward=8080)})
        with patch.object(probe.ssh,'open_session') as connect:
            with self.assertRaises(probe.Failure):
                probe.measure('',state,{},dict(source='b',destination='a',id='t'))
            state['servers']['a']['sshChecked']=None
            with self.assertRaises(probe.Failure):
                probe.measure('',state,{},pair)
            connect.assert_not_called()

    def test_guard(self):
        pair=dict(source='a',destination='b',trial='backpack:tcp')
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        with patch.object(probe.ssh,'open_session') as connect:
            with patch.dict(probe.os.environ,LIGHTNET_TEMP_TESTS='0'):
                with self.assertRaisesRegex(probe.Failure,'testsOff'):
                    probe.measure('',state,{},pair)
            with patch.dict(probe.os.environ,LIGHTNET_TEMP_TESTS='1'):
                with self.assertRaisesRegex(probe.Failure,'invalid'):
                    probe.measure('',state,{},dict(pair,trial='backpack:unknown'))
            connect.assert_not_called()

    def test_path_address_validation(self):
        for value,version in [('::1',6),('10.0.0.1',4),('example.com',4),('8.8.8.8',6),('ff02::1',6),('fe80::1%eth0',6)]:
            with self.assertRaisesRegex(probe.Failure,'testAddress'):
                probe.public_address(value,version)
        with patch.object(probe,'interface_addresses',return_value={'4':'8.8.8.8'}),patch.object(probe,'start') as start:
            with self.assertRaisesRegex(probe.Failure,'testAddress'):
                probe.selected_pair('a','b','reverse',4,'1.1.1.1')
            start.assert_not_called()

    def test_path_guard_address_family(self):
        import bench_worker as worker
        with patch.object(worker.shutil,'which',return_value='/usr/sbin/ip6tables') as tool,patch.object(
                worker.socket,'socket') as sock,patch.object(worker.subprocess,'run') as command:
            command.return_value.returncode=0
            with worker.peer_only('2606:4700:4700::1111','2001:4860:4860::8888',46123,'tcp'):
                self.assertEqual(tool.call_args.args[0],'ip6tables')
                self.assertEqual(sock.call_args.args[0],socket.AF_INET6)
            ops=[call.args[0][3] for call in command.call_args_list]
            self.assertEqual(ops,['-I','-I','-C','-C','-D','-D'])

    def test_address_discovery_does_not_take_test_lock(self):
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        for direction,host in [('direct','b'),('reverse','a')]:
            data=dict(source='a',destination='b',direction=direction,discover=True)
            with probe._lock,patch.object(probe.ssh,'open_session',return_value={'4':'8.8.8.8'}) as visit:
                self.assertEqual(probe.measure('',state,{},data),{'4':'8.8.8.8'})
                self.assertEqual(visit.call_args.args[1],host)

    def test_ssh_failure_identifies_endpoint(self):
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        for failed in 'ab':
            def visit(directory,sid,*args,monitor):
                if sid==failed:
                    raise probe.Failure('sshFailed')
                return monitor(None,None)
            with patch.object(probe.ssh,'open_session',side_effect=visit):
                with self.assertRaisesRegex(probe.Failure,'sshFailed') as caught:
                    probe.measure('',state,{},dict(source='a',destination='b'))
                self.assertEqual(caught.exception.server_id,failed)

    def test_source_address_mismatch(self):
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        data=dict(source='a',destination='b',pathVersion=4,sourceAddress='8.8.8.8')
        def visit(*args,monitor):
            return monitor(None,None)
        with patch.object(probe.ssh,'open_session',side_effect=visit) as connect, patch.object(
                probe,'selected_pair',return_value=('1.1.1.1','9.9.9.9')):
            with self.assertRaisesRegex(probe.Failure,'testAddress'):
                probe.measure('',state,{},dict(data,direction='reverse',pathAddress='1.1.1.1'))
            connect.assert_not_called()
            with self.assertRaisesRegex(probe.Failure,'testAddress'):
                probe.measure('',state,{},dict(data,direction='direct'))

    def test_listener_selection(self):
        for direction in ('direct','reverse'):
            for listener,dialer in [('8.8.8.8','1.1.1.1'),('2606:4700:4700::1111','2001:4860:4860::8888')]:
                version=6 if ':' in listener else 4
                reverse=direction=='reverse'
                with patch.object(probe,'start') as start,patch.object(probe,'line',side_effect=[
                        json.dumps({str(version):listener}).encode(),dialer.encode()]):
                    pair=probe.selected_pair('a','b',direction,version,listener)
                    self.assertEqual(pair,(listener,dialer) if reverse else (dialer,listener))
                    self.assertEqual([x.args[0] for x in start.call_args_list],['a','b'] if reverse else ['b','a'])

    def test_ipv6_trial(self):
        import links,tomllib
        addresses=['2606:4700:4700::1111','2001:4860:4860::8888']
        files=links.credentials(dict(kind='Backpack',transport='tcp',direction='reverse',port=46123,forward=20001,target=45001),addresses)
        for side,key,config in zip(('server','client'),('bind_addr','remote_addr'),files):
            self.assertEqual(tomllib.loads(config['backpack.toml'])[side][key],'[2606:4700:4700::1111]:46123')
        with patch.dict(probe.os.environ,LIGHTNET_TEMP_TESTS='1'),patch.object(probe.ssh,'open_session') as visit:
            with self.assertRaises(probe.Failure):
                probe.measure('',dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={}),{},
                              dict(source='a',destination='b',trial='lightnet-link:tcp',direction='reverse',pathVersion=6))
            visit.assert_not_called()

    def test_ports(self):
        for value in (None,'',46123):
            self.assertEqual(probe.selected_port(dict(testPort=value)),46123)
        self.assertEqual(probe.selected_port({}),46123)
        self.assertEqual(probe.selected_port(dict(testPort=47659)),47659)
        for value in (True,1023,65536,'46123',2.4):
            with self.assertRaises(probe.Failure):
                probe.selected_port(dict(testPort=value))

    def test_engine_configs(self):
        import tomllib,inventory,links
        for kind,family in inventory.TUNNEL_CATALOG.items():
            name=family['engine']
            self.assertEqual(set(probe.MODES[name]),set(family['modes'])-{'tun'}-set(family.get('activeOnly',[])))
            for mode in probe.MODES[name]:
                data=dict(kind=kind,transport=mode,visionDomain="site.example",port=46123,forward=22001,target=45001)
                server,client=links.credentials(data,['192.0.2.1','192.0.2.2'])
                if kind=='Lightnet':
                    a,b=[json.loads(c['config.json']) for c in (server,client)]
                    self.assertTrue(a['Source'])
                    self.assertFalse(b['Source'])
                    self.assertEqual((a['Port'],b['Port']),(22001,45001))
                    self.assertEqual(a['Mode'],mode)
                    continue
                a,b=[tomllib.loads(c['backpack.toml']) for c in (server,client)]
                if mode in ('native','xhttp','vision'):
                    self.assertEqual(a['server']['transport'],'tcp')
                    helper='naive' if mode=='native' else 'xray'
                    self.assertEqual(a['server'][helper]['listen'],b['client'][helper]['server'])
                    self.assertEqual(a['server']['bind_addr'],b['client']['remote_addr'])
                    continue
                self.assertEqual(a['server']['transport'],mode)
                self.assertEqual(a['server']['ports'],['127.0.0.1:22001=45001'])
                self.assertEqual(b['client']['remote_addr'],'192.0.2.1:46123')
                self.assertEqual(a['server']['token'],b['client']['token'])

    def test_unified_tun_choices(self):
        import inventory,bench_worker
        self.assertEqual(set(probe.MODES),{'backpack','lightnet-link'})
        self.assertEqual(set(bench_worker.ENGINES),set(probe.MODES))
        servers={'a':dict(address='192.0.2.1'),'b':dict(address='192.0.2.2')}
        data=dict(kind='Lightnet',source='a',destination='b',port=46123,transport='tun',
                  tunLocal='10.77.1.1',tunRemote='10.77.1.2',mtu=1370)
        for option in inventory.IPX_PROFILES:
            cfg=inventory.profile(dict(data,ipxProfile=option),servers)
            self.assertEqual(cfg['ipxProfile'],option)
            self.assertEqual(cfg['kind'],'Lightnet' if option in ('udp','gre','ipip','tcp') else 'Backhaul')
            self.assertEqual(inventory.profile(cfg,servers)['mtu'],1370)
        for bad in (dict(tunLocal='10.77.1.2'),dict(tunRemote='127.0.0.1'),dict(mtu=99999),dict(ipxProfile='other')):
            with self.assertRaises(probe.Failure):
                inventory.profile(dict(data,**bad),servers)

    def test_independent_tun(self):
        import inventory,links
        servers={'a':dict(address='192.0.2.1'),'b':dict(address='192.0.2.2')}
        data=dict(kind='Lightnet',source='a',destination='b',port=46123,transport='tun',
                  tunLocal='10.77.1.1',tunRemote='10.77.1.2',mtu=1390)
        cfg=inventory.profile(data,servers)
        self.assertNotIn('forward',cfg)
        src,dst=[json.loads(x['config.json']) for x in links.credentials(cfg,['192.0.2.1','192.0.2.2'])]
        self.assertEqual(src['Inner'],dst['Other'])
        self.assertEqual(src['Other'],dst['Inner'])
        self.assertEqual(src['MTU'],1390)
        self.assertEqual(dst['Mode'],'tun')

    def test_temporary_tun_catalog(self):
        import io, inventory
        from unittest.mock import Mock,MagicMock
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        for family in inventory.TUNNEL_CATALOG.values():
            for carrier in family['ipx']:
                addresses=['2606:4700:4700::1111','2001:4860:4860::8888'] if carrier=='ip6gre' else ['8.8.8.8','1.1.1.1']
                def visit(directory,sid,server,tokens,*args,monitor):
                    sock=Mock()
                    sock.getpeername.return_value=(addresses['ab'.index(sid)],22)
                    return monitor(sid,sock)
                pair=dict(source='a',destination='b',trial=family['engine']+':tun/'+carrier,
                          direction='direct',testPort=47521,performance='balance',visionDomain='site.example')
                workers=[Mock(),Mock()]
                with self.subTest(trial=pair['trial']),patch.dict(probe.os.environ,LIGHTNET_TEMP_TESTS='1'),patch.object(
                        probe.ssh,'open_session',side_effect=visit),patch.object(
                        probe,'stage',side_effect=[(w,io.BytesIO(b'started\nready\nclean\n')) for w in workers]) as stage,patch.object(
                        probe,'start',return_value=MagicMock()) as start,patch.object(
                        probe,'line',side_effect=[b'31337',b'[3,12,2.1]']):
                    self.assertEqual(probe.measure('',state,{},pair),dict(ms=3,mbps=12,ping=2.1))
                    left,right=stage.call_args_list
                    self.assertEqual((left.args[1],right.args[1]),('b','a'))
                    meta=left.args[3]['probe']
                    self.assertEqual(meta[1:3],right.args[3]['probe'][2:0:-1])
                    self.assertEqual(meta[-1],carrier)
                    if family['engine']=='lightnet-link':
                        for side in (left,right):
                            cfg=json.loads(side.args[3]['config.json'])
                            self.assertEqual(cfg.get('Performance'),None if carrier in ('gre','ipip') else 'balance')
                    self.assertEqual(left.args[3]['performance'],'balance')
                    self.assertEqual(start.call_args_list[0].args[2],0)
                    self.assertEqual(start.call_args_list[1].args[-3:],(meta[2],meta[1],meta[0]))
                    for w in workers:
                        w.shutdown_write.assert_called_once()
                    self.assertFalse(state['tunnels'])

    def test_temporary_tun_limits(self):
        import bench_worker as worker
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={})
        pair=dict(source='a',destination='b',trial='backpack:tun/awg',direction='direct')
        with patch.object(probe.ssh,'open_session') as visit,patch.dict(probe.os.environ,LIGHTNET_TEMP_TESTS='1'):
            for bad in [dict(direction='reverse'),dict(trial='backpack:tun/unknown'),dict(id='live'),dict(trial='backpack:tun/sni')]:
                with self.assertRaises(probe.Failure):
                    probe.measure('',state,{},dict(pair,**bad))
            visit.assert_not_called()
        with patch.object(worker.os,'geteuid',return_value=0),patch.object(worker.shutil,'which',return_value='tool'),patch.object(
                worker,'net_json',return_value=[dict(ifname='ln46123')]),patch.object(worker,'tun_command') as command:
            with self.assertRaisesRegex(worker.BenchError,'tunConflict'):
                worker.tun_preflight('ln46123','10.2.3.1','10.2.3.2','8.8.8.8','1.1.1.1','tcp')
            command.assert_not_called()

    def test_tun_trial_shutdown(self):
        import io
        from unittest.mock import Mock
        for reply,expected in [(b'','cleanup'),(b'portBusy\n','portBusy'),(b'started\ntunCheck\n','tunCheck'),
                               (b'started\nready\ncleanup\n','cleanup')]:
            listener=Mock()
            with self.assertRaisesRegex(probe.Failure,expected),probe.ExitStack() as stack:
                first=stack.enter_context(probe.tun_engine(listener,io.BytesIO(b'started\nready\nclean\n')))
                second=stack.enter_context(probe.tun_engine(Mock(),io.BytesIO(reply)))
                first()
                second()
            listener.shutdown_write.assert_called_once()

    def test_tun_supervisor(self):
        import io,tempfile,bench_worker as worker
        from unittest.mock import Mock
        from types import SimpleNamespace
        cfg={'probe':['ln46123','10.1.1.1','10.1.1.2','8.8.8.8','1.1.1.1','tcp'],
             'config.json':'{}','performance':'turbo'}
        item=dict(ifname='ln46123',ifindex=17,flags=['UP'])
        for replacement in [False,True]:
            with tempfile.TemporaryDirectory() as folder,patch.object(worker,'tun_preflight'),patch.object(
                    worker,'prepare',return_value='/engine'),patch.object(worker,'tun_command',return_value=SimpleNamespace(returncode=0)) as command,patch.object(
                    worker,'net_json',side_effect=[[item],[{'addr_info':[{'local':'10.1.1.1'}]}],
                    [dict(item,ifindex=21 if replacement else 17)],[]]),patch.object(worker.signal,'alarm'),patch.object(worker.signal,'signal'),patch.object(
                    worker.sys,'stdin',Mock(buffer=io.BytesIO(b'run\n'))),patch.object(worker.select,'select'),patch.object(worker.socket,'socket'):
                if replacement:
                    with self.assertRaisesRegex(worker.BenchError,'cleanup'):
                        worker.tun_trial('lightnet-link',cfg,None,folder)
                else:
                    worker.tun_trial('lightnet-link',cfg,None,folder)
                commands=[call.args[0] for call in command.call_args_list]
                self.assertIn('--setenv=GOMEMLIMIT=128MiB',commands[0])
                self.assertEqual(commands[1][:2],['systemctl','stop'])
                self.assertEqual(commands[1][2],commands[0][3].split('=',1)[1])
                self.assertEqual(['ip','link','del','dev','ln46123'] in commands,not replacement)

    def test_tun_probe(self):
        from unittest.mock import MagicMock
        key='a'*24
        pair=dict(source='a',destination='b',id=key)
        profile=dict(**pair,kind='Lightnet',status='stopped',transport='tun',ipxProfile='gre',port=46123)
        state=dict(servers={k:dict(address=k,sshChecked=123) for k in 'ab'},tunnels={key:profile})
        def visit(directory,sid,server,tokens,*args,monitor):
            return monitor(sid,None)
        with patch.object(probe.ssh,'open_session',side_effect=visit) as connect:
            with self.assertRaises(probe.Failure):
                probe.measure('',state,{},pair)
            connect.assert_not_called()
            profile['status']='running'
            for mode in ('tcp','udp','gre','ipip'):
                profile['ipxProfile']=mode
                dev='ln46123' if mode in ('tcp','udp') else 'ln'+key[:12]
                with patch.object(probe,'start',return_value=MagicMock()) as start, patch.object(
                        probe,'line',side_effect=[b'31337',b'[3,12,2.1]']):
                    self.assertEqual(probe.measure('',state,{},pair),dict(ms=3,mbps=12,ping=2.1))
                    dst,src=start.call_args_list
                    self.assertEqual(dst.args[2],0)
                    self.assertEqual(src.args[2],31337)
                    self.assertEqual(dst.args[4:],('10.77.1.2','10.77.1.1',dev))
                    self.assertEqual(src.args[4:],('10.77.1.1','10.77.1.2',dev))
            for mode in ('icmp','bip'):
                profile['ipxProfile']=mode
                with self.assertRaises(probe.Failure):
                    probe.measure('',state,{},pair)

    def test_reverse(self):
        import inventory,links
        servers={'a':dict(address='192.0.2.1'),'b':dict(address='192.0.2.2')}
        data=dict(kind='Lightnet',source='a',destination='b',port=46123,forward=8000,target=9090,transport='tcp')
        self.assertEqual(inventory.profile(data,servers)['direction'],'direct')
        for mode in inventory.LIGHTNET_MODES:
            cfg=inventory.profile(dict(data,direction='reverse',transport=mode),servers)
            a,b=[json.loads(c['config.json']) for c in links.credentials(cfg,['192.0.2.1','192.0.2.2'])]
            self.assertEqual((a['Source'],b['Source']),(False,True))
            self.assertEqual((a['Port'],b['Port']),(8000,9090))
            self.assertTrue(a['Reverse'] and b['Reverse'])
            self.assertEqual(a['Address'],b['Address'])
            self.assertEqual(b['Address'],'192.0.2.1:46123')
        for bad in (dict(direction='auto'),dict(kind='Backpack',direction='direct'),dict(direction='reverse',forward=46123)):
            with self.assertRaises(probe.Failure):
                inventory.profile(dict(data,**bad),servers)
        with patch.object(probe,'stage',return_value=(None,None)) as stage, patch.object(probe,'engine'):
            for direct in (True,False):
                with probe.ExitStack() as stack:
                    probe.temporary(stack,'src','dst','192.0.2.1',20000,'lightnet-link','quic',45000,
                                    '192.0.2.2',direction='direct' if direct else 'reverse',performance='balance')
                first,second=stage.call_args_list[-2:]
                for side in (first,second):
                    self.assertEqual(side.args[3]['performance'],'balance')
                    self.assertEqual(json.loads(side.args[3]['config.json'])['Performance'],'balance')
                self.assertEqual(first.args[1],'dst' if direct else 'src')
                self.assertEqual(first.args[-1],['192.0.2.2','192.0.2.1',46123,'udp'] if direct else
                                 ['192.0.2.1','192.0.2.2',46123,'udp'])
                self.assertIsNone(second.args[-1])

    def test_multi_forward(self):
        import inventory
        parse=lambda s: inventory.forward_pairs(dict(portForward=s))
        self.assertEqual(parse('8080, 8081، 8082 = 9090,9100-9101,9200-9201=9300-9301'),
            [(8080,8080),(8081,8081),(8082,9090),(9100,9100),(9101,9101),(9200,9300),(9201,9301)])
        for bad in ('','0','65536','8080,','8080=','8081-8080','8000-8003=9000','8080,8079-8081','2000-4000','8080=9090=9999'):
            with self.assertRaises(probe.Failure):
                parse(bad)

    def test_stop_scoped_and_cleanup(self):
        import io
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import Mock
        started=threading.Event()
        client=Mock(closed=False,eof_received=False)
        client.recv_ready.return_value=False
        workers=[Mock(),Mock()]
        def measure(*args):
            with probe.ExitStack() as stack:
                for worker in workers:
                    stack.enter_context(probe.engine(worker,io.BytesIO(b'ready\nclean\n')))
                started.set()
                probe.line(client)
        rid='1'*32
        with patch.object(probe,'measure',measure),ThreadPoolExecutor(1) as pool:
            result=pool.submit(probe.run,'',{}, {},dict(requestId=rid),'mine')
            self.assertTrue(started.wait(2))
            self.assertFalse(probe.cancel('other',rid))
            self.assertFalse(probe.cancel('mine','2'*32))
            self.assertTrue(probe.cancel('mine',rid))
            self.assertEqual(result.result(timeout=2),dict(stopped=True))
            self.assertFalse(probe.cancel('mine',rid))
        for worker in workers:
            worker.shutdown_write.assert_called_once()

    def test_stop_preserves_cleanup_error(self):
        from unittest.mock import Mock
        import io
        rid='a'*32
        def measure(*args):
            with probe.engine(Mock(),io.BytesIO(b'ready\nfailed\n')):
                probe.cancel('mine',rid)
                probe.checkpoint()
        with patch.object(probe,'measure',measure),self.assertRaisesRegex(probe.Failure,'cleanup'):
            probe.run('',{},{},dict(requestId=rid),'mine')
        self.assertFalse(probe.cancel('mine',rid))

    def test_probe_exits_on_control_eof(self):
        with subprocess.Popen([sys.executable,'-c',probe.WATCH+probe.RECEIVER,'0','a'*48],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as receiver:
            self.assertEqual(receiver.stdout.readline(),b'ready\n')
            receiver.stdin.close()
            self.assertEqual(receiver.wait(timeout=2),0)

    def test_public_forward_matrix(self):
        import inventory,links,tomllib
        hosts=['192.0.2.10','192.0.2.20']
        for kind,spec in inventory.TUNNEL_CATALOG.items():
            for mode in spec['modes']:
                if mode=='tun':
                    continue
                args=dict(kind=kind,transport=mode,port=46124,visionDomain='owned.example',
                          portForward='8083,8081,9010-9011=9100-9101')
                for public,key in [(True,'b'*24),(True,None),(False,'b'*24),(None,'b'*24),(None,None)]:
                    with self.subTest(kind=kind,mode=mode,public=public,key=key):
                        cfg=args if public is None else dict(args,publicForward=public)
                        src,dst=links.credentials(cfg,hosts,key)
                        bind=hosts[0] if key else '127.0.0.1'
                        if kind=='Lightnet':
                            self.assertEqual(json.loads(src['config.json']).get('ForwardIP','127.0.0.1'),bind)
                            self.assertNotIn('ForwardIP',json.loads(dst['config.json']))
                        else:
                            server=next(iter(tomllib.loads(src['backpack.toml']).values()))
                            self.assertEqual(server['ports'],[bind+':'+x for x in
                                ('8083=8083','8081=8081','9010=9100','9011=9101')])
                            if mode in ('vision','native','xhttp'):
                                self.assertTrue(server['bind_addr'].startswith('127.0.0.1:'))

    def test_existing_stealth_restart_without_save(self):
        import links,tomllib
        servers={k:dict(address=ip,sshChecked=1) for k,ip in [('src','8.8.8.8'),('dst','1.1.1.1')]}
        legacy=dict(kind='Backpack',transport='stealth',direction='reverse',
                    source='src',destination='dst',port=46124,forward=8083,target=8083,
                    portForward='8083, 8081',status='running')
        started={}
        def remote(directory,hosts,tokens,sid,action,key,files):
            if action=='start':
                started[sid]=tomllib.loads(files['backpack.toml'])
                return 'running'
            return 'stopped'
        with patch.object(links,'release',return_value={}),patch.object(links,'remote',side_effect=remote):
            result=links.operate('',servers,{},legacy,'a'*24,'restart',lambda _:True,lambda:None)
        self.assertEqual(result['status'],'running')
        self.assertTrue(legacy['publicForward'])
        self.assertEqual(started['src']['server']['ports'],['8.8.8.8:8083=8083','8.8.8.8:8081=8081'])
        self.assertEqual(started['dst']['client']['remote_addr'],'8.8.8.8:46124')

class BackpackPerformance(unittest.TestCase):
    def pair(self,mode,preset):
        import links,tomllib
        cfg=dict(kind='Backpack',transport=mode,port=46123,forward=21000,target=22000,
                 performance=preset,visionDomain='site.example')
        return [tomllib.loads(f['backpack.toml'])[side] for f,side in zip(
            links.credentials(cfg,['192.0.2.1','192.0.2.2'],'a'*24),('server','client'))]

    def test_reverse_presets(self):
        import bench_worker
        for i,preset in enumerate(('balance','turbo','aggressive')):
            self.assertEqual(bench_worker.performance_env(preset,'backpack'),{})
            for mode in ('tcp','ws','wss','vision','native','xhttp'):
                server,client=self.pair(mode,preset)
                self.assertEqual(server['channel_size'],(1024,2048,4096)[i])
                self.assertEqual(client['connection_pool'],(4,8,32)[i])
                self.assertNotIn('mux_session',client)
                self.assertNotIn('so_rcvbuf',server)
            for mode in ('tcpmux','wsmux','wssmux','kcp','pck','xdi'):
                server,client=self.pair(mode,preset)
                plain=mode.endswith('mux')
                self.assertEqual(server['mux_con'],client['mux_session'])
                self.assertEqual(client['mux_session'],((8,8,4) if plain else (4,8,16))[i])
                for side in (server,client):
                    self.assertEqual(side['preset'],preset)
                    self.assertEqual(side['mux_version'],1 if plain else 2)
                    if not plain:
                        self.assertEqual(side['kcp_parityshards'],2+i)
                        self.assertEqual(side['kcp_sndwnd'],512<<i)
            server,client=self.pair('quic',preset)
            self.assertEqual(client['connection_pool'],(4,16,32)[i])
            self.assertEqual(server['so_sndbuf'],(4,8,32)[i]<<20)
        for side in self.pair('kcp','auto'):
            self.assertNotIn('preset',side)
            self.assertNotIn('kcp_sndwnd',side)

    def test_benchmark_and_saved_profile_match(self):
        import tomllib
        with patch.object(probe,'stage',return_value=(None,None)) as stage, patch.object(probe,'engine'):
            with probe.ExitStack() as stack:
                probe.temporary(stack,'src','dst','192.0.2.1',21000,'backpack','kcp',22000,
                                '192.0.2.2',performance='aggressive')
            for call,key,expected in zip(stage.call_args_list,('server','client'),self.pair('kcp','aggressive')):
                actual=tomllib.loads(call.args[3]['backpack.toml'])[key]
                for field in ('token','ports','bind_addr','remote_addr'):
                    actual.pop(field,None)
                    expected.pop(field,None)
                self.assertEqual(actual,expected)
