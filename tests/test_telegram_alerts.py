import json
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

from tests import test_panel
from app import app,connect,init,setup
import provider_bridge
import telegram_alerts as alerts
from adapters import Failure


class Alerts(unittest.TestCase):
    def setUp(self):
        self.tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(app.config,DATA=self.tmp,PROVIDER_SOCKET='/fake',SSH_ENABLED=True))
        self.addCleanup(setattr,app,'secret_key',app.secret_key)
        init()
        self.token='12345678:'+secrets.token_urlsafe(27)
        self.cfg=dict(botToken=self.token,chat='-10012345',enabled=True,servers=True,tunnels=True,recovery=True)
        self.state=dict(settings={},servers={'a':dict(label='Tehran',sshChecked=123),'b':dict(label='Berlin',sshChecked=1)},
                        tunnels={'t':dict(kind='Lightnet',source='a',destination='b',port=443,transport='tcp')})

    def test_transitions(self):
        with connect() as db:
            alerts.configure(db,self.tmp,self.cfg)
            def observe(server,tunnel):
                alerts.observe(db,self.state,dict(servers={'a':dict(status=server)},links={'t':dict(status=tunnel)}))
            observe('online','running')
            observe('pending','unknown')
            observe('sshFailed','partial')
            observe('offline','partial')
            alerts.recovery_event(db,self.state,'t','queued')
            alerts.recovery_event(db,self.state,'t','skipped')
            alerts.recovery_event(db,self.state,'t','failed')
        with connect() as db:
            observe('offline','partial')
            observe('online','running')
            messages=[row[0] for row in db.execute('select body from telegram_queue order by id')]
            self.assertEqual(len(messages),6)
            for msg,word in zip(messages,['Server disconnected','Tunnel disconnected','start requested','failed','Server connected','Tunnel connected']):
                self.assertIn(word,msg)
                self.assertNotIn(self.token,msg)
            self.assertNotIn(self.token,str(db.execute('select * from config').fetchall()))
            self.assertNotIn(self.token,str(alerts.public(alerts.load(db))))
            alerts.configure(db,self.tmp,dict(self.cfg,servers=False,botToken=''))
            observe('online','running')
            observe('offline','running')
            self.assertEqual(db.execute('select count(*) from telegram_queue').fetchone()[0],0)
            alerts.clear(db)
            self.assertFalse(alerts.load(db))

    def test_bridge_and_retry(self):
        with connect() as db:
            alerts.configure(db,self.tmp,self.cfg)
            alerts.recovery_event(db,self.state,'t','queued')
            row=db.execute('select id,body,tries,due from telegram_queue').fetchone()
        sender=alerts.Sender(self.tmp,connect,'/fake')
        with patch('provider_bridge.fetch',side_effect=OSError(self.token)):
            sender.active.acquire()
            sender.send(row)
        with connect() as db:
            row=db.execute('select id,body,tries,due from telegram_queue').fetchone()
            self.assertEqual(row[2],1)
        with patch('provider_bridge.fetch',return_value=True):
            sender.active.acquire()
            sender.send(row)
        with connect() as db:
            self.assertEqual(db.execute('select count(*) from telegram_queue').fetchone()[0],0)
        with patch('provider_bridge.requests.Session') as factory:
            post=factory.return_value.__enter__.return_value.post
            post.return_value.status_code=200
            post.return_value.json.return_value={'ok':True}
            self.assertTrue(provider_bridge.telegram(self.token,dict(chat='123',text='hello')))
            self.assertFalse(post.call_args.kwargs['allow_redirects'])
            self.assertEqual(post.call_args.args[0],'https://api.telegram.org/bot'+self.token+'/sendMessage')
            with self.assertRaises(Failure):
                provider_bridge.telegram('evil/path',dict(chat='123',text='hello'))

    def test_settings_browser(self):
        password=secrets.token_urlsafe()
        self.assertEqual(app.test_cli_runner().invoke(setup,input=(password+'\n')*2).exit_code,0)
        server=test_panel.make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch('provider_bridge.fetch',return_value=True) as send,test_panel.sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(6000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',password)
            page.click('#login button[type=submit]')
            page.click("nav a[href='#settings']")
            page.click('.telegram-card button')
            page.fill('[name=botToken]',self.token)
            page.fill('#modal [name=chat]',self.cfg['chat'])
            page.click('#modal form .window-actions button.primary')
            page.wait_for_selector('.telegram-card bdi')
            send.assert_not_called()
            self.assertNotIn(self.token,page.content())
            page.reload()
            page.wait_for_selector(".telegram-card",state="attached")
            page.click("#lang")
            page.wait_for_selector("html[dir=ltr] .telegram-card")
            page.get_by_role('button',name='Send test message').click()
            page.wait_for_selector('text=Test message sent')
            self.assertEqual(send.call_args.args[2],self.token)
            page.locator('.telegram-card button').first.click()
            self.assertEqual(page.input_value('[name=botToken]'),'')
            browser.close()

    def test_monitor_without_browser(self):
        import time
        from live_status import LiveStatus
        self.state['servers']['a'].update(address='example.test',sshUser='tester',sshPort=22)
        del self.state['servers']['b']
        self.state['tunnels']={}
        with connect() as db:
            db.execute("update config set v=? where k='state'",(json.dumps(self.state),))
            alerts.configure(db,self.tmp,dict(self.cfg,language='fa'))
        live=LiveStatus(self.tmp,connect)
        live.alerts.path='/fake'
        now=int(time.time())
        with patch('monitoring.snapshot') as hosts,patch('topology.snapshot',return_value={'links':{}}), \
             patch('provider_bridge.fetch',return_value=True) as send:
            def tick(status,stamp):
                hosts.return_value={'a':dict(status=status,checked=now-stamp)}
                live.tick()
                self.assertTrue(live.alerts.active.acquire(timeout=3))
                live.alerts.active.release()
                live.alerts.next=0
            tick('online',6)
            tick('offline',5)
            tick('offline',5)
            send.assert_not_called()
            tick('offline',4)
            self.assertEqual(send.call_count,1)
            self.assertIn('قطع شد',send.call_args.args[3]['text'])
            tick('offline',3)
            tick('online',2)
            self.assertEqual(send.call_count,2)
            self.assertIn('وصل شد',send.call_args.args[3]['text'])
            with connect() as db:
                alerts.configure(db,self.tmp,dict(self.cfg,enabled=False))
            tick('offline',1)
            tick('offline',0)
            self.assertEqual(send.call_count,2)

    def test_backup_and_restore(self):
        from app import pack
        password=secrets.token_urlsafe()
        self.assertEqual(app.test_cli_runner().invoke(setup,input=(password+'\n')*2).exit_code,0)
        client=app.test_client()
        def post(op,**data):
            client.get('/')
            with client.session_transaction() as session:
                headers={'X-CSRF':session['csrf']}
            response=client.post('/api/'+op,json=data,headers=headers)
            self.assertEqual(response.status_code,200)
            return response.json
        post('login',username='admin',password=password)
        post('telegram',**self.cfg)
        self.assertNotIn(self.token,str(post('state')))
        archive=post('export',password=password)['data']['file']
        decoded=pack(archive,password,True)
        self.assertNotIn(self.token,str(decoded))
        self.assertNotIn(self.cfg['chat'],str(decoded))
        preview=post('restore',file=archive,password=password)
        self.assertTrue(post('state')['data']['telegram']['configured'])
        post('restore',file=archive,password=password,confirm=preview['confirm'])
        self.assertFalse(post('state')['data']['telegram']['configured'])
