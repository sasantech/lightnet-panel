import json
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tests import test_panel
from app import app,connect,init,setup
from live_status import LiveStatus,identities,STALE


class StatusTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory=folder.name
        self.live=LiveStatus(self.directory,connect)
        self.state=dict(accounts={},servers={
            sid:dict(label=sid,address=address,country=code,region='',provider='Manual',status='unknown',
                     sshChecked=12,sshPort=22,sshUser='tester')
            for sid,code,address in [('a','IR','192.0.2.1'),('b','DE','192.0.2.2')]},
            tunnels={'a'*24:dict(kind='Lightnet',source='a',destination='b',transport='tcp',
                                status='running',port=46123,forward=8000,target=8080)})
        self.tokens={'ssh:a':'test-token-a','ssh:b':'test-token-b'}
        self.keys=identities(self.state,self.tokens)
        self.now=int(time.time())

    def publish(self,up,stamp):
        self.live.merge(self.keys,{k:dict(status='online' if up else 'offline',checked=stamp,uptime=100)
                                   for k in ('a','b')},{'a'*24:dict(status='running' if up else 'partial',checked=stamp)})

    def test_persistence(self):
        self.publish(True,self.now-10)
        self.live.save()
        self.assertNotIn('test-token',self.live.path.read_text())
        self.live=LiveStatus(self.directory,connect)
        self.live.merge(self.keys,{'a':dict(status='pending')},{'a'*24:dict(status='connecting')})
        self.assertEqual(self.live.view()['servers']['a']['status'],'online')
        self.assertEqual(self.live.view()['links']['a'*24]['status'],'running')
        for _ in range(3):
            self.publish(False,self.now-5)
            self.assertEqual(self.live.view()['servers']['a']['status'],'online')
            self.assertEqual(self.live.view()['links']['a'*24]['status'],'running')
        self.publish(False,self.now)
        self.assertEqual(self.live.view()['servers']['a']['status'],'offline')
        self.assertEqual(self.live.view()['links']['a'*24]['status'],'partial')
        self.publish(True,self.now)
        self.assertEqual(self.live.view()['servers']['a']['status'],'online')
        with patch('live_status.time.time',return_value=self.now+STALE+1):
            self.assertEqual(self.live.view()['servers']['a']['status'],'stale')
            self.assertEqual(self.live.view()['links']['a'*24]['status'],'stale')
        self.tokens['ssh:a']='other'
        fresh=self.live.view(identities(self.state,self.tokens))
        self.assertNotIn('a',fresh['servers'])
        self.assertFalse(fresh['links'])

    def test_browser_stream(self):
        with patch.dict(app.config,DATA=self.directory,SSH_ENABLED=True),patch.dict(app.extensions,live_status=self.live):
            init()
            password=test_panel.secrets.token_urlsafe()
            self.assertEqual(app.test_cli_runner().invoke(setup,input=(password+'\n')*2).exit_code,0)
            with connect() as db:
                state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
                state.update(self.state)
                db.executemany("update config set v=? where k=?",[(json.dumps(state),'state'),(json.dumps(self.tokens),'tokens')])
            self.assertEqual(app.test_client().get('/api/live').status_code,401)
            self.publish(True,self.now-10)
            server=test_panel.make_server('127.0.0.1',0,app,threaded=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with test_panel.sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
                    page=browser.new_page()
                    page.set_default_timeout(5000)
                    errors=[]
                    page.on('pageerror',lambda e: errors.append(str(e)))
                    page.goto(f'http://127.0.0.1:{server.server_port}')
                    page.fill('[name=username]','admin')
                    page.fill('[name=password]',password)
                    page.click('#login button[type=submit]')
                    page.wait_for_selector('.server-identity .online',state='attached')
                    page.reload()
                    page.wait_for_selector('.server-identity .online',state='attached')
                    page.wait_for_selector('.tunnel-light.up',state='attached')
                    page.wait_for_selector('.graph-edge.up',state='attached')
                    self.publish(False,self.now-5)
                    self.publish(False,self.now)
                    page.wait_for_selector('.server-identity .offline',state='attached')
                    page.wait_for_selector('.tunnel-light.down',state='attached')
                    page.wait_for_selector('.graph-edge.down',state='attached')
                    self.publish(True,self.now)
                    page.wait_for_selector('.graph-edge.up',state='attached')
                    self.live.merge(self.keys,{}, {'a'*24:dict(status='running',checked=self.now+1,
                        rate=[12.5,4.25],ping=42.5,measurement='TCP',totals=[8192,4096])})
                    page.wait_for_selector('.traffic-overview bdi:text("12.5")',state='attached')
                    self.assertEqual(page.locator('nav a[href="#monitoring"],nav a[href="#automation"]').count(),0)
                    page.click('nav a[href="#tunnels"]')
                    page.click('.tunnel-tabs a[href="#monitoring"]')
                    page.wait_for_selector('[data-view=monitoring] bdi:text("42.5")')
                    page.click('[data-view=monitoring] button')
                    page.wait_for_selector('.pulse-detail svg')
                    page.keyboard.press('Escape')
                    page.click('.tunnel-tabs a[href="#automation"]')
                    page.click('[data-view=automation] button')
                    page.check('#modal [name=enabled]')
                    page.fill('#modal [name=limit]','4')
                    page.click('#modal form .window-actions button.primary')
                    page.wait_for_selector('[data-view=automation] bdi:text("0 / 4")')
                    self.assertFalse(errors,errors)
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()
        init()
