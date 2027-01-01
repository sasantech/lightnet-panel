import os
import secrets
import tempfile
import threading
import unittest
from unittest.mock import patch

data = tempfile.TemporaryDirectory()
os.environ["DATA"] = data.name
import adapters
from app import app, setup
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright


def navigate(page, selector):
    if page.viewport_size['width']<=940:
        page.click('.rail-toggle')
        page.wait_for_selector('.drawer[open]')
    page.click(selector)


class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe()
        result = app.test_cli_runner().invoke(setup, input=(cls.password+"\n")*2)
        assert not result.exit_code

    def setUp(self):
        # Each scenario (including its restarted Flask subprocess) owns its
        # inventory, credentials and provider fixtures.
        import shutil
        from pathlib import Path
        folder = self.enterContext(tempfile.TemporaryDirectory())
        shutil.copyfile(Path(app.config['DATA'])/'light.db', Path(folder)/'light.db')
        self.enterContext(patch.dict(os.environ, DATA=folder))
        self.enterContext(patch.dict(app.config, DATA=folder))
        self.client = app.test_client()
        self.post("login",username="admin",password=self.password)
        guard = patch("requests.request",side_effect=AssertionError)
        self.network = guard.start()
        self.addCleanup(guard.stop)
        self.addCleanup(self.network.assert_not_called)

    def post(self, op, expected=200, **body):
        self.client.get("/")
        with self.client.session_transaction() as session:
            csrf = session["csrf"]
        response = self.client.post("/api/"+op,json=body,headers={"X-CSRF":csrf})
        self.assertEqual(response.status_code,expected)
        return response.json.get("data")

    def test_agent_browser(self):
        import re
        self.enterContext(patch('agent_api.release',return_value=dict(
            base='https://github.com/sasantech/lightnet-panel/releases/download/v1.3.5',sha='a'*64)))
        # Serve the local Flask client at a synthetic secure browser origin.
        def serve(route):
            req=route.request
            headers={k:v for k,v in req.headers.items() if k in ('x-csrf','content-type')}
            result=self.client.open(req.url.split('panel.test',1)[1],method=req.method,headers=headers,data=req.post_data_buffer)
            with result:
                route.fulfill(status=result.status_code,content_type=result.content_type,body=result.data)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(6000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.route('https://panel.test/**',serve)
            page.goto('https://panel.test/#servers')
            if page.locator('html').get_attribute('dir')=='rtl':
                page.click('#lang')
            page.get_by_role('button',name='Add server',exact=True).click()
            page.locator('#modal [name=sshPassword]').wait_for()
            page.locator('#modal .agent-switch button').last.click()
            self.assertFalse(page.is_visible('#modal [name=sshPassword]'))
            page.check('#modal [data-grant=tunnels]')
            self.assertFalse(page.is_visible('#modal [name=sshPassword]'))
            method=page.locator('#modal .agent-connection > label select')
            self.assertEqual(method.input_value(),'agent')
            page.click('#modal .agent-connection summary')
            page.select_option('#modal .agent-connection details select','tls')
            self.assertIn(" tls <<",page.locator('#modal .agent-connection textarea').last.input_value())
            page.click('#modal .agent-connection summary')
            method.select_option('auto')
            self.assertTrue(page.is_visible('#modal [name=sshPassword]'))
            method.select_option('agent')
            self.assertFalse(page.is_visible('#modal [name=sshPassword]'))
            page.check('#modal [data-grant=terminal]')
            self.assertTrue(page.is_visible('#modal .agent-local-ssh [name=sshPassword]'))
            page.uncheck('#modal [data-grant=terminal]')
            self.assertFalse(page.is_visible('#modal [name=sshPassword]'))
            page.uncheck('#modal [data-grant=tunnels]')
            page.fill('#modal [name=label]','Agent NL')
            page.fill('#modal [name=address]','192.0.2.15')
            page.click('#modal .window-actions .primary')
            cmd=page.locator('.agent-panel > textarea')
            cmd.wait_for()
            line=cmd.input_value()
            self.assertIn('releases/download/v1.3.5/github-install.sh',line)
            self.assertIn('sha256sum -c -',line)
            self.assertEqual(len(line.splitlines()),1)
            key=re.findall('[a-f0-9]{64}',line)[-1]
            self.assertNotEqual(key,'a'*64)
            page.click('dialog[open] .agent-panel summary')
            download,probe=page.locator('dialog[open] .agent-panel details textarea').all()
            self.assertIn('--check-download',download.input_value())
            self.assertNotIn(key,download.input_value()+probe.input_value())
            self.assertIn('https://panel.test/agent/check',probe.input_value())
            self.assertNotIn('github.com',probe.input_value())
            for mode in ('tls','wss','https'):
                page.select_option('dialog[open] .agent-panel details select',mode)
                self.assertIn(" "+mode+" <<",probe.input_value())
                self.assertNotIn(key,probe.input_value())
            page.click('dialog[open] .agent-panel summary')
            guest=app.test_client()
            token=guest.post('/agent/pair',headers={'Authorization':'Bearer '+key}).json['token']
            sample=dict(cpu=42,uptime=3661,ram=[10,20],disk=[22,44],ping=120,version='1.3.0')
            self.assertEqual(guest.post('/agent/metrics',json=sample,headers={'Authorization':'Bearer '+token}).status_code,200)
            page.get_by_text('Connected · Live monitoring',exact=True).wait_for(timeout=9500)
            self.assertFalse(cmd.input_value())
            page.locator('dialog[open] .window-actions button').last.click()
            row=page.locator('[data-view=servers] tr').filter(has_text='Agent NL')
            row.locator('.signal.online').wait_for()
            row.locator('.server-more').click()
            row.locator('.details-button').click()
            page.get_by_text('Lightnet Agent 1.3.0',exact=True).wait_for()
            self.assertIn('42%',page.locator('.server-details').inner_text())
            page.keyboard.press('Escape')
            page.get_by_role('button',name='Add server',exact=True).click()
            page.click('#modal [data-route=auto]')
            page.check('#modal [data-grant=tunnels]')
            page.check('#modal [data-grant=terminal]')
            page.fill('#modal [name=label]','Management')
            page.fill('#modal [name=address]','192.0.2.16')
            page.fill('#modal [name=sshUser]','tester')
            page.fill('#modal [name=sshPassword]','fixture-password')
            page.fill('#modal [name=sshPort]','2222')
            page.click('#modal .window-actions .primary')
            cmd.wait_for(timeout=5000)
            self.assertTrue(cmd.input_value().endswith('--local-ssh 2222 --tunnels )'))
            self.assertNotIn('fixture-password',cmd.input_value())
            self.assertFalse(errors)
            browser.close()

    def test_agent_lifecycle(self):
        import json
        from app import connect
        from live_status import LiveStatus
        def post(path,key,body=None):
            return app.test_client().post('/agent/'+path,json=body or {},headers={'Authorization':'Bearer '+key})
        def pair(code):
            response=post('pair',code)
            self.assertEqual(response.status_code,200)
            self.assertEqual(post('pair',code).status_code,401)
            return response.json['token']
        self.assertEqual(app.test_client().post('/api/lightnetAgent',json={}).status_code,403)
        server=self.post('server',label='NL',address='192.0.2.12',connection='agent')
        sid=server['id']
        with connect() as db:
            db.execute('update agents set expires=0')
        self.assertEqual(post('pair',server['code']).status_code,401)
        new=self.post('lightnetAgent',id=sid,action='issue')
        token=pair(new['code'])
        state=self.post('state')
        self.assertNotIn(token,json.dumps(state))
        self.assertNotIn(new['code'],json.dumps(state))
        self.assertFalse(state['servers'][sid]['sshSaved'])
        data=dict(cpu=42.5,uptime=99,ram=[10,20],disk=[30,50],ping=73,version='1.3.0')
        for change in (dict(cpu=101),dict(ram=[5,0]),dict(id=sid),dict(version='<script>'),dict(cpu=True)):
            self.assertEqual(post('metrics',token,{**data,**change}).status_code,400)
        self.assertEqual(post('metrics',new['code'],data).status_code,401)
        self.assertEqual(post('metrics',token,data).status_code,200)
        sampler=LiveStatus(app.config['DATA'],connect)
        with patch('monitoring.ssh.open_session',side_effect=AssertionError) as ssh:
            sampler.tick()
            row=sampler.view()['servers'][sid]
            self.assertEqual((row['cpu'],row['status']),(42.5,'online'))
            with connect() as db:
                db.execute('update agents set checked=unixepoch()-25')
            self.assertEqual(self.post('metrics')[sid]['status'],'offline')
            self.assertEqual(post('metrics',token,data).status_code,200)
            self.assertEqual(self.post('metrics')[sid]['status'],'online')
            ssh.assert_not_called()
        self.post('lightnetAgent',id=sid,action='revoke')
        self.assertEqual(post('metrics',token,data).status_code,401)
        token=pair(self.post('lightnetAgent',id=sid,action='issue')['code'])
        self.client.get('/')
        with self.client.session_transaction() as session:
            csrf=session['csrf']
        preview=self.client.post('/api/removeServer',json=dict(id=sid),headers={'X-CSRF':csrf})
        self.post('removeServer',id=sid,confirm=preview.json['confirm'])
        self.assertEqual(post('metrics',token,data).status_code,401)

    def test_stop_path_authorization(self):
        rid='1'*32
        self.assertEqual(self.client.post('/api/stopPathTest',json={'requestId':rid}).status_code,403)
        self.post('stopPathTest',expected=400,requestId='bad')
        self.assertEqual(self.post('stopPathTest',requestId=rid),{'accepted':False})
        self.post('logout')
        self.post('stopPathTest',expected=401,requestId=rid)

    def test_note_changes(self):
        key=self.post('note',text='original',servers=[])['id']
        rev=self.post('state')['notes'][key]['revision']
        self.post('note',id=key,revision=rev,title='Draft',text='two')
        self.post('note',expected=400,id=key,revision=rev,text='stale')
        note=self.post('state')['notes'][key]
        self.assertEqual(note['text'],'two')
        self.post('note',id=key,revision=note['revision'],action='delete')
        self.assertIn(key,self.post('state')['notes'])
        self.post('note',expected=400,text=' ',servers=[])
        self.post('note',expected=400,text='ok',title='a'*121)

    def test_auto_backups(self):
        import socketserver,json,base64,auto_backups
        from pathlib import Path
        from personal import backup_access as helper
        root=Path(app.config['DATA'])
        key=secrets.token_urlsafe(32)
        path=root/'pre-change-abcDEF123456.zip'
        self.post('note',text='backup fixture')
        raw=base64.b64decode(self.post('export',password=key,includeSecrets=True)['file'])
        path.write_bytes(raw)
        path.chmod(0o600)
        (root/'key').write_text(key)
        (root/'key').chmod(0o600)
        (root/'pre-change-123456abcdef.zip').symlink_to(root/'key')
        self.enterContext(patch.multiple(helper,OWNER=os.getuid(),ROOT=root,KEY=root/'key'))
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                try:
                    helper.serve(json.loads(self.rfile.readline()),self.wfile)
                except (ValueError,OSError):
                    pass
        sock=str(root/'test.sock')
        self.enterContext(patch.object(auto_backups,'SOCKET',sock))
        worker=self.enterContext(socketserver.UnixStreamServer(sock,Handler))
        threading.Thread(target=worker.serve_forever,daemon=True).start()
        self.addCleanup(worker.shutdown)
        items=self.post('autoBackup',action='list')['items']
        self.assertEqual(len(items),1)
        self.assertNotIn(key,str(items))
        self.post('autoBackup',action='key',password='wrong',expected=400)
        self.post('autoBackup',action='delete',password=self.password,expected=400,**items[0])
        self.post('autoBackup',action='download',name='../key',revision='x',expected=400)
        self.post('autoBackup',action='download',name='pre-change-123456abcdef.zip',revision='x',expected=400)
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(permissions=['clipboard-write','clipboard-read'])
            page.set_default_timeout(5000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#backup']")
            page.wait_for_selector('.auto-row')
            def click(label):
                page.get_by_role('button',name=label,exact=True).click()
            def authorize(label):
                page.fill('.backup-dialog input',self.password)
                page.locator('.backup-dialog').get_by_role('button',name=label,exact=True).click()
            click('Show backup key')
            authorize('Show')
            page.wait_for_selector('.backup-dialog input[readonly]')
            page.locator('.backup-dialog').get_by_role('button',name='Copy').click()
            self.assertEqual(page.evaluate('navigator.clipboard.readText()'),key)
            page.locator('.backup-dialog').get_by_role('button',name='Close',exact=True).click()
            with page.expect_download() as download:
                click('Download')
            self.assertEqual(download.value.path().read_bytes(),raw)
            self.post('note',text='after backup')
            click('Restore')
            authorize('Continue')
            page.evaluate('window.restoreDocument=true')
            with page.expect_response(lambda response: response.url.endswith(('/api/autoBackup','/api/restore')) and 'confirm' in response.request.post_data_json):
                click('Restore backup')
            self.assertTrue(page.evaluate('window.restoreDocument'))
            self.assertEqual(len(self.post('state')['notes']),1)
            page.set_viewport_size(dict(width=375,height=760))
            page.wait_for_selector('.auto-row')
            self.assertTrue(page.eval_on_selector('.auto-row','e=>e.scrollWidth<=e.clientWidth'))
            click('Delete')
            authorize('Delete backup')
            page.wait_for_selector('.auto-row',state='detached')
            self.assertFalse(path.exists())
            self.assertTrue((root/'key').exists())
            browser.close()
        self.post('logout')
        self.post('autoBackup',action='list',expected=401)

    def test_live_language(self):
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(5000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.fill('[name=username]','admin')
            page.evaluate('window.sameLogin=true')
            page.click('#lang')
            self.assertTrue(page.evaluate('window.sameLogin'))
            self.assertEqual(page.input_value('[name=username]'),'admin')
            self.assertEqual(page.inner_text('h1'),'Admin sign in')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#settings']")
            page.evaluate('window.samePanel=true')
            page.get_by_text('Edit panel title & language',exact=True).click()
            page.select_option('#modal [name=language]','fa')
            page.click('#modal form .window-actions button.primary')
            page.wait_for_selector('html[lang=fa] [data-view=settings]:visible')
            self.assertEqual(page.inner_text('h1'),'تنظیمات')
            page.click('[data-settings-tab=themes][href]')
            page.locator('#light-button').evaluate("e=>{e.value='#abcdef';e.dispatchEvent(new Event('input'))}")
            page.click('#lang')
            self.assertEqual(page.input_value('#light-button'),'#abcdef')
            self.assertTrue(page.url.endswith('#settings?tab=themes'))
            self.assertEqual(page.inner_text('.appearance h2'),'Appearance')
            navigate(page,"nav a[href='#notes']")
            page.fill('#note textarea','English فارسی')
            for width in (375,1280):
                page.set_viewport_size(dict(width=width,height=820))
                for direction in ('rtl','ltr'):
                    url=page.url
                    page.click('#lang')
                    self.assertEqual(page.url,url)
                    self.assertEqual(page.get_attribute('html','dir'),direction)
                    self.assertEqual(page.input_value('#note textarea'),'English فارسی')
                    self.assertEqual(page.inner_text('h1'),'Notes' if direction=='ltr' else 'یادداشت‌ها')
            navigate(page,"nav a[href='#tunnels']")
            page.click('.tunnel-tabs a[href="#monitoring"]')
            page.click('#lang')
            self.assertTrue(page.url.endswith('#monitoring'))
            self.assertTrue(page.is_visible('[data-view=monitoring]'))
            navigate(page,"nav a[href='#dns']")
            page.click('[data-view=dns] button[aria-label=Cloudflare]')
            page.click('#lang')
            self.assertTrue(page.is_visible('[data-view=dns][data-network=Cloudflare]'))
            navigate(page,"nav a[href='#accounts']")
            page.click('.provider-switch button[aria-label=Hetzner]')
            page.click('#lang')
            self.assertTrue(page.is_visible('[data-view=accounts][data-provider=Hetzner]'))
            self.assertTrue(page.evaluate('window.samePanel'))
            self.assertEqual(errors,[])
            browser.close()

    def test_appearance(self):
        self.post('appearance',colors=dict(light={},dark={}),expected=400)
        bad=dict(button='url(test)',sidebar='#ff00ff')
        self.post('appearance',colors=dict(light=bad,dark=bad),expected=400)
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(5000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#settings']")
            page.evaluate('window.samePage=true')
            page.locator('[data-settings-tab=general] button').filter(has_text='Edit panel title').click()
            page.fill('#modal [name=title]','Live title')
            page.click('#modal form .window-actions button.primary')
            page.locator('nav b',has_text='Live title').wait_for()
            navigate(page,"nav a[href='#security']")
            page.locator('[data-view=security] button').first.click()
            page.fill('#modal [name=username]','operator')
            page.fill('#modal [name=password]',self.password)
            page.click('#modal form .window-actions button.primary')
            page.locator('[data-view=security] bdi',has_text='operator').wait_for()
            navigate(page,"nav a[href='#topology']")
            with page.expect_response('**/api/state'):
                page.get_by_role('button',name='Refresh',exact=True).click()
            navigate(page,"nav a[href='#settings']")
            self.assertTrue(page.evaluate('window.samePage'))
            page.click('[data-settings-tab=themes][href]')
            page.wait_for_selector('.appearance')
            def paint(field,value):
                page.locator('#'+field).evaluate("(el,v)=>{el.value=v;el.dispatchEvent(new Event('input'))}",value)
            def color(selector):
                return page.eval_on_selector(selector,'e=>getComputedStyle(e).backgroundColor')
            def save():
                with page.expect_response('**/api/appearance') as response:
                    page.click('.appearance .primary')
                self.assertTrue(response.value.ok)
                page.wait_for_selector('.appearance:not([inert])')
            paint('light-button','#112233')
            paint('light-sidebar','#ffeedd')
            paint('dark-button','#ffddaa')
            paint('dark-sidebar','#123456')
            paint('light-background','#eeeeff')
            paint('light-surface','#ffffea')
            paint('light-buttonText','#112233')
            self.assertTrue(page.locator('.appearance-mode .warn').first.is_visible())
            paint('light-buttonText','#ffeedd')
            self.assertFalse(page.locator('.appearance-mode .warn').first.is_visible())
            paint('dark-background','#222333')
            paint('dark-surface','#343434')
            paint('dark-buttonText','#331100')
            save()
            page.reload()
            page.wait_for_selector('.appearance')
            self.assertEqual(color('.appearance .primary'),'rgb(17, 34, 51)')
            page.hover('.appearance .primary')
            self.assertEqual(color('.appearance .primary'),'rgb(17, 34, 51)')
            self.assertEqual(color('#side-menu'),'rgb(255, 238, 221)')
            self.assertEqual(color('body'),'rgb(238, 238, 255)')
            self.assertEqual(color('.appearance'),'rgb(255, 255, 234)')
            self.assertEqual(page.eval_on_selector('.appearance .primary','e=>getComputedStyle(e).color'),'rgb(255, 238, 221)')
            page.get_by_role('button',name='◐').click()
            self.assertEqual(color('.appearance .primary'),'rgb(255, 221, 170)')
            self.assertEqual(color('#side-menu'),'rgb(18, 52, 86)')
            self.assertEqual(color('body'),'rgb(34, 35, 51)')
            self.assertEqual(color('.appearance'),'rgb(52, 52, 52)')
            self.assertEqual(page.eval_on_selector('.appearance .primary','e=>getComputedStyle(e).color'),'rgb(51, 17, 0)')
            page.set_viewport_size(dict(width=375,height=760))
            page.click('#lang')
            page.wait_for_selector('html[dir=rtl] .appearance')
            self.assertTrue(page.eval_on_selector('.appearance','e=>e.scrollWidth<=e.clientWidth'))
            page.locator('.appearance-reset').last.click()
            save()
            page.wait_for_selector('body:not(.custom-button)')
            page.mouse.move(1,1)
            self.assertEqual(color('.appearance .primary'),'rgb(88, 130, 189)')
            self.assertEqual(page.input_value('#light-button'),'#112233')
            browser.close()

    def test_legacy_backup(self):
        import json,base64,backup_zip
        from app import connect,pack
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
        state.pop('notes',None)
        salt,nonce,key=os.urandom(16),os.urandom(12),secrets.token_urlsafe()
        body=backup_zip.cipher(key,salt).encrypt(nonce,json.dumps(state).encode(),b'LN01')
        old=base64.b64encode(b'LN01'+salt+nonce+body).decode()
        self.assertEqual(pack(old,key,True)['notes'],{})
        self.post('restore',password=key,file=old)

    def test_portable_zip(self):
        import base64, io, json, zipfile
        from pathlib import Path
        from app import connect, pack
        import inventory, telegram_alerts
        password,token,key,bot=[secrets.token_urlsafe() for _ in range(4)]
        directory=app.config['DATA']
        account=self.post('account',label='Test',provider='Hetzner',token=token)['id']
        profile=self.post('sshIdentity',action='save',user='tester',label='Test',password=password)['id']
        sid=self.post('server',label='Test',address='ssh.example.test',sshIdentity=profile)['id']
        with connect() as db:
            telegram_alerts.configure(db,directory,dict(botToken='123456:'+bot,chat='1234',enabled=True,
                                                      servers=True,tunnels=False,recovery=False))
            admin=db.execute("select v from config where k='admin'").fetchone()
        payload=dict(password=key,file=self.post('export',password=key,includeSecrets=True)['file'])
        raw=base64.b64decode(payload['file'])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(archive.namelist(),['panel.enc','.env'])
            self.assertTrue(archive.read('.env').startswith(b'LIGHTNET_SECRETS_V1='))
        for secret in (password,token,key,bot,admin[0]):
            self.assertNotIn(secret.encode(),raw)
        self.assertNotIn(password,str(pack(payload['file'],key,True)))
        with connect() as db:
            db.execute("delete from config where k in ('ssh_identities','telegram')")
            db.execute("update config set v='{}' where k='tokens'")
        (Path(directory)/'credentials.key').unlink()
        with self.client.session_transaction() as session:
            headers={'X-CSRF':session['csrf']}
        preview=self.client.post('/api/restore',json=payload,headers=headers).json
        self.assertEqual(preview['data']['credentials'],4)
        self.assertFalse((Path(directory)/'credentials.key').exists())
        self.post('restore',confirm=preview['confirm'],**payload)
        self.assertEqual(self.post('revealSSH',id=sid)['password'],password)
        with connect() as db:
            cfg=dict(db.execute("select * from config"))
            self.assertEqual(cfg['admin'],admin[0])
            self.assertEqual(inventory.decrypt(directory,json.loads(cfg['tokens'])[account]),token)
            vault=inventory.vault(directory)
            self.assertEqual(vault.decrypt(json.loads(cfg['ssh_identities'])[profile]['secret'].encode()).decode(),password)
            tg=telegram_alerts.load(db)
            self.assertFalse(tg['enabled'])
            self.assertEqual(vault.decrypt(tg['secret'].encode()).decode(),'123456:'+bot)
            for secret in (password,token,bot):
                self.assertNotIn(secret,str(cfg))

    def test_saved_logins(self):
        from app import connect
        password=secrets.token_urlsafe()
        payload=dict(action='save',label='production',user='tester',password=password)
        result=self.post('sshIdentity',**payload)
        key=result['id']
        self.assertNotIn(password,str(result))
        self.assertNotIn(password,str(self.post('state')))
        with connect() as db:
            self.assertNotIn(password,str(db.execute('select * from config').fetchall()))
        self.post('sshIdentity',expected=400,**payload)
        sid=self.post('server',label='sample-access',address='ssh.example.test',sshIdentity=key)['id']
        self.assertEqual(self.post('revealSSH',id=sid)['password'],password)
        changed=self.post('sshIdentity',id=key,action='save',label='updated',user='other',password='other-pass')['id']
        self.post('server',label='stale',address='another.example.test',sshIdentity=key,expected=400)
        self.post('server',id=sid,label='sample-access',address='ssh.example.test',sshIdentity=changed,expected=400)
        self.post('sshIdentity',id=changed,action='delete',confirm=True)
        self.assertEqual(self.post('revealSSH',id=sid)['password'],password)
        self.assertFalse(self.post('state')['sshIdentities'])
        self.post('logout')
        self.post('sshIdentity',expected=401,**payload)

    def test_remember_login(self):
        self.assertIsNone(self.client.get_cookie("session").expires)
        self.post("logout")
        self.post("login",username="admin",password=self.password,remember=True)
        cookie=self.client.get_cookie("session")
        self.assertIsNotNone(cookie.expires)
        self.assertTrue(cookie.http_only)
        self.assertIn(b"workspace.js",self.client.get("/").data)
        self.post("logout")
        self.assertNotIn(b"workspace.js",self.client.get("/").data)

    def test_security_credentials(self):
        old=self.client.get_cookie("session")
        self.post("security",username="operator",password="incorrect",expected=400)
        self.post("security",username="operator",password=self.password)
        self.assertEqual(self.post("state")["adminName"],"operator")
        peer=app.test_client()
        peer.set_cookie("session",old.value)
        self.assertNotIn(b'workspace.js',peer.get("/").data)
        self.post("logout")
        self.post("login",password=self.password,expected=400)
        self.post("login",username="admin",password=self.password,expected=400)
        self.post("login",username="operator",password=self.password)
        temporary=secrets.token_urlsafe()
        self.post("security",username="admin",password=self.password,newPassword=temporary)
        self.post("logout")
        self.post("login",username="admin",password=self.password,expected=400)
        self.post("login",username="admin",password=temporary)
        self.post("security",username="admin",password=temporary,newPassword=self.password)

    def _abandoned(self):
        import json,time
        from app import connect
        key='c'*24
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers'].update({k:dict(label=k,address=ip,sshChecked=123)
                                     for k,ip in [('left','8.8.8.8'),('right','1.1.1.1')]})
            row=dict(kind='Lightnet',source='left',destination='right',transport='tcp',
                     port=46123,forward=8000,target=8080,status='changing',error='cleanupUnsafe',
                     checked=int(time.time())-600,cleanupReservation='old',armed=True)
            state['tunnels'][key]=row
            state['tunnels']['d'*24]=dict(row,checked=int(time.time()))
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        return key

    def test_change_timeout(self):
        import tunnel_recovery
        key=self._abandoned()
        with patch('links.remote') as remote,patch('links.cleanup_host') as cleanup:
            with tunnel_recovery.guard(app.config['DATA'],key):
                self.assertEqual(self.post('state')['tunnels'][key]['status'],'changing')
            tunnels=self.post('state')['tunnels']
            self.assertEqual(tunnels['d'*24]['status'],'changing')
            row=tunnels[key]
            self.assertNotIn('cleanupReservation',row)
            self.assertFalse(row['armed'])
            self.assertEqual((row['status'],row['error']),('unknown','cleanupUnsafe'))
            remote.assert_not_called()
            cleanup.assert_not_called()

    def test_background_timeout(self):
        from app import connect
        import live_status,time
        key=self._abandoned()
        sampler=live_status.LiveStatus(app.config['DATA'],connect)
        def probe(directory,state,tokens,enabled,after):
            self.assertEqual(state['tunnels'][key]['status'],'unknown')
            return dict(links={key:dict(status='running',checked=time.time(),ping=42,rate=[1,2])})
        with patch('monitoring.snapshot',return_value={}),patch('topology.snapshot',side_effect=probe),patch('links.remote') as remote:
            sampler.tick()
            row=sampler.view()['links'][key]
            self.assertEqual((row['status'],row['ping'],row['rate']),('running',42,[1,2]))
            remote.assert_not_called()

    def test_tunnel_apply(self):
        import json
        from app import connect
        hosts={k:dict(address=v,sshChecked=123) for k,v in zip('abc',['8.8.8.8','1.1.1.1','9.9.9.9'])}
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers'].update(hosts)
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        calls=[]
        running=set()
        def remote(directory,servers,tokens,sid,action,tid,files):
            calls.append((sid,action))
            if action=='start':
                self.assertEqual(files['performance'],'turbo')
                self.assertEqual(json.loads(files['config.json'])['Performance'],'turbo')
                running.add(sid)
            if action=='stop': running.discard(sid)
            return 'running' if sid in running else 'stopped'
        def prepare(data):
            self.client.get('/')
            with self.client.session_transaction() as sess:
                headers={'X-CSRF':sess['csrf']}
            return self.client.post('/api/tunnel',json=data,headers=headers).json['confirm']
        params=dict(kind='Lightnet',source='a',destination='b',port=46123,transport='tcp',
                    portForward='8081',save=True,apply=True,performance='turbo',name='Test profile')
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote',side_effect=remote):
            self.post('tunnel',expected=400,**dict(params,performance='invalid'))
            result=self.post('tunnel',confirm=prepare(params),**params)
            self.assertEqual(result['status'],'running')
            self.assertEqual(running,{'a','b'})
            key=result['id']
            params.update(id=key,destination='c',portForward='8083')
            calls.clear()
            token=prepare(params)
            self.post('tunnel',expected=400,confirm=token,**dict(params,portForward='8084'))
            self.post('tunnel',expected=400,**dict(params,portForward='bad'))
            self.assertFalse(calls)
            with patch('links.release',side_effect=adapters.Failure('missingEngine')):
                self.post('tunnel',expected=400,confirm=token,**params)
            self.assertFalse(calls)
            old=self.post('state')['tunnels'][key]
            self.assertEqual((old['status'],old['destination'],old['portForward']),('running','b','8081'))
            # The proposed endpoint must never replace the active profile
            # while preparing or after an unreachable destination.
            def unreachable(*args):
                if args[3:5]==('c','status'):
                    with connect() as db:
                        saved=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
                    self.assertEqual(saved['tunnels'][key]['destination'],'b')
                    raise adapters.Failure('offline')
                return remote(*args)
            with patch('links.remote',side_effect=unreachable):
                self.post('tunnel',expected=400,confirm=prepare(params),**params)
            saved=self.post('state')['tunnels'][key]
            self.assertEqual(saved['error'],'offline')
            self.assertEqual(saved['installedHosts'],old['installedHosts'])
            self.assertNotIn('c',saved['installedHosts'])
            self.assertEqual(saved['operationStage']['address'],'9.9.9.9')
            self.assertTrue(saved['operationStage']['preserved'])
            self.assertEqual(running,{'a','b'})
            result=self.post('tunnel',confirm=prepare(params),**params)
            self.assertEqual(result['status'],'running')
            self.assertEqual(running,{'a','c'})
            self.assertEqual([x for x in calls if x[1]=='stop'],[('a','stop'),('b','stop')])
            self.assertEqual(self.post('state')['tunnels'][key]['portForward'],'8083')

            import tunnel_recovery
            with tunnel_recovery.guard(app.config['DATA'],key):
                self.post('link',expected=409,id=key,action='status')
            for step in ('check','install','stop','status','start'):
                def stall(*args):
                    if args[4]==step:
                        raise adapters.Failure('operationTimeout')
                    return remote(*args)
                with patch('links.remote',side_effect=stall):
                    result=self.post('tunnel',expected=400,confirm=prepare(params),**params)
                failed=self.post('state')['tunnels'][key]
                self.assertNotEqual(failed['status'],'changing')
                self.assertEqual(failed['error'],'operationTimeout')
                self.assertEqual(failed['operationStage']['step'],step)
                self.assertIn(failed['operationStage']['server'],('a','c'))
                self.assertEqual(result['server']['address'],hosts[failed['operationStage']['server']]['address'])
                self.post('link',id=key,action='status')
                self.assertNotIn('operationStage',self.post('state')['tunnels'][key])

    def test_port_conflicts(self):
        import json
        from app import connect
        hosts={k:dict(address=v,sshChecked=123) for k,v in zip('abc',('8.8.8.8','1.1.1.1','9.9.9.9'))}
        params=dict(kind='Backpack',transport='tcpmux',source='a',destination='c',port=46123,
                    portForward='8081-8085',direction='reverse',apply=True)
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers'].update(hosts)
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote') as remote:
            self.client.get("/")
            with self.client.session_transaction() as sess:
                headers={'X-CSRF':sess['csrf']}
            token=self.client.post('/api/tunnel',json=params,headers=headers).json['confirm']
            with connect() as db:
                state['tunnels']['a'*24]=dict(params,name='Primary',destination='b',status='running',
                                              portForward='8081-8083',forward=8081,target=8081)
                state['tunnels']['b'*24]=dict(params,name='Alternate',status='stopped',forward=8081,target=8081)
                db.execute("update config set v=? where k='state'",(json.dumps(state),))
            before=self.post('state')['tunnels']
            for payload in (params,dict(params,confirm=token),dict(params,id='b'*24,save=True,apply=False)):
                data=self.post('tunnel',expected=400,**payload)
                self.assertEqual(data['error'],'portConflict')
                self.assertEqual(data['conflicts'][0]['ports'],[8081,8082,8083,46123])
            self.assertEqual(self.post('link',expected=400,id='b'*24,action='start')['error'],'portConflict')
            hits=self.post('tunnelPorts',id='a'*24,**params)['conflicts']
            self.assertEqual([x['name'] for x in hits],['Alternate'])
            self.assertTrue(hits[0]['stopped'])
            remote.assert_not_called()
            self.assertEqual(self.post('state')['tunnels'],before)

    def test_live_tunnel_editor(self):
        import json
        from app import connect
        hosts={sid:dict(label=sid,address=addr,sshChecked=123,country=country)
               for sid,addr,country in [('left','8.8.8.8','IR'),('right','1.1.1.1','DE')]}
        started,release=threading.Event(),threading.Event()
        running=set()
        def remote(directory,servers,tokens,sid,action,tid,files):
            if action=='start':
                started.set()
                if not release.wait(12):
                    raise AssertionError('Start timeout')
                running.add(sid)
            if action=='stop':
                running.discard(sid)
            return 'running' if sid in running else 'stopped'
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers'].update(hosts)
            state['tunnels']['e'*24]=dict(source='left',destination='right',kind='Backpack',transport='tcpmux',
                name='Existing tunnel',status='running',port=49222,forward=8181,target=8080,portForward='8181-8183')
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        def snapshot(directory,state,tokens,enabled,after):
            links={key:dict(status=v['status'],checked=v.get('checked')) for key,v in state['tunnels'].items()}
            return dict(links=links,after={})
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        offline=True
        installs=[]
        def inspect(directory,state,tokens,d):
            right=d['id']=='right'
            if offline and right:
                raise adapters.Failure('sshFailed')
            return {'lightnet-link':dict(status='missing' if right and not installs else 'current'),'backpack':dict(status='current')}
        self.enterContext(patch('links.engine_status',side_effect=inspect))
        proceed=threading.Event()
        def install(*args,stream):
            self.assertTrue(stream)
            installs.append(args[-1])
            yield dict(stage='download',count=512,total=1024)
            if args[-1]['source']=='github':
                proceed.wait(6)
                raise adapters.Failure('engineDownload')
            yield dict(stage='check')
            yield dict(data=dict(status='installed'))
        self.enterContext(patch('links.install_engine',side_effect=install))
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote',side_effect=remote),patch('topology.snapshot',side_effect=snapshot),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(5000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#tunnels']")
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.evaluate('window.samePage=true')
            page.get_by_text('New profile',exact=True).click()
            page.click('#modal .wizard-next')
            page.fill('#modal [name=name]','Live test')
            page.fill('#modal [name=portForward]','8180-8182=9190-9192')
            warning=page.locator('#modal .port-blocked')
            warning.wait_for()
            self.assertIn('Existing tunnel',warning.inner_text())
            self.assertIn('8181–8182',warning.inner_text())
            page.fill('#modal [name=portForward]','8080')
            warning.wait_for(state='hidden')
            page.click('#modal .wizard-next')
            page.click('#modal .wizard-next')
            row=page.locator('[data-view=tunnels] tr').filter(has_text='Live test')
            try:
                page.get_by_text('Save and start',exact=True).click()
                prompt=page.locator('.engine-preflight')
                prompt.get_by_text('Check again').wait_for()
                self.assertIn('right · 1.1.1.1 · SSH connection error',prompt.inner_text())
                self.assertFalse(started.is_set())
                offline=False
                prompt.get_by_text('Check again').click()
                prompt.locator('select').select_option('url')
                self.assertTrue(prompt.locator('input').is_visible())
                prompt.get_by_text('Cancel',exact=True).click()
                prompt.wait_for(state='detached')
                self.assertFalse(installs)
                self.assertFalse(started.is_set())
                self.assertEqual(page.input_value('#modal [name=portForward]'),'8080')
                page.get_by_text('Save and start',exact=True).click()
                prompt.locator('select').select_option('github')
                prompt.locator('.engine-single').click()
                prompt.locator('progress[value="47"]').wait_for()
                self.assertIn('Downloading',prompt.inner_text())
                self.assertFalse(started.is_set())
                proceed.set()
                prompt.locator('.engine-meter.failed .error').wait_for()
                self.assertIn('right · 1.1.1.1',prompt.inner_text())
                prompt.locator('select').select_option('panel')
                prompt.get_by_role('button',name='Retry',exact=True).click()
                self.assertTrue(started.wait(4))
                self.assertEqual(installs,[dict(id='right',engine='lightnet-link',source=source,confirm=True)
                                           for source in ('github','panel')])
                page.wait_for_selector('#modal',state='hidden')
                row.get_by_text('Connecting…',exact=True).wait_for()
                row.locator('.operation-stage').filter(has_text='Starting service').wait_for(timeout=6000)
            finally:
                release.set()
            row.get_by_text('Running',exact=True).wait_for()
            for width in (1280,375):
                page.set_viewport_size(dict(width=width,height=820))
                restart=row.get_by_role('button',name='Restart',exact=True).bounding_box()
                headers=page.locator('[data-view=tunnels] th').all_text_contents()
                self.assertNotIn('Ping',headers)
                self.assertNotIn('Traffic · Mbps',headers)
                self.assertEqual(row.locator('td').count(),len(headers))
                stop=row.get_by_role('button',name='Stop',exact=True).bounding_box()
                more=row.locator('.server-more').bounding_box()
                self.assertAlmostEqual(more['y'],stop['y'],delta=2)
                self.assertAlmostEqual(more['y'],restart['y'],delta=2)
                self.assertLess(stop['x'],restart['x'])
                self.assertGreater(more['x'],restart['x'])
            row.locator('.server-more').click()
            row.get_by_role('button',name='Edit',exact=True).click()
            tabs=page.locator('#modal .wizard-progress')
            for title in ['Review','Servers','Performance','Tunnel']:
                tab=tabs.get_by_role('button',name=title,exact=True)
                tab.hover()
                self.assertEqual(tab.evaluate('el=>getComputedStyle(el).backgroundColor'),'rgba(0, 0, 0, 0)')
                tab.click()
                self.assertEqual(tab.get_attribute('aria-current'),'step')
            page.fill('#modal [name=port]','10')
            tabs.get_by_text('Review').click()
            page.get_by_text('Save and restart',exact=True).click()
            self.assertTrue(page.is_visible('#modal [name=port]'))
            page.fill('#modal [name=port]','49222')
            tabs.get_by_text('Review').click()
            warning.wait_for()
            self.assertIn('49222',warning.inner_text())
            self.assertIn('Existing tunnel',warning.inner_text())
            with page.expect_response(lambda r:r.url.endswith('/api/tunnel')) as denied:
                page.get_by_text('Save and restart',exact=True).click()
            self.assertEqual(denied.value.status,400)
            self.assertFalse(page.is_visible('.panel-question'))
            self.assertEqual(running,{'left','right'})
            tabs.get_by_text('Tunnel',exact=True).click()
            page.fill('#modal [name=port]','46124')
            tabs.get_by_text('Review').click()
            page.get_by_text('Save and restart',exact=True).click()
            started.clear()
            release.clear()
            try:
                page.locator('.panel-question').get_by_text('Save and restart',exact=True).click()
                self.assertTrue(started.wait(4))
                page.wait_for_selector('#modal',state='hidden')
                row.get_by_text('Connecting…',exact=True).wait_for()
            finally:
                release.set()
            row.get_by_text('Running',exact=True).wait_for()
            self.assertTrue(page.evaluate('window.samePage'))
            self.assertEqual(errors,[])
            browser.close()

    def test_running_delete_browser(self):
        import json
        from app import connect
        hosts={sid:dict(label=sid,address=addr,sshChecked=123,country=country)
               for sid,addr,country in [('left','8.8.8.8','IR'),('right','1.1.1.1','DE')]}
        key=secrets.token_hex(12)
        with connect() as db:
            state=json.loads(db.execute("select v from config where k='state'").fetchone()[0])
            state['servers'].update(hosts)
            state['tunnels'][key]=dict(name='Disposable',kind='Lightnet',source='left',destination='right',
                port=46123,forward=8000,target=8080,transport='ws-smux',status='running',armed=True)
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        server=make_server('127.0.0.1',0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.cleanup_host') as cleanup,sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(5000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#tunnels']")
            row=page.locator('[data-view=tunnels] tr').filter(has_text='Disposable')
            original=dict(state['tunnels'][key],managed=True)
            for choice in ['Cancel','Blocked','Confirm deletion']:
                row.locator('.server-more').click()
                row.get_by_role('button',name='Delete',exact=True).click()
                dialog=page.get_by_role('dialog',name='Delete tunnel?')
                dialog.wait_for()
                cleanup.assert_not_called()
                self.assertEqual(self.post('state')['tunnels'][key],original)
                if choice=='Cancel':
                    dialog.get_by_role('button',name=choice).click()
                elif choice=='Blocked':
                    def preflight(*args):
                        if args[3]=='right':
                            raise adapters.Failure('owner')
                    cleanup.side_effect=preflight
                    dialog.get_by_role('button',name='Confirm deletion').click()
                    detail='Destination · 1.1.1.1 · Unexpected file or directory owner'
                    page.locator('.panel-notices').get_by_text(detail,exact=False).wait_for()
                    self.assertTrue(all(call.args[-1] is False for call in cleanup.call_args_list))
                    cleanup.reset_mock(side_effect=True)
                    original=self.post('state')['tunnels'][key]
                    self.assertEqual(original['status'],'running')
                    page.wait_for_function("() => !document.querySelector('.tunnel-feedback:not([hidden])')")
                    row.locator('.server-more').click()
                    row.get_by_role('button',name='Inspect',exact=True).click()
                    page.locator('#modal').get_by_text(detail,exact=False).wait_for()
                    page.keyboard.press('Escape')
                else:
                    page.evaluate('window.samePage=true')
                    dialog.get_by_role('button',name=choice).click()
                    row.wait_for(state='detached')
                    self.assertTrue(page.evaluate('window.samePage'))
            self.assertNotIn(key,self.post('state')['tunnels'])
            self.assertEqual([c.args[-1] for c in cleanup.call_args_list],[False,False,'stop','stop',True,True])
            self.assertTrue(all(c.args[4]==key for c in cleanup.call_args_list))
            browser.close()

    def test_managed_link(self):
        import json
        from app import connect
        hosts={k:dict(address=v,sshChecked=123) for k,v in [('left','8.8.8.8'),('right','1.1.1.1')]}
        with connect() as db:
            before=db.execute("select v from config where k='state'").fetchone()[0]
            state=json.loads(before)
            state['servers'].update(hosts)
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        def restore():
            with connect() as db:
                db.execute("update config set v=? where k='state'",(before,))
        self.addCleanup(restore)
        def confirmed(op,**data):
            self.client.get("/")
            with self.client.session_transaction() as sess:
                headers={'X-CSRF':sess['csrf']}
            first=self.client.post('/api/'+op,json=data,headers=headers)
            self.assertEqual(first.status_code,200)
            return self.post(op,confirm=first.json['confirm'],**data)
        settings=dict(kind='Lightnet',source='left',destination='right',port=46123,forward=8000,target=8080,transport='ws-smux')
        key=confirmed('tunnel',**settings)['id']
        self.assertNotIn('publicForward',self.post('state')['tunnels'][key])
        release=patch('links.release',return_value={'control.py':b'test'})
        release.start()
        self.addCleanup(release.stop)
        running=set()
        def remote(directory,servers,tokens,sid,action,tid,files):
            self.assertEqual(tid,key)
            if action=='start':
                if 'backpack.toml' not in files and json.loads(files['config.json'])['Mode']!='tun':
                    self.assertEqual(json.loads(files['config.json']).get('ForwardIP'),hosts['left']['address'] if sid=='left' else None)
                native='backpack.toml' in files or json.loads(files['config.json']).get('IPX') in ('gre','ipip')
                self.assertEqual('host.key' in files,not native)
                running.add(sid)
            if action=='stop':
                running.discard(sid)
            return 'running' if sid in running else 'stopped'
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote',side_effect=remote):
            self.post('autoRecovery',expected=400,id=key,enabled=True,limit=1,delay=0)
            self.post('autoRecovery',id=key,enabled=True,limit=3,delay=30)
            self.assertFalse(self.post('state')['tunnels'][key]['armed'])
            for op in ('start','restart'):
                self.assertEqual(confirmed('link',id=key,action=op)['status'],'running')
                self.assertEqual(running,set(hosts))
                self.assertTrue(self.post('state')['tunnels'][key]['armed'])
                self.assertTrue(self.post('state')['tunnels'][key]['publicForward'])
                self.assertEqual(self.post('link',id=key,action='status')['status'],'running')
                self.post('tunnel',expected=400,id=key,**settings)
                preview=self.post('removeTunnel',id=key)
                self.assertEqual(len(preview['cleanupHosts']),2)
                self.assertEqual(running,set(hosts))
                self.assertTrue(self.post('state')['tunnels'][key]['armed'])
                self.assertNotIn('PRIVATE KEY',json.dumps(self.post('state')))
            self.assertEqual(confirmed('link',id=key,action='stop')['status'],'stopped')
            self.assertFalse(running)
            manual=self.post('state')['tunnels'][key]
            self.assertTrue(manual['manualStop'])
            self.assertFalse(manual['armed'])
        def partial(*args):
            if args[3:5]==('left','start'):
                raise adapters.Failure('serviceFailed')
            return remote(*args)
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote',side_effect=partial):
            with self.client.session_transaction() as sess:
                preview=self.client.post('/api/link',json=dict(id=key,action='start'),headers={'X-CSRF':sess['csrf']})
            self.post('link',expected=400,id=key,action='start',confirm=preview.json['confirm'])
            self.assertFalse(running)
            restored=self.post('state')['tunnels'][key]
            self.assertEqual((restored['status'],restored['error']),('stopped','serviceFailed'))

        with patch.dict(app.config,SSH_ENABLED=True),patch('links.remote',side_effect=remote):
            for mode in ('tcp','tcpmux','ws','wsmux','quic','wss','wssmux','stealth','kcp','udp'):
                key=confirmed('tunnel',**dict(settings,kind='Backpack',transport=mode))['id']
                for op in ('start','restart','stop'):
                    status=confirmed('link',id=key,action=op)['status']
                    self.assertEqual(status,'stopped' if op=='stop' else 'running')
            for mode in ('tcp','udp','gre','ipip'):
                key=confirmed('tunnel',**dict(settings,transport='tun',ipxProfile=mode))['id']
                for op in ('start','restart','stop'):
                    status=confirmed('link',id=key,action=op)['status']
                    self.assertEqual(status,'stopped' if op=='stop' else 'running')

            confirmed('link',id=key,action='start')
        # No SSH: simulate a failure on the second host, then retry deletion.
        with patch.dict(app.config,SSH_ENABLED=True),patch('links.cleanup_host') as cleanup:
            original=self.post('state')['tunnels']
            def fail_right(directory,servers,tokens,sid,tid,host,apply):
                if sid=='right' and apply is True:
                    raise OSError()
            def stop_error(directory,servers,tokens,sid,tid,host,apply):
                if sid=='right' and apply=='stop':
                    raise OSError()
            def unsafe(directory,servers,tokens,sid,tid,host,apply):
                if sid=='right':
                    raise adapters.Failure('peerMismatch')
                raise RuntimeError('sensitive output')
            cleanup.side_effect=unsafe
            with self.client.session_transaction() as sess:
                headers={'X-CSRF':sess['csrf']}
            preview=self.client.post('/api/removeTunnel',json=dict(id=key),headers=headers)
            failed=self.client.post('/api/removeTunnel',json=dict(id=key,confirm=preview.json['confirm']),headers=headers)
            self.assertEqual(failed.json['error'],'cleanupUnsafe')
            self.assertNotIn('sensitive output',str(failed.json))
            issues=failed.json['data']['cleanupIssues']
            self.assertEqual({i['side']:i['reason'] for i in issues},
                             {'source':'unclassified','destination':'peerMismatch'})
            record=self.post('state')['tunnels'][key]
            self.assertEqual(record['cleanupIssues'],issues)
            self.assertEqual(record['status'],'running')
            self.assertTrue(all(c.args[-1] is False for c in cleanup.call_args_list))
            cleanup.reset_mock()
            cleanup.side_effect=stop_error
            with self.client.session_transaction() as sess:
                headers={'X-CSRF':sess['csrf']}
            first=self.client.post('/api/removeTunnel',json=dict(id=key),headers=headers)
            cleanup.assert_not_called()
            self.assertEqual(len(first.json['data']['cleanupHosts']),2)
            self.post('removeTunnel',expected=400,id=key,confirm=first.json['confirm'])
            retry=self.post('state')['tunnels'][key]
            self.assertEqual(retry['error'],'cleanupStop')
            self.assertFalse(retry['armed'])
            self.assertFalse(any(c.args[-1] is True for c in cleanup.call_args_list))
            cleanup.side_effect=fail_right
            first=self.client.post('/api/removeTunnel',json=dict(id=key),headers=headers)
            self.post('removeTunnel',expected=400,id=key,confirm=first.json['confirm'])
            retry=self.post('state')['tunnels'][key]
            self.assertEqual((retry['status'],retry['error']),('stopped','cleanupIncomplete'))
            cleanup.reset_mock()
            cleanup.side_effect=None
            confirmed('removeTunnel',id=key)
            self.assertEqual({c.args[3] for c in cleanup.call_args_list if c.args[-1]},set(hosts))
            del original[key]
            self.assertEqual(self.post('state')['tunnels'],original)

    def test_legacy_profiles(self):
        import inventory
        servers={"a":{"address":"192.0.2.1"},"b":{"address":"192.0.2.2"}}
        cfg=dict(kind="Backhaul",source="a",destination="b",port=51820,forward=8080)
        self.assertEqual(inventory.profile(cfg,servers)["transport"],"tcp")
        for mode in inventory.BACKHAUL:
            result=inventory.profile(dict(cfg,transport=mode),servers)
            self.assertEqual(result["transport"],mode)
            if mode!="tcp":
                with self.assertRaises(adapters.Failure):
                    adapters.Backhaul().plans(*servers.values(),result)
        for option in inventory.IPX_PROFILES:
            self.assertEqual(inventory.profile(dict(cfg,transport="tun",ipxProfile=option),servers)["ipxProfile"],option)
        with self.assertRaises(adapters.Failure):
            inventory.profile(dict(cfg,transport="invalid"),servers)

    def test_retired(self):
        for op in ("user","node","sync","start","stop","check"):
            self.post(op,expected=404)
        view=self.post("state")
        self.assertNotIn("users",view)
        self.assertNotIn("nodes",view)

    def test_secure_import(self):
        import json
        from app import connect, pack
        token = secrets.token_urlsafe()
        account=self.post("account",label="Lab",provider="Hetzner",token=token)["id"]
        with connect() as db:
            self.assertNotIn(token,str(db.execute("select * from config").fetchall()))
        key=secrets.token_urlsafe()
        self.assertNotIn(token,json.dumps(pack(self.post("export",password=key)["file"],key,True)))
        with patch("adapters.inventory",return_value={}) as fetch:
            self.post("test",id=account)
            fetch.assert_called_once_with("Hetzner",token)
        self.post("account",label="Other",provider="Unknown",expected=400)

    def test_cloud(self):
        fixtures = {
            "Hetzner":dict(servers=[dict(id=1,name="VM",status="running",location=dict(name="fsn1",country="DE"),public_net={})],meta=dict(pagination=dict(next_page=None))),
            "DigitalOcean":dict(droplets=[dict(id=1,name="VM",status="active",region=dict(slug="fra1"),networks=dict(v4=[]))]),
            "Linode":dict(data=[dict(id=1,label="VM",status="running",region="de",ipv4=[])],pages=1)
        }
        for provider,page in fixtures.items():
            replies = ([dict(data=[dict(id="de",country="de")])] if provider=="Linode" else [])+[page]
            with patch("adapters.call",side_effect=replies):
                self.assertEqual(adapters.inventory(provider,None)["1"]["country"],"DE")

    def test_provider_refresh(self):
        for name,spec in adapters.providers.items():
            token = secrets.token_urlsafe()
            account = self.post("account",label=name,provider=name,token=token)["id"]
            host = "one"
            ids=['1','2']
            if name=='ManageIt':
                ids=['proj1.vm','proj2.vm']
            if name=='Doprax':
                ids=['00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002']
            def provider_api(url,credential,method='GET',body=None,**params):
                self.assertEqual(credential,token)
                self.assertEqual(method,'GET')
                if name=='ManageIt':
                    if url.endswith('/projects'):
                        return dict(data=[dict(hash='proj1',name='A'),dict(hash='proj2',name='B')])
                    self.assertIn(url,[spec.url+'/projects/proj'+n+'/servers' for n in ('1','2')])
                    return dict(data=[dict(hash='vm',name=host,status='active',ips=[dict(ip='192.0.2.1')])])
                page=params["page"]
                if name=='Doprax':
                    self.assertEqual(url,spec.url+'/v2/services/instances/list/')
                    return dict(data=[dict(service_id=ids[page-1],name=host,status='running',public_ipv4='192.0.2.2')],
                                meta=dict(has_next=page==1))
                if name=="Linode" and url.endswith("/regions"):
                    return dict(data=[dict(id="de",country="de")],pages=1)
                self.assertEqual(url,spec.url)
                row=dict(id=page,name=host,status="active",location=dict(name="fsn1",country="DE"),public_net={},
                         region={"slug":"fra1"} if name=="DigitalOcean" else "de",networks=dict(v4=[]),ipv4=[])
                return {spec.collection:[row],"pages":2,"meta":{"pagination":{"next_page":2 if page==1 else None}},
                        "links":{"pages":{"next":page==1}}}
            with patch("adapters.call",side_effect=provider_api):
                self.assertEqual(self.post("test",id=account)["count"],2)
                for _ in range(2):
                    with self.client.session_transaction() as session:
                        csrf=session["csrf"]
                    preview=self.client.post("/api/import",json={"id":account},headers={"X-CSRF":csrf}).json
                    self.assertEqual(set(preview["data"]),set(ids))
                    self.post("import",id=account,confirm=preview["confirm"],selected=[ids[1]])
                sid=account+"-"+ids[1]
                self.post("server",id=sid,label="Local name",notes="kept")
                host="changed"
                self.post("refresh",id=account)
                servers=self.post("state")["servers"]
                self.assertNotIn(account+"-"+ids[0],servers)
                self.assertEqual(servers[sid]["name"],"changed")
                self.assertEqual(servers[sid]["label"],"Local name")
                self.assertEqual(servers[sid]["notes"],"kept")
            with patch("adapters.call",side_effect=adapters.Failure("rate")):
                self.post("refresh",id=account,expected=400)
                self.assertEqual(self.post("state")["servers"][sid]["status"],"stale")

    def test_provider_bridge(self):
        import provider_bridge as bridge
        with tempfile.TemporaryDirectory() as tmp:
            path=tmp+"/reader.sock"
            with bridge.Bridge(path,bridge.Handler) as reader:
                threading.Thread(target=reader.serve_forever,daemon=True).start()
                try:
                    for provider in adapters.providers:
                        with patch.object(adapters,"inventory",return_value={"42":{"name":"vm"}}) as call:
                            self.assertIn("42",bridge.fetch(path,provider,"test"))
                            self.assertEqual(call.call_args.args,(provider,"test"))
                    with patch("adapters.call",return_value={"id":7,"root_pass":"sensitive"}):
                        result=bridge.fetch(path,"Linode","test",dict(cmd="reboot",rid="22"))
                        self.assertEqual(result,dict(accepted=True,reference=7))
                    with self.assertRaises(adapters.Failure):
                        bridge.fetch(path,"Cloudflare","test")
                finally:
                    reader.shutdown()

    def test_provider_detach(self):
        token=secrets.token_urlsafe()
        with patch.dict(app.config,LOCAL_DNS=True,PROVIDER_SOCKET="/fake"),patch("provider_bridge.fetch",return_value={
                "94":dict(name="vm",region="fra",country="DE",address="192.0.2.15",provider="Hetzner",status="running")}):
            def confirmed(op,**data):
                with self.client.session_transaction() as session:
                    csrf=session["csrf"]
                res=self.client.post("/api/"+op,json=data,headers={"X-CSRF":csrf}).json
                return self.post(op,**data,confirm=res["confirm"])
            for i in range(2):
                key=self.post("account",provider="Hetzner",label="Project",token=token)["id"]
                confirmed("import",id=key,selected=["94"])
                if not i:
                    sid=key+"-94"
                self.assertEqual(self.post("state")["servers"][sid]["account"],key)
                confirmed("removeProvider",id=key)
                state=self.post("state")
                self.assertTrue(state["servers"][sid]["manual"])
                self.assertNotIn(key,state["accounts"])
                self.assertNotIn(key,state["connected"])
                self.assertNotIn(token,str(state))

    def test_capacities(self):
        for name,row in [("Hetzner",dict(server_type=dict(cores=2,memory=4,disk=80))),
                         ("DigitalOcean",dict(vcpus=2,memory=4096,disk=80)),
                         ("Linode",dict(specs=dict(vcpus=2,memory=4096,disk=81920)))]:
            self.assertEqual(adapters.capacity(name,row),dict(vcpus=2,ramGB=4,diskGB=80))

    def test_arvan(self):
        client=adapters.ArvanDNS("test")
        zone="example.org"
        row=dict(id="row-1",type="A",name="www",value=[{"ip":"192.0.2.1"}],cloud=False,ttl=120)
        record=dict(name="www.example.org",type="A",content="192.0.2.2",ttl=120,proxied=True)
        with patch.object(adapters,"call",return_value={"data":[{"domain":zone}]}) as call:
            self.assertEqual(client.zones(),[dict(id=zone,name=zone)])
            self.assertEqual(call.call_args.kwargs["scheme"],"Apikey")
            call.return_value={"data":[row]}
            self.assertEqual(client.records(zone)[0]["content"],"192.0.2.1")
            call.reset_mock()
            client.change(zone,"",record,lambda _:False)
            call.assert_not_called()
            for rid,item,method in [("",record,"POST"),("row-1",record,"PUT"),("row-1",None,"DELETE")]:
                client.change(zone,rid,item,lambda _:True)
                self.assertEqual(call.call_args.args[2],method)
            with self.assertRaises(adapters.Failure):
                client.records("../invalid")
            row["value"].append({"ip":"192.0.2.3"})
            self.assertTrue(client.records(zone)[0]["readonly"])
            with self.assertRaises(adapters.Failure):
                client.change(zone,"row-1",record,lambda _:True)

    def test_dns(self):
        cf = adapters.DNS(None)
        zone, rid = "a"*32,"b"*32
        with patch.object(cf,"send",return_value={"result":{"name":"example.org"}}) as send:
            cf.change(zone,rid,None,lambda _:False)
            self.assertEqual(send.call_count,1)
            cf.change(zone,rid,None,lambda _:True)
            self.assertEqual(send.call_args.args[1],"DELETE")

    @patch.dict(os.environ,LIGHTNET_TEMP_TESTS="1")
    def test_browser(self):
        server = make_server("127.0.0.1",0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page = browser.new_page()
            page.set_default_timeout(4000)
            page.goto(f"http://127.0.0.1:{server.server_port}")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.click("#lang")
            page.wait_for_selector("html[dir=ltr]")
            page.fill('[name=username]','admin')
            page.fill("[name=password]",self.password)
            page.click("#login button[type=submit]")
            page.wait_for_selector("[data-view=dashboard] .overview-totals")
            self.assertEqual(page.inner_text("h1"),"Dashboard")
            page.click(".overview-totals a[href='#servers']")
            page.wait_for_selector("[data-view=servers] .primary")
            def click(label):
                page.get_by_role("button",name=label,exact=True).click()
            def go(key):
                navigate(page,f"nav a[href='#{key}']")
                page.wait_for_selector(f"[data-view={key}]")
            def fields(**values):
                for key,val in values.items():
                    page.fill(f"#modal [name={key}]",val)
            self.assertEqual(page.inner_text("h1"),"Servers")
            self.assertEqual(page.locator("#users,#node,#user,nav a[href='#nodes'],nav a[href='#users']").count(),0)
            click("Add server")
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=480))
                page.wait_for_timeout(180)
                metrics=page.eval_on_selector('#modal',"""d=>{
                    const rect=sel=>d.querySelector(sel).getBoundingClientRect()
                    const pos=()=>[rect('.window-title').top,rect('.window-actions').bottom]
                    d.scrollTop=0
                    const start=pos()
                    d.scrollTop=9999
                    return [start,pos(),d.scrollTop,d.scrollWidth-d.clientWidth,
                        getComputedStyle(document.documentElement).overflow]
                }""")
                self.assertGreater(metrics[2],0)
                self.assertLessEqual(metrics[3],1)
                self.assertEqual(metrics[4],'hidden')
                for first,last in zip(*metrics[:2]):
                    self.assertAlmostEqual(first,last,delta=1)
            page.set_viewport_size(dict(width=1280,height=820))
            fields(label="Unsaved")
            page.keyboard.press("Escape")
            page.locator(".panel-question .confirm-actions button").first.click()
            self.assertEqual(page.input_value("#modal [name=label]"),"Unsaved")
            page.locator('#modal .window-title button').click()
            click("Discard")
            page.wait_for_selector('#modal',state='hidden')
            click("Add server")
            page.evaluate("window.inventoryDocument=true")
            fields(label="Berlin",address="bad host",country="de",region="Berlin",provider="Private",notes="test")
            self.assertEqual(page.input_value("#modal [name=country]"),"DE")
            click("Save")
            page.wait_for_selector(".panel-notice.failure:visible")
            fields(address="192.0.2.77")
            click("Save")
            page.wait_for_selector("strong:text('Berlin')")
            page.locator('[data-view=servers] tr').filter(has_text='Berlin').get_by_role('button',name='More').click()
            click("Edit")
            fields(label="Edge",address="edge.example.test",country="ir",region="Tehran",notes="new note")
            self.assertEqual(page.input_value("#modal [name=country]"),"IR")
            click("Save")
            page.wait_for_selector("strong:text('Edge')")
            self.assertTrue(page.evaluate("window.inventoryDocument"))
            self.assertEqual(page.locator(".country-all .country-count").inner_text(),"1")
            self.assertEqual(page.locator(".country-filters [data-country=IR]").count(),1)
            page.reload()
            page.wait_for_selector("text=edge.example.test")
            click("More")
            click("Details")
            self.assertIn("new note",page.inner_text(".server-details"))
            click("Close")
            # Reopen the same on-disk database in a fresh Python process.
            import subprocess,sys,time
            server.shutdown()
            server.server_close()
            proc=subprocess.Popen([sys.executable,"-m","flask","--app","app","run","--no-reload",
                "--host","127.0.0.1","--port",str(server.server_port)])
            self.addCleanup(proc.wait,timeout=5)
            self.addCleanup(proc.terminate)
            for _ in range(60):
                try:
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    navigate(page,"nav a[href='#servers']")
                    break
                except Exception:
                    time.sleep(.1)
            page.wait_for_selector("strong:text('Edge')")
            self.assertIn("edge.example.test",page.inner_text("[data-view=servers] tbody"))
            click("More")
            click("Details")
            self.assertIn("new note",page.inner_text(".server-details"))
            click("Close")
            page.fill("input[type=search]","nothing")
            self.assertEqual(page.locator("[data-view=servers] tbody tr").count(),0)
            page.fill("input[type=search]","edge")
            go("accounts")
            click("Add account")
            fields(label="Test provider")
            page.select_option("#modal [name=provider]","Hetzner")
            page.check("[name=fixture]")
            click("Save")
            page.wait_for_selector("strong:text('Test provider')")
            click("Test sample")
            page.wait_for_selector(".result:text('Sample')")
            for _ in range(2):
                go("accounts")
                click("Sample inventory")
                page.wait_for_selector("#modal tbody tr")
                self.assertEqual(page.locator("#modal input").count(),2)
                self.assertIn("2 vCPU",page.inner_text("#modal"))
                self.assertEqual(page.locator("#modal .region-label .country-flag").count(),2)
                page.locator("#modal input").first.check()
                click("Import selected")
                page.wait_for_selector("[data-view=servers] strong:text('sample-hetzner-1')")
                self.assertEqual(page.locator("[data-view=servers] tbody tr").count(),2)
            go("accounts")
            click("Refresh imported")
            page.wait_for_selector("strong:text('Test provider')")
            go("tunnels")
            click("New profile")
            choices=page.locator("[name=source] option").all_text_contents()
            self.assertEqual(len(choices),1)
            self.assertIn("Edge",choices[0])
            self.assertIn("sample-",page.inner_text("[name=destination] option"))
            for index,name in enumerate(("Edge","sample-")):
                picker=page.locator(".endpoint-picker").nth(index)
                picker.locator("summary").click()
                self.assertGreater(picker.locator("strong").count(),0)
                picker.locator("button").filter(has_text=name).click()
                self.assertIn(name,picker.locator("summary").inner_text())
            self.assertGreater(page.locator(".endpoint-picker summary img").count(),0)
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                boxes=page.locator('#modal .endpoint-picker summary').evaluate_all('els=>els.map(el=>el.getBoundingClientRect().toJSON())')
                self.assertEqual(boxes[0]['y'],boxes[1]['y'])
                self.assertLess(boxes[0]['x'],boxes[1]['x'])
            page.click('.wizard-next')
            self.assertEqual(page.locator("[name=kind] option").all_text_contents(),["backhaul","Backpack"])
            tabs=page.locator('#modal .engine-switch button')
            self.assertEqual(tabs.all_text_contents(),['Backhaul','Backpack'])
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                self.assertEqual(tabs.first.bounding_box()['y'],tabs.last.bounding_box()['y'])
            original_theme=page.evaluate("document.body.classList.contains('dark')")
            for dark in (True,False):
                self.assertTrue(page.evaluate("""dark=>{
                    document.body.classList.toggle('dark',dark)
                    return [...document.querySelectorAll('#modal .protocol-step button')].every(b=>{
                        const rgb=getComputedStyle(b).backgroundColor.match(/[0-9.]+/g).slice(0,3).map(Number)
                        return Math.max(...rgb)-Math.min(...rgb)<25
                    })
                }""",dark))
            page.evaluate("dark=>document.body.classList.toggle('dark',dark)",original_theme)
            page.click('#modal [data-engine="Backpack"]')
            backpack_labels=page.locator("[name=transport] option").all_text_contents()
            self.assertEqual(backpack_labels[-2:],["PCK","XDI"])
            del backpack_labels[-2:]
            self.assertEqual(backpack_labels,["TCP","TCPMux","WS","WSMux","QUIC","WSS","WSSMux","Stealth","KCP + FEC","UDP","Native","XHTTP","Vision"])
            page.click('[data-transport="vision"]')
            tabs.first.click()
            tabs.last.click()
            self.assertEqual(page.input_value('[name=transport]'),'vision')
            self.assertTrue(page.is_visible("[name=visionDomain]"))
            page.click('.wizard-back')
            page.check('[name=direction][value=direct]')
            page.click('.wizard-next')
            self.assertEqual(page.input_value("[name=direction]:checked"),"direct")
            self.assertEqual(page.locator("[name=ipxProfile] option").count(),11)
            page.select_option("[name=ipxProfile]","sit")
            self.assertEqual(page.input_value("[name=tunLocal]"),"fd77::1")
            page.click('.wizard-back')
            page.check('[name=direction][value=reverse]')
            page.click('.wizard-next')
            page.click('[data-transport="wsmux"]')
            self.assertFalse(page.is_visible("[name=visionDomain]"))
            self.assertTrue(page.is_visible("[name=portForward]"))
            page.click('.wizard-next')
            page.set_viewport_size(dict(width=360,height=800))
            self.assertTrue(page.evaluate("document.querySelector('#modal').scrollWidth<=document.querySelector('#modal').clientWidth"))
            page.check('[name=performance][value=balance]')
            page.click('.wizard-next')
            click("Save")
            page.set_viewport_size(dict(width=1280,height=820))
            page.wait_for_selector("td:text('Backpack · WSMux')")
            click("More")
            click("Edit")
            self.assertTrue(page.is_checked('[name=performance][value=balance]'))
            self.assertEqual(page.input_value("[name=transport]"),"wsmux")
            page.click('.wizard-next')
            page.click('#modal [data-engine="Lightnet"]')
            modes=page.locator("[name=transport] option").all_text_contents()
            self.assertEqual(modes,["TCP","TCPMux","XTCPMux","WSS","WSSMux","XWSMux","QUIC"])
            self.assertEqual(page.locator("[name=transport] option").count(),7)
            page.click('.wizard-back')
            page.check('[name=direction][value=direct]')
            page.click('.wizard-next')
            self.assertTrue(page.is_visible("[name=ipxProfile]"))
            self.assertTrue(page.is_visible("[name=tunLocal]"))
            self.assertTrue(page.is_visible("[name=tunRemote]"))
            self.assertEqual(page.input_value("[name=mtu]"),"1400")
            self.assertFalse(page.is_visible("[name=portForward]"))
            page.click('.wizard-back')
            page.check('[name=direction][value=reverse]')
            page.click('.wizard-next')
            page.click('[data-transport="ws-yamux"]')
            self.assertIn("Tunnel port · Source",page.inner_text("#modal"))
            page.click('.wizard-next')
            page.click('.wizard-next')
            click("Save")
            page.wait_for_selector("td:text('backhaul · XWSMux · Reverse')")
            self.assertNotIn("Profile only",page.inner_text("[data-view=tunnels]"))
            click("Test tunnels")
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                boxes=page.locator('#test-window .endpoint-picker summary').evaluate_all('els=>els.map(el=>el.getBoundingClientRect().toJSON())')
                self.assertEqual(boxes[0]['y'],boxes[1]['y'])
                self.assertLess(boxes[0]['x'],boxes[1]['x'])
            self.assertFalse(page.is_visible('#test-window .direction-cards'))
            path_bar=page.locator('.path-switch')
            before=path_bar.evaluate('el=>el.offsetTop')
            page.locator('#test-window .endpoint-picker summary').first.click()
            self.assertEqual(before,path_bar.evaluate('el=>el.offsetTop'))
            page.locator('#test-window .endpoint-picker summary').first.click()
            quick_calls=[]
            unavailable=set()
            def quick_probe(route):
                payload=route.request.post_data_json
                quick_calls.append(payload)
                if payload['pathVersion'] in unavailable:
                    return route.fulfill(status=400,json={'error':'testAddress'})
                route.fulfill(json={'data':{'ping':12,'mbps':70,'ms':14}})
            engine_installs=[]
            def engine_check(route):
                missing=not engine_installs
                route.fulfill(json={'data':{'lightnet-link':{'status':'current'},'backpack':{'status':'missing' if missing else 'current'}}})
            page.route("**/api/engineStatus",engine_check)
            page.route("**/api/installEngine",lambda r:engine_installs.append(r.request.post_data_json) or r.fulfill(json={'data':{'ok':True}}))
            page.route("**/api/pathTest",quick_probe)
            page.click('[data-path="both"]')
            page.fill('[data-address="4"]','8.8.8.8')
            page.fill('[data-address="6"]','2606:4700:4700::1111')
            click('Start test')
            page.fill('.vision-prompt input','bad-domain')
            page.click('.vision-prompt .primary')
            self.assertFalse(quick_calls)
            page.fill('.vision-prompt input','test.example')
            page.click('.vision-prompt .primary')
            page.wait_for_selector('.engine-preflight .primary')
            self.assertFalse(quick_calls)
            rows=page.locator('.engine-preflight .engine-need')
            rows.last.locator('select').select_option('url')
            rows.first.locator('.engine-single').click()
            rows.first.locator('progress[value="100"]').wait_for()
            self.assertEqual(len(engine_installs),1)
            self.assertFalse(quick_calls)
            rows.last.locator('select').select_option('panel')
            page.click('.engine-preflight .primary')
            page.wait_for_selector('.engine-preflight',state='detached')
            self.assertEqual([x['engine'] for x in engine_installs],['backpack','backpack'])
            page.wait_for_selector('.ranking tbody tr:nth-child(42)',timeout=15000)
            self.assertEqual([x['pathVersion'] for x in quick_calls],[4]*36+[6]*10)
            self.assertEqual(quick_calls[-1]['sourceAddress'],'2606:4700:4700::1111')
            self.assertEqual({x['direction'] for x in quick_calls},{'direct','reverse'})
            self.assertEqual([x['trial'] for x in quick_calls if x.get('visionDomain')=='test.example'],['backpack:vision','backpack:tun/sni'])
            page.click('#test-window .wizard-back')
            unavailable.add(6)
            quick_calls.clear()
            click('Start test')
            page.click('.vision-prompt button:not(.primary):text("Skip")')
            page.wait_for_selector('#test-window .path-failure',timeout=15000)
            page.wait_for_selector('#test-window .wizard-back')
            self.assertEqual([x['pathVersion'] for x in quick_calls],[4]*34+[6]*2)
            self.assertFalse(any(x.get('trial') in ['backpack:vision','backpack:tun/sni'] for x in quick_calls))
            self.assertIn('IPv6',page.locator('#test-window .path-failure').first.inner_text())
            self.assertIn('IPv4',page.inner_text('.ranking tbody'))
            unavailable.clear()
            page.click('#test-window .wizard-back')
            page.click('[data-path="one"]')
            self.assertEqual(page.input_value('[data-address="one"]'),'8.8.8.8')
            page.fill('[data-address="one"]','2606:4700:4700::1111')
            quick_calls.clear()
            click('Start test')
            page.wait_for_selector('.ranking tbody tr:nth-child(8)')
            self.assertEqual([x['pathVersion'] for x in quick_calls],[6]*10)
            page.click('#test-window .wizard-back')
            quick_calls.clear()
            page.check('[name=performance][value=compare]')
            click('Start test')
            page.wait_for_selector('.ranking tbody tr:nth-child(24)')
            self.assertEqual(len(quick_calls),26)
            for key in {x['trial'] for x in quick_calls if 'trial' in x}:
                self.assertEqual([x['performance'] for x in quick_calls if x.get('trial')==key],
                                 ['balance','turbo','aggressive'])
            page.unroute("**/api/pathTest",quick_probe)
            page.click('#test-window .wizard-back')
            page.click('[data-path="6"]')
            click('Advanced')
            self.assertTrue(page.is_disabled('#test-window [data-engine=Lightnet]'))
            self.assertTrue(page.is_visible('input[value="backpack:tcp"]'))
            page.click('#test-window .wizard-back')
            page.click('[data-path="both"]')
            groups=page.locator("#test-window .engine-switch button")
            page.click('#test-window .wizard-next')
            page.check('[name=direction][value=direct]')
            self.assertTrue(page.is_checked("[name=direction][value=direct]"))
            self.assertEqual(groups.count(),2)
            self.assertTrue(all('TUN' in title for title in page.locator('#test-window .engine-panel').evaluate_all("els=>els.map(el=>el.getAttribute('aria-label'))")))
            self.assertEqual(page.locator("input[data-trial]").count(),15)
            self.assertTrue(page.is_visible('[name=testPort]'))
            self.assertEqual(page.locator(".choices > .test-selection").count(),0)
            toggle=page.locator(".engine-panel:visible .test-selection button")
            toggle.click()
            self.assertEqual(page.locator("input[data-trial]:checked").count(),4)
            toggle.click()
            groups.last.click()
            toggle.click()
            self.assertEqual(page.locator("input[data-trial]:checked").count(),11)
            self.assertTrue(page.get_by_text("Your HTTPS domain for SNI").is_visible())
            toggle.click()
            direct_requests=[]
            def direct_probe(route):
                payload=route.request.post_data_json
                if 'trial' in payload:
                    direct_requests.append(payload)
                route.fulfill(json={'data':{'ms':14,'ping':11,'mbps':52 if payload.get('trial')=='backpack:tun/awg' else 41}})
            page.route("**/api/pathTest",direct_probe)
            for i,trial in enumerate(['lightnet-link:tun/tcp','backpack:tun/awg']):
                groups.nth(i).click()
                page.check(f'input[value="{trial}"]')
            page.click('#test-window .wizard-next')
            page.check('[name=performance][value=balance]')
            click("Run selected tests")
            page.wait_for_selector(".ranking tbody tr:nth-child(2)")
            self.assertEqual(len(direct_requests),2)
            self.assertTrue(all(x['direction']=='direct' and x['performance']==('auto' if x['trial']=='backpack:tun/awg' else 'balance') and 'id' not in x for x in direct_requests))
            best=page.locator('.ranking tbody tr').first
            self.assertIn('52 Mbps',best.inner_text())
            self.assertIn('ICMP 11 ms',best.inner_text())
            page.unroute("**/api/pathTest",direct_probe)
            best.get_by_role('button',name='Create tunnel').click()
            self.assertTrue(page.is_visible('.wizard-review'))
            self.assertFalse(page.is_visible('[name=portForward]'))
            self.assertEqual(page.input_value('[name=ipxProfile]'),'awg')
            self.assertEqual(page.input_value('[name=transport]'),'tun')
            page.keyboard.press('Escape')
            click('Test tunnels')
            page.click('#test-window .wizard-next')
            page.check('[name=direction][value=direct]')
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                left,right=[el.bounding_box() for el in page.locator(".direction-cards label").all()]
                self.assertEqual(left['y'],right['y'])
                self.assertNotEqual(left['x'],right['x'])
            page.locator('.direction-cards label').last.click()
            self.assertEqual(groups.count(),2)
            self.assertFalse(any('TUN' in title for title in page.locator('#test-window .engine-panel').evaluate_all("els=>els.map(el=>el.getAttribute('aria-label'))")))
            toggle=page.locator(".engine-panel:visible .test-selection button")
            independent = page.locator("#test-window input[value^='lightnet-link:']")
            self.assertEqual(independent.count(),7)
            self.assertEqual(independent.locator("..").all_text_contents(),["backhaul · "+x for x in modes if x!="TUN"])
            self.assertEqual(page.locator("#test-window input[value^='backpack:']").locator("..").all_text_contents(),["Backpack · "+x for x in backpack_labels])
            self.assertTrue(all("backhaul ·" in label for label in independent.locator("..").all_text_contents()))
            self.assertEqual(page.locator("#test-window select").count(),2)
            self.assertEqual(page.locator(".endpoint-picker").count(),2)
            self.assertEqual(page.locator(".endpoint-menu button").count(),2)
            self.assertIn("Edge",page.locator(".endpoint-picker summary").first.inner_text())
            self.assertGreater(page.locator(".endpoint-menu button img").count(),0)
            calls=[]
            def fixture(route):
                self.assertEqual(route.request.post_data_json["testPort"],47659)
                trial=route.request.post_data_json.get("trial")
                if trial:
                    self.assertEqual(route.request.post_data_json["direction"],"reverse")
                    self.assertEqual(route.request.post_data_json["performance"],"balance")
                calls.append(trial)
                if trial=="backpack:ws":
                    return route.fulfill(status=400,json={"error":"noPath"})
                result={"ping":8} if not trial else {"ms":5,"mbps":90 if trial.endswith(":quic") else 20}
                route.fulfill(json={"data":result})
            page.route("**/api/pathTest",fixture)
            groups.last.click()
            toggle.click()
            self.assertTrue(page.get_by_text("Your HTTPS domain for Vision").is_visible())
            self.assertEqual(page.locator("input[data-trial]:checked").count(),13)
            toggle.click()
            groups.first.click()
            page.check('input[value="lightnet-link:ws-smux"]')
            groups.nth(1).click()
            self.assertEqual(groups.nth(0).locator('small').inner_text(),'1')
            self.assertFalse(page.is_visible('input[value="lightnet-link:ws-smux"]'))
            for name in ("tcp","ws","quic"):
                page.check(f'input[value="backpack:{name}"]')
            self.assertEqual(page.get_attribute("[name=testPort]","placeholder"),"46123")
            page.fill("[name=testPort]","47659")
            selectors=page.locator("#test-window select:not([name])")
            previous=[el.input_value() for el in selectors.all()]
            self.assertEqual(page.get_by_role("button",name="Swap source and destination").count(),0)
            self.assertEqual(page.locator("input[data-trial]:checked").count(),4)
            page.evaluate("""()=>{
                const original=window.fetch
                window.fetch=(url,options)=>{
                    if(url==='/api/pathTest'){
                        window.pendingId=JSON.parse(options.body).requestId
                        return new Promise(resolve=>window.finishTest=()=>resolve(Response.json({data:{stopped:true}})))
                    }
                    if(url==='/api/stopPathTest'){
                        window.stopId=JSON.parse(options.body).requestId
                        window.fetch=original
                        window.finishTest()
                        return Promise.resolve(Response.json({data:{accepted:true}}))
                    }
                    return original(url,options)
                }
            }""")
            page.click('#test-window .wizard-next')
            page.check('[name=performance][value=balance]')
            click("Run selected tests")
            click("Run in background")
            page.wait_for_selector('#test-window',state='detached')
            click("Test tunnels")
            click("Stop test")
            page.wait_for_selector('#test-window .results span:text("Stopped")')
            self.assertTrue(page.evaluate("!!window.pendingId && window.pendingId===window.stopId"))
            self.assertFalse(calls)
            page.evaluate("""()=>{
                const original=window.fetch
                window.fetch=async(url,options)=>{
                    if(url==='/api/pathTest' && JSON.parse(options.body).trial==='backpack:tcp'){
                        await new Promise(resolve=>window.continueQueue=resolve)
                        window.fetch=original
                    }
                    return original(url,options)
                }
            }""")
            click("Run selected tests")
            page.wait_for_selector(".ranking tbody tr")
            page.keyboard.press("Escape")
            page.wait_for_selector('#test-window',state='detached')
            self.assertIn("2 / 4",page.inner_text(".test-progress"))
            page.click(".test-progress")
            self.assertEqual(page.locator(".ranking tbody tr").count(),1)
            page.click('#test-window .window-title button')
            page.wait_for_selector('#test-window',state='detached')
            click("New profile")
            page.evaluate("window.continueQueue()")
            page.wait_for_selector(".test-progress:not(.running)")
            page.click('.wizard-next')
            self.assertTrue(page.is_visible('#modal [name=portForward]'))
            self.assertEqual(page.inner_text('#modal .error'),'')
            page.keyboard.press("Escape")
            click("Test tunnels")
            page.wait_for_selector(".ranking tbody tr:nth-child(4)")
            self.assertCountEqual(calls,[None,"lightnet-link:ws-smux","backpack:tcp","backpack:ws","backpack:quic"])
            self.assertIn("QUIC",page.locator(".ranking tbody tr").first.inner_text())
            self.assertIn("No verified",page.locator(".ranking tbody tr").last.inner_text())
            page.locator(".ranking tbody tr").filter(has_text="backhaul").get_by_role("button",name="Create tunnel").click()
            self.assertEqual(page.input_value("[name=direction]:checked"),"reverse")
            self.assertTrue(page.is_checked('[name=performance][value=balance]'))
            self.assertTrue(page.is_visible('.wizard-review'))
            self.assertTrue(page.is_visible('[name=portForward]'))
            self.assertEqual(page.input_value('[name=portForward]'),'')
            self.assertFalse(page.locator('[name=portForward]').evaluate('el=>el.checkValidity()'))
            self.assertEqual(page.input_value("[name=transport]"),"ws-smux")
            self.assertEqual(page.input_value("[name=port]"),"47659")
            self.assertEqual(page.input_value("[name=source]"),previous[0])
            self.assertEqual(page.input_value("[name=destination]"),previous[1])
            page.keyboard.press("Escape")
            click("Test tunnels")
            page.click('#test-window .wizard-next')
            page.locator('.direction-cards label').last.click()
            groups.nth(1).click()
            page.check('input[value="backpack:quic"]')
            page.fill("[name=testPort]","47659")
            page.click('#test-window .wizard-next')
            compared=[]
            def compare_probe(route):
                payload=route.request.post_data_json
                if not payload.get('trial'):
                    return route.fulfill(json={'data':{'ping':16}})
                compared.append(payload['performance'])
                speed,ms={'balance':(45,8),'turbo':(95,10),'aggressive':(100,90)}[payload['performance']]
                route.fulfill(json={'data':{'mbps':speed,'ms':ms,'ping':16}})
            page.route("**/api/pathTest",compare_probe)
            page.check('[name=performance][value=compare]')
            click("Run selected tests")
            page.wait_for_selector('.ranking tbody tr:nth-child(3)')
            self.assertEqual(compared,['balance','turbo','aggressive'])
            winner=page.locator(".ranking tbody tr").first
            self.assertIn('Turbo',winner.inner_text())
            self.assertIn('Score',winner.inner_text())
            winner.get_by_role("button",name="Create tunnel").click()
            page.unroute("**/api/pathTest",compare_probe)
            self.assertTrue(page.is_checked('[name=performance][value=turbo]'))
            self.assertEqual(page.input_value("[name=port]"),"47659")
            self.assertEqual(page.input_value("[name=kind]"),"Backpack")
            self.assertEqual(page.input_value("[name=transport]"),"quic")
            self.assertEqual(page.input_value("[name=direction]:checked"),"reverse")
            self.assertTrue(page.is_enabled("[name=direction][value=direct]"))
            page.fill('[name=portForward]','8080=8081')
            click('Edit settings')
            page.locator('.direction-cards label').first.click()
            self.assertEqual(page.input_value("[name=transport]"),"tun")
            page.click('.wizard-next')
            self.assertTrue(page.is_visible("[name=ipxProfile]"))
            page.click('.wizard-back')
            page.locator('.direction-cards label').last.click()
            self.assertEqual(page.input_value("[name=transport]"),"tcp")
            self.assertEqual(page.input_value("[name=source]"),previous[0])
            self.assertEqual(page.input_value("[name=destination]"),previous[1])
            self.assertEqual(page.input_value("[name=port]"),"47659")
            page.click('.wizard-next')
            page.click('#modal [data-engine="Lightnet"]')
            self.assertEqual(page.input_value("[name=port]"),"47659")
            self.assertEqual(page.locator("[name=transport] option").count(),7)
            page.click('.wizard-back')
            page.check('[name=direction][value=direct]')
            page.click('.wizard-next')
            self.assertTrue(page.is_visible("[name=tunRemote]"))
            self.assertFalse(page.is_visible("[name=portForward]"))
            self.assertTrue(page.is_visible("[name=ipxProfile]"))
            self.assertEqual(page.locator("[name=ipxProfile] option").count(),4)
            page.select_option("[name=ipxProfile]","gre")
            self.assertIn("No encryption",page.inner_text("#modal"))
            self.assertFalse(page.is_visible("[name=port]"))
            self.assertFalse(page.is_visible(".direction-cards"))
            page.click('.wizard-back')
            page.check('[name=direction][value=reverse]')
            page.click('.wizard-next')
            page.click('[data-transport="ws-smux"]')
            page.fill("[name=portForward]","8080,8081=9191,9000-9003")
            self.assertEqual(page.locator("#modal [name=target],#modal [name=forward]").count(),0)
            page.click('.wizard-next')
            page.click('.wizard-next')
            click("Save")
            page.wait_for_selector("td:text('backhaul · WSSMux')")
            self.assertEqual(page.get_by_role("button",name="Start",exact=True).count(),2)
            xws=page.locator("[data-view=tunnels] tr").filter(has_text="XWSMux")
            self.assertNotIn("Last error",page.inner_text("[data-view=tunnels] thead"))
            log_calls=[]
            def journal(route):
                log_calls.append(route.request.post_data_json["id"])
                route.fulfill(json={"data":{
                    "source":{"status":"live","rows":[[1500,"event "+str(len(log_calls))]]},
                    "destination":{"status":"live","rows":[[2000,"<b>destination</b>"]]}}})
            page.route("**/api/tunnelLogs",journal)
            xws.locator(".server-more").click()
            click("Live logs")
            page.wait_for_selector(".log-dialog pre:text('event 2')")
            self.assertIn("<b>destination</b>",page.inner_text(".log-dialog pre"))
            self.assertEqual(len(set(log_calls)),1)
            click("Close")
            page.wait_for_timeout(1700)
            self.assertEqual(len(log_calls),2)
            page.unroute("**/api/tunnelLogs",journal)
            xws.locator(".server-more").click()
            xws.get_by_role("button",name="Inspect").click()
            self.assertIn("edge.example.test",page.inner_text("#modal"))
            self.assertIn("XWSMux",page.inner_text("#modal"))
            click("Close")
            click("New profile")
            page.check('[name=direction][value=direct]')
            page.click('.wizard-next')
            page.select_option("[name=ipxProfile]","gre")
            page.fill("[name=mtu]","1360")
            page.click('.wizard-next')
            click("Save")
            row=page.locator("[data-view=tunnels] tr").filter(has_text="TUN / GRE")
            row.wait_for()
            self.assertEqual(row.get_by_role("button",name="Start",exact=True).count(),1)
            row.locator(".server-more").click()
            row.get_by_role("button",name="Edit").click()
            self.assertEqual(page.input_value("[name=ipxProfile]"),"gre")
            self.assertEqual(page.input_value("[name=mtu]"),"1360")
            page.keyboard.press("Escape")
            go("topology")
            page.wait_for_selector(".graph-edge")
            self.assertEqual(page.locator(".graph-node").count(),2)
            self.assertEqual(page.locator(".graph-node .country-flag").count(),2)
            self.assertEqual(page.locator(".graph-edge.down").count(),3)
            self.assertEqual(page.locator(".graph-edge.down .line").first.evaluate("el=>getComputedStyle(el).stroke"),"rgb(221, 65, 75)")
            page.locator('.graph-key button:has(.down)').click()
            self.assertEqual(page.inner_text('.graph-key button:has(.down) bdi'),'3')
            page.locator('.graph-key button:has(.up)').click()
            self.assertEqual(page.locator('.graph-edge').count(),0)
            page.get_by_text('Reset filters',exact=True).click()
            page.get_by_role('button',name='Zoom in',exact=True).click()
            self.assertIn('125%',page.inner_text('.map-controls'))
            page.get_by_text('125%',exact=True).click()
            page.get_by_role('button',name='Expand',exact=True).click()
            page.wait_for_selector('.expanded .routes')
            page.keyboard.press('Escape')
            page.wait_for_selector('.expanded .routes',state='detached')
            page.keyboard.press('Control+k')
            page.fill('.quick-nav input','topol')
            self.assertEqual(page.locator('.jump-results a:visible').count(),1)
            page.keyboard.press('Enter')
            page.locator(".graph-edge polygon").first.click()
            self.assertIn("Stopped",page.inner_text(".graph-info").title())
            self.assertIn("Edge",page.inner_text(".routes"))
            self.assertIn("sample-hetzner",page.inner_text(".routes"))
            page.check("[data-view=topology] input")
            self.assertEqual(page.locator(".graph-edge").count(),0)
            page.uncheck("[data-view=topology] input")
            go("dns")
            self.assertEqual(page.inner_text("h1"),"CDN")
            page.wait_for_selector("[data-view=dns] aside")
            self.assertEqual(page.locator("[data-view=dns] .cdn-switch button").evaluate_all("bs=>bs.map(b=>b.getAttribute('aria-label'))"),["Cloudflare","ArvanCloud"])
            click("Add account")
            self.assertEqual(page.input_value('#modal [name=provider]'),'Cloudflare')
            page.keyboard.press("Escape")
            go("notes")
            page.fill("#note textarea","یادداشت نمونه")
            page.select_option("#note [name=servers]", label="Edge")
            page.click("#note button.primary")
            page.wait_for_selector("#notes p")
            self.assertIn("Edge",page.inner_text("#notes"))
            page.locator('#notes').get_by_role('button',name='Edit').click()
            page.fill('#note [name=title]','Edge guide')
            page.click('#note .primary')
            page.wait_for_selector('#notes strong:text("Edge guide")')
            page.locator('#notes').get_by_role('button',name='Pin',exact=True).click()
            page.wait_for_selector('#notes .badge:text("Pinned")')
            page.fill('.notes-tools input','missing')
            self.assertFalse(page.is_visible('#notes p'))
            page.fill('.notes-tools input','edge')
            self.assertTrue(page.is_visible('#notes p'))
            page.fill('.notes-tools input','')
            page.select_option('.notes-tools select:first-of-type','none')
            self.assertFalse(page.is_visible('#notes p'))
            page.select_option('.notes-tools select:first-of-type','pin')
            self.assertTrue(page.is_visible('#notes p'))
            go("backup")
            self.assertEqual(page.inner_text("h1"),"Backup & Restore")
            page.click("#generate-key")
            recovery_key=page.input_value("#backup [name=key]")
            self.assertRegex(recovery_key,r"^[A-Za-z0-9_-]{43}$")
            page.click("#reveal-key")
            self.assertEqual(page.get_attribute("#backup [name=key]","type"),"text")
            self.assertFalse(page.eval_on_selector("#backup","form=>form.checkValidity()"))
            page.check("#key-reminder input")
            with page.expect_download() as download:
                page.click("#backup [value=export]")
            page.fill("#backup [name=key]",recovery_key)
            page.set_input_files("#backup [name=archive]", download.value.path())
            page.click("#backup [value=restore]")
            page.evaluate('window.restoreDocument=true')
            with page.expect_response(lambda response: response.url.endswith(('/api/autoBackup','/api/restore')) and 'confirm' in response.request.post_data_json):
                page.get_by_role("button",name="Restore backup",exact=True).click()
            self.assertTrue(page.evaluate('window.restoreDocument'))
            go("notes")
            self.assertEqual(page.inner_text("#notes p"),"یادداشت نمونه")
            self.assertIn('Edge guide',page.inner_text('#notes'))
            self.assertIn('Pinned',page.inner_text('#notes'))
            page.locator('#notes').get_by_role('button',name='Delete').click()
            click('Cancel')
            page.locator('#notes').get_by_role('button',name='Delete').click()
            click('Delete note')
            page.wait_for_selector('#notes p',state='detached')
            for direction in ("ltr","rtl"):
                if direction=="rtl":
                    page.click("#lang")
                    page.wait_for_selector("html[dir=rtl]")
                    page.reload()
                for width in (360,1280):
                    page.set_viewport_size(dict(width=width,height=800))
                    self.assertEqual(page.get_attribute("html","dir"),direction)
                    for section in ["dashboard","servers","accounts","dns","topology","tunnels","settings","audit","backup","notes"]:
                        go(section)
                        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (section,width,direction))
                    go("servers")
                    page.wait_for_selector("strong:text('Edge')")
                    self.assertEqual(page.locator("[data-view=servers] tbody tr").count(),2)
                    page.wait_for_function("document.querySelector('[data-view=servers] td img[src$=\"de.svg\"]')?.naturalWidth > 0")
                    flags=page.locator(".country-filters button")
                    self.assertEqual(flags.count(),3)
                    all_button=flags.first
                    total_count='2' if direction=='ltr' else '۲'
                    self.assertEqual(all_button.get_attribute('aria-label'),('All' if direction=='ltr' else 'همه')+' · '+total_count)
                    self.assertEqual(all_button.get_attribute('aria-pressed'),'true')
                    self.assertEqual(flags.locator('.country-count').all_text_contents(),[total_count]+['1' if direction=='ltr' else '۱']*2)
                    de=page.locator(".country-filters [data-country=DE]")
                    ir=page.locator(".country-filters [data-country=IR]")
                    self.assertTrue(de.locator("img").evaluate("el=>getComputedStyle(el).borderRadius==='50%' && el.width===el.height"))
                    de.click()
                    self.assertEqual(de.get_attribute('aria-pressed'),'true')
                    listed=page.locator('[data-view=servers] tbody tr')
                    self.assertEqual(listed.count(),1)
                    self.assertIn("sample-hetzner",listed.inner_text())
                    regions=page.locator('[data-view=servers] select').nth(1)
                    self.assertTrue(regions.locator('option[value=Tehran]').is_disabled())
                    regions.select_option('Berlin')
                    ir.click()
                    self.assertEqual(regions.input_value(),'')
                    self.assertIn('Edge',listed.inner_text())
                    self.assertEqual(de.get_attribute('aria-pressed'),'false')
                    ir.click()
                    self.assertEqual(listed.count(),2)
                    self.assertFalse(regions.locator('option[value=Berlin]').is_disabled())
                    de.click()
                    regions.select_option('Berlin')
                    page.fill('[data-view=servers] input[type=search]','nothing')
                    self.assertEqual(listed.count(),0)
                    self.assertEqual(all_button.locator('.country-count').inner_text(),total_count)
                    all_button.click()
                    self.assertEqual(listed.count(),2)
                    self.assertEqual(regions.input_value(),'')
                    self.assertEqual(all_button.get_attribute('aria-pressed'),'true')
                    page.click("[data-view=servers] .primary")
                    self.assertTrue(page.evaluate("document.querySelector('#modal').scrollWidth <= document.querySelector('#modal').clientWidth"))
                    page.keyboard.press("Escape")
                    edge=page.locator("[data-view=servers] tbody tr").filter(has_text="Edge").first
                    uptime=edge.locator("td:has(bdi) + td.server-uptime")
                    self.assertEqual(uptime.get_attribute("data-label"),"Uptime" if direction=="ltr" else "آپ‌تایم")
                    self.assertAlmostEqual(edge.locator("td:has(bdi)").bounding_box()["y"],uptime.bounding_box()["y"],delta=1)
                    if width>720:
                        uptime.hover()
                        self.assertTrue(uptime.evaluate("""el=>getComputedStyle(el).display==='table-cell' &&
                            el.offsetHeight===el.parentElement.offsetHeight"""))
                        columns=page.locator("[data-view=servers] .list table").evaluate_all("""
                            tables=>tables.map(t=>Array.from(t.tBodies[0].rows[0].cells,
                                c=>c.getBoundingClientRect().x))""")
                        self.assertEqual(len(columns),2)
                        self.assertEqual(columns[0],columns[1])
                        positions=page.locator('[data-view=servers] .copy-address button').evaluate_all("els=>els.map(e=>e.getBoundingClientRect().x)")
                        self.assertEqual(len(set(positions)),1)
                    for actions in page.locator('[data-view=servers] .server-actions').all():
                        self.assertTrue(actions.evaluate("""el=>{
                            const buttons=[...el.querySelectorAll(':scope > button')]
                            return buttons.length===3 && new Set(buttons.map(b=>b.offsetTop)).size===1 && el.scrollWidth<=el.clientWidth
                        }"""))
                    copy=edge.locator('.copy-address button')
                    page.mouse.move(0,0)
                    self.assertEqual(copy.evaluate('el=>getComputedStyle(el).opacity'),'1')
                    self.assertTrue(edge.locator('.copy-address').evaluate("""el=>{
                        const address=el.querySelector('bdi').getBoundingClientRect()
                        const button=el.querySelector('button').getBoundingClientRect()
                        return Math.abs(address.left-button.right-8)<1 && button.width===24 && button.height===24
                    }"""))
                    more=page.locator(".server-more").first
                    more.click()
                    menu=page.locator(".server-menu:visible")
                    self.assertEqual(menu.locator("button").count(),5)
                    self.assertTrue(menu.evaluate("el=>{const r=el.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth && r.top>=0 && r.bottom<=innerHeight}"))
                    page.keyboard.press("Escape")
                    self.assertEqual(menu.count(),0)
                    more.click()
                    page.locator(".details-button").first.click()
                    page.wait_for_selector(".server-details[open]")
                    self.assertTrue(page.evaluate("document.querySelector('.server-details').scrollWidth <= document.querySelector('.server-details').clientWidth"))
                    page.keyboard.press("Escape")
            go("tunnels")
            row=page.locator("[data-view=tunnels] tr").filter(has_text="TUN / GRE")
            for confirm_delete in (False,True):
                row.locator(".server-more").click()
                row.get_by_role("button",name="حذف",exact=True).click()
                page.locator(".panel-question[open]").wait_for()
                self.assertFalse(page.is_visible("#modal"))
                click("تأیید حذف" if confirm_delete else "انصراف")
            page.wait_for_selector("[data-view=tunnels] tbody tr")
            row.wait_for(state="detached")
            self.assertEqual(len(self.post("state")["tunnels"]),2)
            # Supply status fixtures to the browser only. No tunnel operations.
            graph_state=self.post("state")
            first,second=sorted(graph_state["servers"],key=lambda k:graph_state["servers"][k]["country"]!="IR")
            profile=next(iter(graph_state["tunnels"].values()))
            graph_state["tunnels"]={str(i):dict(profile,source=first,destination=second,
                transport="tcp",kind="Lightnet",ipxProfile="",managed=True,status=status,
                direction=direction,error="") for i,(status,direction) in enumerate([
                    ("running","direct"),("partial","reverse"),("unknown","direct")])}
            graph_state["sshEnabled"]=True
            for host in graph_state["servers"].values():
                host.update(sshChecked=123,sample=False)
            changing_status=["running"]
            def live_graph(route):
                rows={k:dict(status=v["status"],error="",checked=123) for k,v in graph_state["tunnels"].items()}
                rows["0"]["status"]=changing_status[0]
                route.fulfill(json={"data":{"links":rows,"after":{"host":1}}})
            page.route("**/api/topology",live_graph)
            page.route("**/api/state",lambda r:r.fulfill(json={"data":graph_state}))
            page.reload()
            go("topology")
            page.wait_for_selector(".graph-edge.up")
            self.assertEqual(page.locator(".graph-edge.up .line").evaluate("el=>getComputedStyle(el).stroke"),"rgb(21, 149, 84)")
            self.assertEqual(page.locator(".graph-edge.uncertain").count(),1)
            for status,sign in [("up",1),("down",-1)]:
                self.assertGreater(sign*page.locator(".graph-edge."+status+" polygon").evaluate("el=>el.getCTM().a"),0)
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=800))
                page.wait_for_function("w=>document.querySelector('.routes svg').viewBox.baseVal.width===w",arg=322 if width==360 else 820)
                nodes=page.locator(".graph-node")
                iran=nodes.filter(has_text="Edge").bounding_box()
                foreign=nodes.filter(has_text="sample-").bounding_box()
                self.assertLess(iran["x"]+iran["width"],foreign["x"])
                self.assertLessEqual(iran["width"],127)
            go("tunnels")
            requests=[]
            def reject_link(route):
                requests.append(route.request.post_data_json)
                route.abort()
            page.route("**/api/link",reject_link)
            active_row=page.locator("[data-view=tunnels] tbody tr").first
            active_row.locator(".server-more").click()
            self.assertTrue(active_row.get_by_role("button",name="حذف",exact=True).is_enabled())
            active_row.get_by_role("button",name="ویرایش",exact=True).click()
            page.click('.wizard-next')
            page.wait_for_selector("#modal[open] [name=portForward]")
            page.keyboard.press("Escape")
            self.assertFalse(requests)
            for value,color in [("changing","connecting"),("partial","down"),("running","up")]:
                changing_status[0]=value
                page.wait_for_function("c=>document.querySelector('.tunnel-light').classList.contains(c)",arg=color)
            go("topology")
            edge=page.locator(".graph-edge.up").element_handle()
            changing_status[0]="partial"
            page.wait_for_function("el=>el.classList.contains('down')",arg=edge)
            changing_status[0]="unknown"
            page.wait_for_function("el=>el.classList.contains('uncertain')",arg=edge)
            changing_status[0]="running"
            page.wait_for_function("el=>el.classList.contains('up')",arg=edge)
            page.check("[data-view=topology] input")
            self.assertEqual(page.locator(".graph-edge").count(),1)
            changing_status[0]="partial"
            page.wait_for_selector(".graph-edge",state="detached")
            changing_status[0]="running"
            page.wait_for_selector(".graph-edge.up")
            self.assertEqual(page.locator(".graph-node").count(),2)
            go("tunnels")
            edits=[]
            def simulate_edit(route):
                data=route.request.post_data_json
                edits.append(data)
                op='restart' if data.get('id') else 'start'
                if not data.get('confirm'):
                    return route.fulfill(json={'data':{'action':op},'confirm':'signed'})
                if op=='start':
                    return route.fulfill(status=400,json={'error':'missingEngine','data':{'id':'new','status':'stopped','error':'missingEngine'}})
                route.fulfill(json={'data':{'id':'0','status':'running','action':op}})
            page.route("**/api/tunnel",simulate_edit)
            active_row.locator(".server-more").click()
            active_row.get_by_role("button",name="ویرایش",exact=True).click()
            page.click('.wizard-next')
            page.wait_for_selector("#modal[open] [name=portForward]")
            self.assertEqual(page.inner_text("#modal h2"),"ویرایش تونل")
            page.fill('#modal [name=portForward]','8181')
            page.click('.wizard-next')
            page.click('.wizard-next')
            page.click('#modal .window-actions .primary:visible')
            page.click('.panel-question .confirm-actions button:first-child')
            self.assertTrue(page.is_visible('#modal'))
            self.assertEqual(len(edits),1)
            page.click('#modal .window-actions .primary:visible')
            page.evaluate('window.sameTunnelPage=true')
            page.click('.panel-question .confirm-actions button.primary')
            page.wait_for_selector('#modal[open]',state='detached')
            self.assertFalse(requests)
            self.assertEqual(len(edits),3)
            self.assertTrue(edits[-1]['apply'])
            self.assertEqual(edits[-1]['confirm'],'signed')
            self.assertEqual(edits[-1]['portForward'],'8181')
            edits.clear()
            click("پروفایل جدید")
            page.click('.wizard-next')
            page.click('.wizard-next')
            page.click('.wizard-next')
            click("ذخیره و شروع")
            page.wait_for_selector('#modal[open]',state='detached')
            self.assertEqual(len(edits),2)
            self.assertTrue(edits[0]['apply'])
            self.assertFalse(edits[0]['id'])
            page.wait_for_selector('.panel-notices .failure')
            self.assertEqual(edits[1]['confirm'],'signed')
            page.unroute("**/api/tunnel",simulate_edit)
            page.unroute("**/api/link",reject_link)
            calls=[]
            def simulate_action(route):
                payload=route.request.post_data_json
                cmd=payload["action"]
                if "confirm" not in payload:
                    return route.fulfill(json={"data":{"action":cmd},"confirm":"test"})
                calls.append(cmd)
                status="stopped" if cmd=="stop" else "running"
                graph_state["tunnels"]["0"]["status"]=status
                route.fulfill(json={"data":{"status":status}})
            page.route("**/api/link",simulate_action)
            for label in ("راه‌اندازی مجدد","توقف","شروع"):
                active_row.get_by_role("button",name=label,exact=True).click()
                active_row.get_by_role("button",name="شروع" if label=="توقف" else "توقف",exact=True).wait_for()
                page.wait_for_selector('.tunnel-feedback:not([hidden])',state='detached')
                self.assertTrue(page.evaluate('window.sameTunnelPage'))
                self.assertFalse(page.is_visible("#modal"))
            self.assertEqual(calls,["restart","stop","start"])
            self.assertFalse(errors,errors)
            page.click("#logout")
            page.wait_for_selector("#login")
            self.assertEqual(page.locator("nav").count(),0)
            browser.close()

    def test_monitoring(self):
        import subprocess
        import monitoring
        raw=subprocess.check_output(["sh","-c",monitoring.COMMAND],text=True,timeout=5)
        metrics=monitoring.parse(raw)
        self.assertEqual(set(metrics),{"cpu","ram","disk","uptime"})
        self.assertTrue(0<=metrics["cpu"]<=100)
        self.assertEqual(monitoring.parse("unsupported"),{})
        with patch("server_access.read_access",return_value={}),patch("server_access.target") as target:
            self.assertEqual(monitoring.measure("", "k", {}, "test")["status"],"unverified")
            target.assert_not_called()
        with patch("server_access.read_access",return_value={"pin":"test"}),patch("server_access.target",side_effect=adapters.Failure("offline")):
            self.assertEqual(monitoring.measure("", "k", {}, "test")["status"],"offline")

    def test_reboot_acknowledgement(self):
        import server_access as ssh
        from unittest.mock import MagicMock
        transport=MagicMock()
        channel=transport.open_session.return_value.__enter__.return_value
        for reply,error in [(b"", "rebootUnknown"),(b"rejected","rebootDenied"),(b"accepted",None)]:
            channel.makefile.return_value.readline.return_value=reply
            if error:
                with self.assertRaisesRegex(adapters.Failure,error):
                    ssh.reboot(transport,None)
            else:
                self.assertTrue(ssh.reboot(transport,None)["accepted"])

    def test_terminal(self):
        import json
        import server_access as ssh
        from app import connect, pack
        from tests.ssh_fixture import Echo
        password=secrets.token_urlsafe()+" آزمایش"
        peer=Echo(password)
        self.addCleanup(peer.listener.close)
        self.assertEqual(ssh.locate("8.8.8.8"),"US")
        with self.assertRaises(adapters.Failure):
            ssh.target(dict(address="127.0.0.1",sshPort=22))
        server=make_server("127.0.0.1",0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch.dict(app.config,SSH_ENABLED=True),patch.object(ssh,"target",return_value=peer.endpoint),patch.object(ssh,"locate",return_value="DE"),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page=browser.new_page()
            page.set_default_timeout(6000)
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.click("#lang")
            page.wait_for_selector("html[dir=ltr]")
            page.fill('[name=username]','admin')
            page.fill("[name=password]",self.password)
            page.click("#login button[type=submit]")
            navigate(page,"nav a[href='#servers']")
            def click(label):
                page.get_by_role("button",name=label,exact=True).click()
            click("Add server")
            page.evaluate("window.inventoryDocument=true")
            for k,v in dict(label="SSHfixture",address="ssh.example.test",sshUser="tester",sshPassword=password).items():
                page.fill(f"#modal [name={k}]",v)
            click("Show password")
            self.assertEqual(page.get_attribute('[name=sshPassword]','type'),'text')
            click("Hide password")
            self.assertEqual(page.get_attribute('[name=sshPassword]','type'),'password')
            click("+ New login")
            page.get_by_label("Login name",exact=True).fill("Work")
            page.locator(".identity-editor button.primary").click()
            page.wait_for_selector(".identity-editor",state="detached")
            self.assertEqual(page.input_value("#modal [name=sshPassword]"),"")
            self.assertTrue(page.input_value("#modal [name=sshIdentity]"))
            self.assertNotIn(password,page.content())
            page.select_option("#modal [name=sshIdentity]","")
            page.select_option("#modal [name=sshIdentity]",label="Work · tester")
            self.assertEqual(page.input_value("#modal [name=sshUser]"),"tester")
            page.on("dialog",lambda dialog:dialog.accept())
            click("Save")
            self.assertEqual(page.get_by_text("Connect now",exact=True).count(),0)
            page.wait_for_selector(".host-pin code")
            self.assertEqual(page.locator(".host-pin button").count(),0)
            self.assertEqual(page.locator("#modal pre").count(),0)
            page.wait_for_selector("#modal .host-pin code:text('SHA256')")
            self.assertEqual(peer.logins,0)
            click("Trust and connect")
            row=page.locator('[data-view=servers] tr').filter(has_text="SSHfixture")
            page.locator('[data-view=servers] h3').filter(has_text='Germany').first.wait_for()
            row.locator('img[alt="Germany"]').wait_for()
            row.locator(".signal.online").wait_for()
            self.assertEqual(row.locator(".metrics").count(),0)
            row.locator(".server-more").click()
            row.get_by_text("Details").click()
            details=page.locator(".server-details")
            self.assertIn("25%",details.inner_text())
            self.assertIn("75%",details.inner_text())
            self.assertIn("50%",details.inner_text())
            self.assertIn("1d 1h 1m",details.inner_text())
            self.assertIn(" ms",details.inner_text())
            self.assertEqual(peer.logins,2)
            # Run a second real refresh cycle without navigating or reloading.
            details.get_by_text("1d 1h 2m",exact=False).wait_for(timeout=6000)
            self.assertGreaterEqual(peer.measurements,2)
            self.assertEqual(peer.logins,2)
            self.assertIn("1d 1h 2m",row.locator(".server-uptime").inner_text())
            click("Close")
            search=page.locator('[data-view=servers] input[type=search]')
            search.fill("SSHfixture")
            with page.expect_response("**/api/ssh") as response:
                self.assertTrue(row.get_by_text("Reconnect").is_visible())
                self.assertFalse(row.get_by_text("Reboot",exact=True).is_visible())
                row.get_by_text("Reconnect").click()
            self.assertTrue(response.value.ok)
            row.locator(".signal.online").wait_for()
            self.assertTrue(page.evaluate("window.inventoryDocument"))
            self.assertEqual(search.input_value(),"SSHfixture")
            row.get_by_text("Terminal").click()
            page.wait_for_selector(".xterm")
            page.keyboard.type("abc")
            self.assertTrue(peer.received.wait(4))
            pane=page.locator("dialog.terminal")
            pane.locator(".term-info .signal.online").wait_for()
            self.assertIn("SSHfixture",pane.locator("h2").inner_text())
            self.assertIn("ssh.example.test",pane.locator(".term-info").inner_text())
            self.assertTrue(pane.get_by_role("button",name="Copy",exact=True).is_disabled())
            page.context.grant_permissions(['clipboard-read','clipboard-write'])
            page.evaluate("navigator.clipboard.writeText('initial')")
            inputs=[]
            def record_input(req):
                if req.url.endswith('/api/terminalIO') and req.post_data_json.get('input'):
                    inputs.append(req.post_data_json['input'])
            page.on('request',record_input)
            page.wait_for_timeout(400)
            inputs.clear()
            screen=pane.locator('.xterm-screen').bounding_box()
            x,y=screen['x']+1,screen['y']+7
            page.mouse.move(x,y)
            page.mouse.down()
            page.mouse.move(x+40,y,steps=6)
            page.mouse.up()
            page.wait_for_function("async()=> (await navigator.clipboard.readText()).trim()==='abc'")
            page.wait_for_timeout(450)
            self.assertFalse(inputs)
            page.evaluate("navigator.clipboard.writeText('clipboard-test')")
            page.mouse.click(x+120,y)
            page.wait_for_timeout(450)
            self.assertFalse(inputs)
            with page.expect_request(lambda r:r.url.endswith('/api/terminalIO') and r.post_data_json.get('input')=='clipboard-test'):
                page.mouse.click(x+120,y,button='right')
            page.wait_for_timeout(250)
            inputs.clear()
            page.mouse.dblclick(x+8,y)
            page.wait_for_timeout(500)
            self.assertFalse(inputs)
            self.assertIn('abc',page.evaluate('navigator.clipboard.readText()'))
            page.evaluate("navigator.clipboard.writeText('one\\ntwo')")
            page.mouse.click(x+180,y,button="right")
            page.locator('.panel-question').get_by_role('button',name='Cancel').click()
            self.assertFalse(inputs)
            page.remove_listener('request',record_input)
            self.assertFalse(pane.locator(".term-keys").is_visible())
            click("Full screen")
            self.assertTrue(page.is_visible(".term-full"))
            click("Larger font")
            self.assertIn("15 px",pane.inner_text())
            click("Smaller font")
            click("Restore size")
            # A partial row below the grid must show the terminal surface, not xterm's default black.
            self.assertEqual(pane.locator(".xterm-viewport").evaluate("el=>getComputedStyle(el).backgroundColor"),"rgba(0, 0, 0, 0)")
            for height in (703,711,820):
                page.set_viewport_size(dict(width=1280,height=height))
                page.wait_for_function("""()=> {
                    const screen=document.querySelector('.terminal .screen').getBoundingClientRect()
                    const rows=document.querySelector('.terminal .xterm-rows').getBoundingClientRect()
                    const footer=document.querySelector('.terminal .window-actions').getBoundingClientRect()
                    return rows.height>0 && rows.bottom<=Math.min(screen.bottom,footer.top)+0.5
                }""")
            page.set_viewport_size(dict(width=360,height=740))
            page.wait_for_function("()=>document.querySelector('.terminal').scrollWidth<=360")
            self.assertGreater(pane.locator(".screen").bounding_box()["height"],250)
            page.evaluate("""()=>{
                const data = new DataTransfer()
                data.setData("text/plain","one\\ntwo")
                document.querySelector('.xterm textarea').dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true,cancelable:true}))
            }""")
            page.wait_for_selector(".panel-question")
            page.locator(".panel-question").get_by_role("button",name="Cancel").click()
            with page.expect_request(lambda r:r.url.endswith("/api/terminalIO") and r.post_data_json.get("input")=="\x1b[A"):
                pane.get_by_role("button",name="↑").click()
            page.set_viewport_size(dict(width=1280,height=820))
            click("Clear screen")
            ssh.disconnect()
            pane.locator(".term-info .signal.offline").wait_for()
            pane.get_by_role("button",name="Reconnect").click()
            page.wait_for_selector(".terminal .signal.online")
            original=set(ssh._sessions)
            click("Hide")
            self.assertTrue(original)
            click("Add server")
            for k,v in dict(label="Second",address="second.example.test",sshUser="tester",sshPassword=password).items():
                page.fill(f"#modal [name={k}]",v)
            click("Save")
            click("Trust and connect")
            page.wait_for_selector("#modal",state="hidden")
            search.fill("SSHfixture")
            row.get_by_text("Terminal",exact=True).click()
            self.assertEqual(set(ssh._sessions),original)
            picker=page.get_by_label("Open another server")
            self.assertEqual(picker.evaluate("el=>getComputedStyle(el).fontSize"),"13px")
            picker.select_option(label="Second · second.example.test")
            pane.get_by_role("tab",name="Second").wait_for()
            self.assertEqual(len(ssh._sessions),2)
            self.assertTrue(original.issubset(ssh._sessions))
            page.keyboard.type("second-only")
            pane.get_by_role("tab",name="SSHfixture").click()
            self.assertIn("ssh.example.test",pane.locator(".term-info:visible").inner_text())
            click("Hide")
            sessions=set(ssh._sessions)
            workspace_id=page.evaluate("sessionStorage.terminalWorkspace")
            self.assertEqual(self.post("terminalIO",resume=workspace_id)["tabs"],[])
            self.assertEqual(ssh.exchange(next(iter(ssh._sessions.values()))[0],{"resume":"0"*36})["tabs"],[])
            self.assertNotIn("second-only",page.evaluate("JSON.stringify(sessionStorage)"))
            page.reload()
            page.locator(".terminal-launch").click()
            pane.locator(".term-info:visible .signal.online").wait_for()
            self.assertEqual(set(ssh._sessions),sessions)
            pane.get_by_role("tab",name="Second").click()
            page.wait_for_function("()=>document.querySelector('.term-panel:not([hidden]) .xterm-rows').textContent.includes('second-only')")
            pane.get_by_role("tab",name="SSHfixture").click()
            page.reload()
            pane.locator(".term-info:visible .signal.online").wait_for()
            self.assertEqual(set(ssh._sessions),sessions)
            self.assertIn("ssh.example.test",pane.locator(".term-info:visible").inner_text())
            with page.expect_request(lambda r:r.url.endswith("/api/terminalIO") and r.post_data_json.get("input")=="!"):
                page.keyboard.type("!")
            click("Hide")
            sessions=set(ssh._sessions)
            page.get_by_role("button",name="Terminals · 2").click()
            self.assertEqual(set(ssh._sessions),sessions)
            self.assertEqual(pane.get_by_role("tab").count(),2)
            click("Close all terminals")
            page.locator(".panel-question").get_by_role("button",name="Cancel").click()
            self.assertEqual(set(ssh._sessions),sessions)
            with page.expect_response(lambda r:r.url.endswith("/api/terminalIO") and r.request.post_data_json.get("close")):
                click("Disconnect · SSHfixture")
            self.assertEqual(set(ssh._sessions),sessions-original)
            self.assertIn("Second",pane.locator("h2").inner_text())
            picker.select_option(label="SSHfixture · ssh.example.test")
            pane.get_by_role("tab",name="SSHfixture").wait_for()
            self.assertEqual(len(ssh._sessions),2)
            click("Close all terminals")
            with page.expect_response(lambda r:r.url.endswith("/api/terminalIO") and r.request.post_data_json.get("close")):
                click("Disconnect all")
            page.wait_for_function("()=>!document.querySelector('dialog.terminal')")
            page.wait_for_timeout(200)
            self.assertFalse(ssh._sessions)
            self.assertFalse(page.is_visible(".terminal-launch"))
            navigate(page,"nav a[href='#servers']")
            page.evaluate("window.inventoryDocument=true")
            search.fill("SSHfixture")
            row.get_by_text("Terminal").wait_for()
            state=self.post("state")
            sid=next(k for k,v in state["servers"].items() if v.get("label")=="SSHfixture")
            self.assertNotIn(password,str(state))
            with connect() as db:
                self.assertNotIn(password,str(db.execute("select * from config").fetchall()))
            recovery=secrets.token_urlsafe()
            self.assertNotIn(password,str(pack(self.post("export",password=recovery)["file"],recovery,True)))
            row.locator(".signal.online").wait_for()
            row.locator(".server-more").click()
            status={"lightnet-link":dict(status="current",installed="build dcd13e22",target="build dcd13e22"),
                    "backpack":dict(status="update",installed="build 46a7251c",target="2.1.0",cached="2.1.0")}
            for item in status.values():
                item.update(usageKnown=True,busy=False,tunnels=[])
            status["lightnet-link"].update(removal=dict(key="lightnet-link",digest="b"*64),busy=True,
                tunnels=[dict(id="link123",source="Tehran",destination="Berlin",mode="TCP",port=8080,status="active")])
            with patch("links.engine_status",return_value=status),patch("links.install_engine",side_effect=lambda *a,**kw: (event for event in [dict(stage="inspect"),dict(data={"status":"installed"})])) as installer:
                click("Manage tunnel engines")
                page.wait_for_selector(".engine-current")
                self.assertTrue(page.get_by_role("button",name="Up to date",exact=True).is_disabled())
                self.assertTrue(page.get_by_role("button",name="Remove engine").is_disabled())
                self.assertIn("Tehran → Berlin",page.locator(".engine-usage").inner_text())
                self.assertIn("8080",page.locator(".engine-usage").inner_text())
                core=status["lightnet-link"]
                def set_usage(value):
                    core.update(busy=value!="stopped",usageKnown=value!="unknown",
                                tunnels=[dict(core["tunnels"][0],status=value)])
                set_usage("stopped")
                page.wait_for_selector(".engine-usage .usage-stopped",timeout=9000)
                self.assertTrue(page.get_by_role("button",name="Remove engine").is_enabled())
                set_usage("active")
                page.wait_for_selector(".engine-usage .usage-active",timeout=9000)
                self.assertTrue(page.get_by_role("button",name="Remove engine").is_disabled())
                set_usage("unknown")
                page.wait_for_selector(".engine-usage .usage-unknown",timeout=9000)
                self.assertTrue(page.get_by_role("button",name="Remove engine").is_disabled())
                page.check('input[name=engine][value=backpack]')
                self.assertNotIn("Tehran",page.locator(".engine-usage").inner_text())
                fields=page.locator("#modal form select")
                fields.last.select_option("url")
                self.assertTrue(page.is_visible('#modal input[type=url]'))
                page.fill('#modal input[type=url]',"https://example.test/engine")
                set_usage("stopped")
                page.get_by_text("Active tunnels · 0",exact=True).nth(1).wait_for(timeout=9000)
                self.assertEqual(page.input_value('#modal input[type=url]'),"https://example.test/engine")
                self.assertTrue(page.is_checked('input[name=engine][value=backpack]'))
                fields.last.select_option("github")
                self.assertFalse(page.is_visible('#modal input[type=url]'))
                fields.last.select_option("panel")
                status["backpack"]=dict(usageKnown=True,busy=False,tunnels=[],status="current",installed="2.1.0",target="2.1.0",removal=dict(key="backpack",digest="a"*64))
                page.locator("#modal").get_by_role("button",name="Update",exact=True).click()
                page.wait_for_selector(".engine-cards label:nth-child(2) .engine-current")
                self.assertEqual(installer.call_args.args[-1],dict(id=sid,engine="backpack",source="panel",confirm=True))
                with patch("links.remove_engine",return_value={"status":"removed"}) as remover:
                    click("Remove engine")
                    page.locator(".panel-question").get_by_role("button",name="Cancel").click()
                    remover.assert_not_called()
                    click("Remove engine")
                    status["backpack"]=dict(usageKnown=True,busy=False,tunnels=[],status="missing",target="2.1.0")
                    click("Confirm removal")
                    page.wait_for_selector(".engine-missing")
                    self.assertFalse(page.get_by_text("Remove engine",exact=True).is_visible())
                    self.assertEqual(remover.call_args.args[-1],dict(id=sid,engine="backpack",key="backpack",digest="a"*64,confirm=True))
                page.locator("#modal").get_by_role("button",name="Install",exact=True).wait_for()
                page.keyboard.press("Escape")
            with patch.object(ssh,"reboot",return_value={"accepted":True}) as reboot:
                row.locator(".server-more").click()
                row.get_by_text("Reboot",exact=True).click()
                page.wait_for_selector(".panel-question dd bdi:text('ssh.example.test')")
                click("Cancel")
                reboot.assert_not_called()
                row.locator(".server-more").click()
                row.get_by_text("Reboot",exact=True).click()
                page.wait_for_selector(".panel-question dd bdi:text('ssh.example.test')")
                with page.expect_response("**/api/reboot") as response:
                    click("Confirm reboot")
                self.assertTrue(response.value.json()["data"]["accepted"])
                replay=response.value.request.post_data_json
                self.assertEqual(page.evaluate("""async payload=>(await fetch('/api/reboot',{
                    method:'POST',headers:{'Content-Type':'application/json',
                    'X-CSRF':document.querySelector('meta[name=csrf]').content},
                    body:JSON.stringify(payload)})).status""",replay),400)
                reboot.assert_called_once()
            before=peer.logins
            peer.key=ssh.paramiko.RSAKey.generate(2048)
            self.post("ssh",expected=400,id=sid)
            self.assertEqual(peer.logins,before)
            row.locator(".server-more").click()
            row.get_by_text("Delete").click()
            page.wait_for_selector("#modal[open] .remove-entry")
            self.assertEqual(page.locator("#modal pre").count(),0)
            self.assertIn("SSHfixture",page.inner_text("#modal dl"))
            click("Cancel")
            row.locator(".server-more").click()
            row.get_by_text("Delete").click()
            click("Remove from list")
            row.wait_for(state="detached")
            self.assertTrue(page.evaluate("window.inventoryDocument"))
            self.assertEqual(search.input_value(),"SSHfixture")
            self.assertNotIn(sid,self.post("state")["servers"])
            self.assertFalse(errors,errors)
            browser.close()

    def test_z_link_guard(self):
        import json
        from app import connect
        aid=self.post("account",provider="Linode",label="protected",manage=True,token=secrets.token_urlsafe())["id"]
        with connect() as db:
            before=db.execute("select v from config where k='state'").fetchone()[0]
            state=json.loads(before)
            state['servers']['linked']=dict(address='192.0.2.55')
            state['tunnels']['protected']=dict(source='linked',destination='peer')
            db.execute("update config set v=? where k='state'",(json.dumps(state),))
        try:
            machine=dict(name='protected',address='192.0.2.55')
            with patch("cloud_ops.request",return_value={'42':machine}) as remote:
                for cmd in ['delete','shutdown','resize','reboot','rebuild']:
                    self.post("cloud",400,id=aid,operation=dict(cmd=cmd,rid='42',serverName='protected',address=machine['address']))
                self.assertEqual([x.args[2] for x in remote.call_args_list],[dict(cmd='machines')]*5)
        finally:
            with connect() as db:
                db.execute("update config set v=? where k='state'",(before,))

    def test_z_management(self):
        params=dict(provider="Hetzner",label="Cloud UI")
        account=self.post("account",**params,token=secrets.token_urlsafe())["id"]
        machine=dict(name="cloud-one",address="192.0.2.88",region="fsn1",country="DE",status="running")
        op=dict(cmd="delete",rid="11",serverName=machine['name'],address=machine['address'])
        self.post("cloud",400,id=account,operation=op)
        self.post("account",id=account,manage=True,**params)
        with self.client.session_transaction() as session:
            headers={"X-CSRF":session["csrf"]}
        def submit(**extra):
            return self.client.post("/api/cloud",headers=headers,json=dict(id=account,operation=op,**extra))
        with patch("cloud_ops.request",side_effect=[{"11":machine},{"11":machine},{"11":machine},{"accepted":True}]) as remote:
            with patch.dict(os.environ,LIGHTNET_PANEL_IP=machine['address']):
                self.assertEqual(submit().json['error'],'cloudProtected')
            ticket=submit().json['confirm']
            self.assertTrue(ticket)
            self.assertEqual(submit(confirm=ticket,typed='wrong').status_code,400)
            self.assertTrue(submit(confirm=ticket,typed=machine['name']).json['data']['accepted'])
            self.assertEqual(submit(confirm=ticket,typed=machine['name']).json['error'],'expiredCloud')
            self.assertEqual(remote.call_count,4)

    def test_z_provider_browser(self):
        import provision
        from app import connect
        aid=self.post("account",provider="Hetzner",label="Manage UI",manage=False,token=secrets.token_urlsafe())['id']
        sid=aid+'-123'
        initial=secrets.token_urlsafe()
        writes=[]
        reboot_reads=[]
        def mock_cloud(provider,token,spec):
            if spec['cmd']=='absent':
                return spec['rid']=='123' and writes[-1]['cmd']=='delete'
            if spec['cmd']=='machines' and writes:
                if writes[-1]['cmd']=='delete':
                    return {}
                if writes[-1]['cmd']=='reboot':
                    reboot_reads.append(True)
                    if len(reboot_reads)>1:
                        return {'123':dict(name='test-one',address='8.8.8.8',region='fsn1',country='DE',status='rebooting')}
                return {'123':dict(name='test-one',address='8.8.8.8',region='fsn1',country='DE',status='running')}
            if spec['cmd']=='machines':
                return {'11':dict(name='vm-one',address='192.0.2.99',region='fsn1',country='DE',status='running')}
            if spec['cmd']=='catalog':
                return dict(regions={'hel1':'Helsinki','fsn1':'Falkenstein'},countries={'hel1':'FI','fsn1':'DE'},images=[dict(id='44',name='Ubuntu')],
                            plans=[dict(id='cx33',region='fsn1',currency='EUR',monthly='8.00000',hourly='0.012000',vcpus=4,ramGB=8,diskGB=80)])
            if spec['cmd']=='keys':
                return [dict(id='22',name='testkey',public='sample')]
            writes.append(spec)
            return dict(accepted=True,reference=123,initialPassword=initial)
        server=make_server("127.0.0.1",0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch("adapters.inventory",side_effect=lambda *args:mock_cloud(None,None,dict(cmd="machines"))),patch("cloud_ops.request",side_effect=mock_cloud),patch("provision.resume"),patch.dict(app.config,SSH_ENABLED=True),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page=browser.new_page()
            page.set_default_timeout(4500)
            errors=[]
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.click("#lang")
            page.wait_for_selector("html[dir=ltr]")
            page.fill('[name=username]','admin')
            page.fill("[name=password]",self.password)
            page.click("#login button[type=submit]")
            navigate(page,"nav a[href='#accounts']")
            row=page.locator("[data-view=accounts] > .sheet tr").filter(has_text="Manage UI")
            self.assertEqual(row.get_by_role('button',name='Create Server',exact=True).count(),0)
            row.locator(".server-more").click()
            row.get_by_role('button',name='Delete',exact=True).click()
            page.wait_for_selector('.panel-question[open]')
            self.assertIn('Manage UI',page.inner_text('.panel-question dl'))
            self.assertEqual(page.locator('.panel-question pre').count(),0)
            page.keyboard.press('Escape')
            row.locator(".server-more").click()
            row.get_by_role("button",name="Edit",exact=True).click()
            page.check("#modal [name=manage]")
            page.evaluate("window.providerDoc=true")
            page.click("#modal form .window-actions button.primary")
            page.wait_for_selector('#modal[open]',state='detached')
            page.click('.provider-switch [aria-label=Hetzner]')
            row=page.locator(f'.provider-line[data-account="{aid}"]')
            self.assertEqual(row.locator('.provider-controls button').all_text_contents(),['Create Server','SSH keys'])
            self.assertEqual(row.locator('.server-actions').count(),0)
            refresh=page.locator('.provider-line:visible').get_by_role('button',name='Refresh',exact=True)
            refresh.click()
            self.assertEqual(page.locator('.provider-list .tools button').count(),0)
            row.get_by_role('button',name='SSH keys',exact=True).click()
            page.locator('.cloud-body').get_by_text('testkey',exact=True).wait_for()
            page.keyboard.press('Escape')
            self.assertEqual(row.get_by_role('button',name='Manage',exact=True).count(),0)
            def button(label):
                return page.locator("#modal").get_by_role("button",name=label,exact=True)
            machine=page.locator('.provider-list tr').filter(has_text="Manage UI")
            machine.get_by_role('button',name='More').click()
            for item in ["Reboot","Shut down","Resize","Backups & snapshots","Delete server","Reinstall OS"]:
                self.assertTrue(machine.get_by_role('button',name=item,exact=True).is_visible(),item)
            machine.get_by_role('button',name='Reinstall OS').click()
            page.wait_for_selector(".cloud-body select")
            self.assertTrue(button("Reinstall OS").is_disabled())
            page.select_option(".cloud-body select","44")
            button("Reinstall OS").click()
            confirm=button("Confirm · Reinstall OS")
            self.assertTrue(confirm.is_disabled())
            page.fill(".cloud-body input","wrong")
            self.assertTrue(confirm.is_disabled())
            page.fill(".cloud-body input","vm-one")
            self.assertTrue(confirm.is_enabled())
            self.assertIn("Ubuntu",page.inner_text(".cloud-body"))
            button("Close").click()
            machine.get_by_role('button',name='More').click()
            machine.get_by_role('button',name='Delete server').click()
            confirm=button("Confirm · Delete server")
            self.assertTrue(confirm.is_disabled())
            page.fill(".cloud-body input","vm-one")
            self.assertTrue(confirm.is_enabled())
            page.keyboard.press('Escape')
            row.get_by_role('button',name='Create Server',exact=True).click()
            page.click(".region-picker summary")
            page.locator(".region-list button").filter(has_text="Germany").click()
            page.wait_for_selector(".region-picker summary img[src$='/de.svg']")
            self.assertIn("Falkenstein",page.inner_text(".region-picker summary"))
            page.get_by_text("EUR 8 / month · 0.012 / hour",exact=True).wait_for()
            button("Create server").click()
            page.fill(".cloud-body input","test-one")
            button("Create server").click()
            page.wait_for_selector(".cloud-body .region-label img[src$='/de.svg']")
            button("Confirm · Create server").click()
            page.wait_for_selector(".cloud-body .good")
            password=page.locator('.cloud-body input')
            self.assertEqual(password.get_attribute('type'),'password')
            button("Show password").click()
            self.assertEqual(password.input_value(),initial)
            page.locator('.provider-list tr').filter(has_text='test-one').wait_for()
            button("View in Servers").click()
            self.assertTrue(page.evaluate("window.providerDoc"))
            page.get_by_text("Waiting for public IP…").wait_for()
            pending=self.post("state")['servers'][sid]
            self.assertNotIn('sshUser',pending)
            self.assertNotIn('sshPort',pending)
            self.assertFalse(pending['sshSaved'])
            def ssh_preview(route):
                self.assertEqual(route.request.post_data_json,dict(id=sid))
                route.fulfill(json=dict(confirm='fixture',data=dict(host='8.8.8.8',ip='8.8.8.8',username='root',port=22,fingerprint='SHA256:fixture')))
            page.route('**/api/ssh',ssh_preview)
            with patch("inventory.discover",return_value={'123':dict(name='test-one',provider='Hetzner',country='DE',region='fsn1',address='8.8.8.8',status='running')}):
                provision.reconcile(connect,app.config)
            page.locator('[data-view=servers] tr').filter(has_text='test-one').get_by_text('8.8.8.8').wait_for(timeout=10000)
            page.wait_for_selector('.host-pin code')
            button('Cancel').click()
            self.assertTrue(page.evaluate("window.providerDoc"))
            page.locator('[data-view=servers] tr').filter(has_text='test-one').get_by_text('8.8.8.8').wait_for()
            self.assertTrue(self.post("state")['servers'][sid]['sshSaved'])
            with connect() as db:
                self.assertNotIn(initial,str(db.execute("select * from config").fetchall()))
                self.assertNotIn(initial,str(db.execute("select * from audit").fetchall()))
                state,tokens=provision.load(db)
                import server_access
                self.assertEqual(server_access.read_access(app.config['DATA'],sid,state['servers'][sid],tokens)['password'],initial)
            created=page.locator("[data-view=servers] tr").filter(has_text='test-one')
            page.context.grant_permissions(['clipboard-read','clipboard-write'])
            def check_ip(target):
                page.evaluate("navigator.clipboard.writeText('')")
                target.get_by_role('button',name='Copy IP',exact=True).click()
                target.get_by_role('button',name='Copied',exact=True).wait_for()
                self.assertEqual(page.evaluate('navigator.clipboard.readText()'),'8.8.8.8')
                page.evaluate("navigator.clipboard.writeText('')")
                target.locator('.copy-address bdi').click()
                page.wait_for_function("async()=>await navigator.clipboard.readText()==='8.8.8.8'")
                return target.locator('.copy-address').evaluate("""el=>{
                    const button=el.querySelector('button'),style=getComputedStyle(button)
                    const gap=el.querySelector('bdi').getBoundingClientRect().left-button.getBoundingClientRect().right
                    return [Math.round(gap),style.backgroundColor,style.color,style.borderRadius]
                }""")
            server_style=check_ip(created)
            self.assertEqual(server_style[0],8)
            created.locator(".server-more").click()
            created.get_by_role('button',name='Edit',exact=True).click()
            self.assertEqual(page.input_value('#modal [name=sshPassword]'),'')
            self.assertEqual(page.input_value('#modal [name=sshUser]'),'root')
            saved=page.locator('#modal [name=sshPassword]')
            copy=button('Copy password')
            self.assertFalse(copy.is_visible())
            button('Show saved password').click()
            copy.wait_for()
            self.assertEqual(saved.input_value(),initial)
            self.assertTrue(saved.is_editable())
            self.assertFalse(page.is_visible('[name=adminPassword]'))
            copy.click()
            page.get_by_text('Copied',exact=True).wait_for()
            self.assertEqual(page.evaluate('navigator.clipboard.readText()'),initial)
            button('Hide password').click()
            self.assertEqual(saved.input_value(),'')
            self.assertFalse(copy.is_visible())
            button('Show saved password').click()
            copy.wait_for()
            self.assertEqual(button('Change password').count(),0)
            saved.fill('replacement')
            self.assertEqual(saved.get_attribute('type'),'password')
            self.assertFalse(page.is_visible('[name=adminPassword]'))
            button('Save').click()
            page.locator('.panel-question').get_by_role('button',name='Cancel').click()
            self.assertEqual(saved.input_value(),'replacement')
            self.assertEqual(self.post('revealSSH',id=sid)['password'],initial)
            saved.fill('')
            button('Show saved password').click()
            copy.wait_for()
            with page.expect_request('**/api/server') as submitted:
                button('Save').click()
            self.assertNotIn('sshPassword',submitted.value.post_data_json)
            page.wait_for_selector('#modal',state='hidden')
            self.assertEqual(self.post('revealSSH',id=sid)['password'],initial)
            created.locator('.server-more').click()
            created.get_by_role('button',name='Edit',exact=True).click()
            saved.fill('replacement')
            button('Save').click()
            page.locator('.panel-question').get_by_role('button',name='Save password').click()
            button('Later').wait_for()
            self.assertEqual(self.post('revealSSH',id=sid)['password'],'replacement')
            button('Later').click()
            navigate(page,"nav a[href='#accounts']")
            page.click('.provider-switch [aria-label=Hetzner]')
            self.assertEqual(check_ip(machine),server_style)
            machine.get_by_role('button',name='More').click()
            machine.get_by_role('button',name='Reboot',exact=True).click()
            button('Confirm · Reboot').click()
            page.locator('.cloud-body .good').wait_for()
            button('Close').click()
            machine.get_by_text('rebooting',exact=True).wait_for(timeout=10000)
            self.assertTrue(page.evaluate("window.providerDoc"))
            machine.get_by_role('button',name='More').click()
            machine.get_by_role('button',name='Delete server').click()
            page.get_by_text("Note text is kept.",exact=False).wait_for()
            page.fill(".cloud-body input","test-one")
            button("Confirm · Delete server").click()
            page.locator('.provider-list tr').filter(has_text='test-one').wait_for()
            button("View in Servers").click()
            self.assertTrue(page.evaluate("window.providerDoc"))
            page.get_by_text('Confirming provider deletion…').wait_for()
            with patch('inventory.discover',return_value={}):
                provision.reconcile(connect,app.config)
            created.wait_for(state="detached",timeout=10000)
            page.wait_for_selector("[data-view=servers] .primary")
            self.assertEqual(created.count(),0)
            self.assertNotIn(sid,self.post('state')['servers'])
            page.set_viewport_size({"width":390,"height":844})
            page.click("#lang")
            page.wait_for_selector("html[dir=rtl]")
            navigate(page,"nav a[href='#accounts']")
            page.click('.provider-switch [aria-label=Hetzner]')
            row.get_by_role("button",name="ساخت سرور",exact=True).click()
            page.click(".region-picker summary")
            page.locator(".region-list button").filter(has_text="آلمان").click()
            page.wait_for_selector(".region-picker summary img[src$='/de.svg']")
            self.assertTrue(page.eval_on_selector(".region-picker summary img","el=>el.naturalWidth>0"))
            self.assertEqual([w['cmd'] for w in writes],['create','reboot','delete'])
            self.assertEqual(writes[2]['rid'],'123')
            self.assertFalse(set(writes[0]) & {'sshUser','sshPassword','key','panelPublic'})
            self.assertEqual(errors,[])
            browser.close()

    def test_z_reinstall(self):
        aid=self.post('account',provider='Hetzner',label='Test rebuild',manage=True,token=secrets.token_urlsafe())['id']
        spec=dict(cmd='rebuild',rid='61',serverName='vm-61',address='192.0.2.61',image='42')
        machine=dict(name='vm-61',address='192.0.2.61',region='fsn1',arch='x86')
        writes=[]
        def remote(provider,token,op):
            if op['cmd']=='machines':
                return {'61':machine}
            if op['cmd']=='catalog':
                return dict(images=[dict(id='42',arch='x86',name='Ubuntu'),dict(id='43',arch='arm',name='Debian')])
            writes.append(op)
            return dict(accepted=True)
        with patch('cloud_ops.request',side_effect=remote):
            self.post('cloud',400,id=aid,operation=dict(spec,image='43'))
            with self.client.session_transaction() as session:
                headers={'X-CSRF':session['csrf']}
            preview=self.client.post('/api/cloud',headers=headers,json=dict(id=aid,operation=spec)).json
            self.assertEqual(preview['data']['image'],'Ubuntu')
            req=dict(id=aid,operation=spec,confirm=preview['confirm'])
            self.post('cloud',400,typed='wrong',**req)
            self.post('cloud',400,typed='vm-61',**dict(req,operation=dict(spec,image='43')))
            self.assertEqual(writes,[])
            self.post('cloud',typed='vm-61',**req)
            self.post('cloud',400,typed='vm-61',**req)
            self.assertEqual(writes,[spec])

    def test_z_delete_inventory(self):
        import json
        import provision
        from app import connect
        aid=self.post('account',provider='Hetzner',label='Test delete',manage=True,token=secrets.token_urlsafe())['id']
        sid=aid+'-801'
        machine=dict(name='same',address='192.0.2.81',provider='Hetzner',region='fsn1',status='running')
        with connect() as db:
            before=dict(db.execute("select k,v from config where k in ('state','tokens')"))
            state,tokens=provision.load(db)
            state['servers'][sid]=dict(machine,account=aid,providerId='801')
            state['servers']['manual-same']=dict(machine,manual=True)
            state['servers']['other-account']=dict(machine,account='elsewhere',providerId='801')
            state['notes']['attached']=dict(text='Keep me',servers=[sid,'manual-same'],users=[])
            tokens['ssh:'+sid]='test'
            tokens['ssh:manual-same']='untouched'
            provision.save(db,state)
            db.execute("update config set v=? where k='tokens'",(json.dumps(tokens),))
        def restore():
            with connect() as db:
                db.executemany("update config set v=? where k=?",[(v,k) for k,v in before.items()])
        self.addCleanup(restore)
        op=dict(cmd='delete',rid='801',serverName='same',address=machine['address'])
        with self.client.session_transaction() as session:
            headers={'X-CSRF':session['csrf']}
        def perform(status):
            def remote(provider,token,spec):
                if spec['cmd']=='machines':
                    return {'801':machine}
                if status!=200:
                    raise adapters.Failure('cloudRejected')
                return dict(accepted=True)
            with patch('cloud_ops.request',side_effect=remote):
                preview=self.client.post('/api/cloud',headers=headers,json=dict(id=aid,operation=op)).json
                self.assertEqual(preview['data']['inventoryId'],sid)
                return self.post('cloud',status,id=aid,operation=op,typed='same',confirm=preview['confirm'])
        with patch('provision.resume'):
            perform(400)
            self.assertNotIn('deletingSince',self.post('state')['servers'][sid])
            self.assertTrue(perform(200)['tracking'])
            with patch('inventory.discover',return_value={'801':machine}),patch('cloud_ops.request') as check:
                provision.reconcile(connect,app.config)
                check.assert_not_called()
            with patch('inventory.discover',return_value={}),patch('cloud_ops.request',side_effect=[False,adapters.Failure('remote'),True,True]) as check:
                for _ in range(2):
                    provision.reconcile(connect,app.config)
                    self.assertIn(sid,self.post('state')['servers'])
                with connect() as db:
                    state,_=provision.load(db)
                    state['tunnels']['late']=dict(source=sid,destination='manual-same')
                    provision.save(db,state)
                provision.reconcile(connect,app.config)
                with connect() as db:
                    state,_=provision.load(db)
                    self.assertIn(sid,state['servers'])
                    del state['tunnels']['late']
                    provision.save(db,state)
                provision.reconcile(connect,app.config)
                self.assertEqual(check.call_args.args[2],dict(cmd='absent',rid='801'))
            with connect() as db:
                state,tokens=provision.load(db)
            self.assertNotIn(sid,state['servers'])
            self.assertIn('manual-same',state['servers'])
            self.assertIn('other-account',state['servers'])
            self.assertEqual(state['notes']['attached'],dict(text='Keep me',servers=['manual-same'],users=[]))
            self.assertNotIn('ssh:'+sid,tokens)
            self.assertEqual(tokens['ssh:manual-same'],'untouched')

    def test_zz_cdn_bridge(self):
        import provider_bridge
        from app import connect
        with tempfile.TemporaryDirectory() as tmp:
            path=tmp+'/cdn.sock'
            with provider_bridge.Bridge(path,provider_bridge.Handler) as bridge,patch.dict(app.config,CDN_ENABLED=True,LOCAL_DNS=True,PROVIDER_SOCKET=path):
                threading.Thread(target=bridge.serve_forever,daemon=True).start()
                try:
                    for provider in adapters.cdn_providers:
                        with self.subTest(provider=provider):
                            self.cdn_workflow(provider)
                finally:
                    bridge.shutdown()

    def cdn_workflow(self,provider):
        from app import connect
        arvan=provider=='ArvanCloud'
        secret=secrets.token_urlsafe()
        account=self.post('account',provider=provider,cdnLive=True,label='CDN '+provider,
                          token=('Apikey ' if arvan else 'Bearer ')+secret)['id']
        domain='example.org'
        zone=domain if arvan else 'a'*32
        rid='row-1' if arvan else 'b'*32
        records={}
        writes=[]
        def backend(url,token,method='GET',body=None,**params):
            self.assertEqual(token,secret)
            self.assertTrue(url.startswith(adapters.cdn_providers[provider].root))
            if arvan:
                self.assertEqual(params['scheme'],'Apikey')
            if method!='GET':
                writes.append(method)
                if method=='DELETE':
                    records.clear()
                else:
                    records[rid]=dict(body,id=rid)
                return dict(success=True)
            if arvan:
                return dict(data=[{'domain':domain}] if url.endswith('/domains') else list(records.values()))
            if url.endswith('/zones'):
                result=[dict(name=domain,id=zone)]
            elif url.endswith(zone):
                result=dict(name=domain,id=zone)
            elif url.endswith(rid):
                result=records[rid]
            else:
                result=list(records.values())
            return dict(success=True,result=result,result_info={'total_pages':1})
        with self.client.session_transaction() as session:
            headers={'X-CSRF':session['csrf']}
        def submit(**payload):
            return self.client.post('/api/dns',headers=headers,json=dict(id=account,zone=zone,**payload))
        with patch.object(adapters,'call',side_effect=backend):
            self.assertEqual(self.post('zones',id=account),[dict(id=zone,name=domain)])
            self.assertEqual(self.post('records',id=account,zone=zone),[])
            self.post('records',400,id=account,zone='../invalid')
            record=dict(type='A',name='www.example.org',content='192.0.2.1',proxied=False,ttl=120)
            self.assertEqual(submit(rid='',record=dict(record,name='elsewhere.test')).status_code,400)
            for i,rec in enumerate([record,dict(record,proxied=True,ttl=120 if arvan else 1),None]):
                change=dict(rid=rid if i else '',record=rec)
                preview=submit(**change).json
                self.assertTrue(preview['data']['live'])
                self.assertEqual(preview['data']['domain'],domain)
                self.assertEqual(len(writes),i)
                if i==1:
                    records[rid]['ttl']=600
                    self.assertEqual(submit(**change,confirm=preview['confirm']).json['error'],'cdnChanged')
                    self.assertEqual(len(writes),i)
                    preview=submit(**change).json
                self.assertEqual(submit(**change,confirm=preview['confirm']).status_code,200)
                self.assertEqual(submit(**change,confirm=preview['confirm']).status_code,400)
                rows=self.post('records',id=account,zone=zone)
                if rec:
                    self.assertEqual(rows[0]['proxied'],rec['proxied'])
                    self.assertEqual(rows[0]['content'],rec['content'])
                else:
                    self.assertEqual(rows,[])
            self.assertEqual(writes,['POST','PUT' if arvan else 'PATCH','DELETE'])
        self.assertNotIn(secret,str(self.post('state')))
        with connect() as db:
            self.assertNotIn(secret,str(db.execute("select * from config").fetchall()))
            self.assertNotIn(secret,str(db.execute("select * from audit").fetchall()))
        with patch.dict(app.config,CDN_ENABLED=False):
            self.post('zones',400,id=account)

    def test_zz_cdn_browser(self):
        import provider_bridge
        writes=[]
        stale=[]
        reads=[]
        domains=['example.org','other.example.org']
        records=[]
        def fake(path,provider,token,op):
            if op['cmd']=='zones':
                reads.append('zones')
                return [dict(id=d,name=d) for d in domains]
            if op['cmd']=='records':
                reads.append(op['zone'])
                return stale.pop() if stale else list(records)
            if op['cmd']=='review':
                return dict(old=None,new=op['record'],domain='example.org',digest='sample')
            if provider=='Cloudflare':
                stale.append(list(records))
            writes.append(op)
            records[:]=[r for r in records if r['id']!=op['rid']]
            if op['record']:
                records.append(dict(op['record'],id=op['rid'] or 'created'))
            return dict(applied=True)
        server=make_server("127.0.0.1",0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with patch.dict(app.config,CDN_ENABLED=True,LOCAL_DNS=True,PROVIDER_SOCKET='/sample'),patch.object(provider_bridge,'fetch',side_effect=fake),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page=browser.new_page()
            page.set_default_timeout(5000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.click("#lang")
            page.wait_for_selector("html[dir=ltr]")
            page.fill('[name=username]','admin')
            page.fill("[name=password]",self.password)
            page.click("#login button[type=submit]")
            navigate(page,"nav a[href='#dns']")
            def click(label):
                page.get_by_role('button',name=label,exact=True).click()
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                buttons=page.locator('[data-view=dns] .cdn-switch button')
                a,b=[buttons.nth(i).bounding_box() for i in range(2)]
                self.assertEqual(a['y'],b['y'])
                self.assertLess(max(a['width'],b['width']),150)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                self.assertLessEqual(a['height'],36)
            click('Add account')
            page.select_option('#modal [name=provider]','ArvanCloud')
            page.fill('#modal [name=label]','Test Browser')
            page.fill('#modal [name=token]',secrets.token_urlsafe())
            page.evaluate('window.sameCDNPage=true')
            page.click('#modal form .window-actions button.primary')
            page.get_by_text('Test Browser',exact=True).first.wait_for()
            account=page.locator('.cdn-content tr').filter(has_text='Test Browser')
            self.assertEqual(account.locator('button').all_text_contents(),['Edit','Disconnect','Test connection'])
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                page.locator('header').get_by_text('◐',exact=True).click()
                account.get_by_role('button',name='Disconnect').click()
                dialog=page.locator('.panel-question[open]')
                dialog.wait_for()
                self.assertIn('Test Browser',dialog.inner_text())
                self.assertEqual(dialog.locator('pre').count(),0)
                self.assertTrue(dialog.evaluate('el=>el.scrollWidth<=el.clientWidth && getComputedStyle(el).backgroundColor===getComputedStyle(document.querySelector("header")).backgroundColor'))
                dialog.get_by_role('button',name='Cancel').click()
                dialog.wait_for(state='detached')
            account.get_by_role('button',name='Test connection').click()
            account.get_by_text('Connected · 2 domains').wait_for()
            click('ArvanCloud')
            self.assertFalse(page.locator('.cdn-content').get_by_role('button',name='Add account').is_visible())
            page.get_by_text('Connected · 2 domains · 0 records',exact=False).wait_for()
            for direction in ('rtl','ltr'):
                page.evaluate('dir=>document.documentElement.dir=dir',direction)
                for row in ('[data-view=dns] .cdn-top button','.cdn-domains > *'):
                    positions=page.locator(row).evaluate_all('els=>els.map(el=>el.getBoundingClientRect().left)')
                    self.assertEqual(positions,sorted(positions))
                self.assertEqual(page.locator('.cdn-domains button').all_text_contents(),['Refresh','＋ Add record'])
                self.assertLessEqual(page.locator(".cdn-domains > select").bounding_box()["width"],270)
                self.assertLess(page.locator('[data-view=dns] .cdn-top').bounding_box()['y'],page.locator('.cdn-domains').bounding_box()['y'])
            page.set_viewport_size(dict(width=360,height=820))
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            page.set_viewport_size(dict(width=1280,height=820))
            click('Cloudflare')
            self.assertNotIn('Test Browser',page.inner_text('[data-view=dns]'))
            self.assertEqual(page.locator('[data-view=dns] .cdn-switch bdi').last.inner_text(),'2')
            self.assertTrue(page.locator('[data-view=dns] .cdn-switch img').evaluate_all('imgs=>imgs.length===2&&imgs.every(i=>i.naturalWidth>0)'))
            click('ArvanCloud')
            page.get_by_text('Connected · 2 domains · 0 records',exact=False).wait_for()
            selector=page.get_by_role('combobox',name='Domain',exact=True)
            selector.select_option('other.example.org')
            page.wait_for_selector('[data-view=dns] [role=status]:has-text("0 records")')
            self.assertEqual(reads[-1],'other.example.org')
            domains.insert(0,'new.example.org')
            records.append(dict(type='A',id='test',name='edge.other.example.org',content='192.0.2.43',ttl=120,proxied=False))
            page.get_by_text('edge.other.example.org',exact=True).wait_for(timeout=21000)
            self.assertEqual(selector.input_value(),'other.example.org')
            self.assertEqual(selector.locator('option').count(),3)
            self.assertEqual(page.locator('[data-view=dns] .cdn-switch bdi').last.inner_text(),'3')
            self.assertEqual(reads[-2:],['zones','other.example.org'])
            self.assertEqual(writes,[])
            query=page.locator('.cdn-filters input')
            kind=page.locator('.cdn-filters select')
            kind.select_option('A')
            query.fill('EDGE')
            self.assertEqual(page.locator('.cdn-content tbody tr').count(),1)
            query.fill('192.0.2.44')
            self.assertEqual(page.locator('.cdn-content tbody tr').count(),0)
            query.fill('192.0.2.43')
            self.assertEqual(page.locator('.cdn-content tbody tr').count(),1)
            toggle=page.get_by_role('switch',name='Proxy · edge.other.example.org')
            self.assertFalse(toggle.is_checked())
            self.assertEqual(toggle.evaluate("el=>getComputedStyle(el,'::before').backgroundColor"),"rgb(115, 123, 135)")
            toggle.click()
            page.get_by_text('Confirm live DNS change').wait_for()
            page.keyboard.press('Escape')
            self.assertFalse(toggle.is_checked())
            self.assertEqual(writes,[])
            selector.select_option('example.org')
            page.wait_for_selector('[data-view=dns] [role=status]:has-text("1 record")')
            page.locator('.cdn-domains').get_by_role('button',name='Refresh',exact=True).click()
            page.get_by_text('Connected · 3 domains',exact=False).wait_for()
            row=page.locator('.cdn-content tbody tr').first
            self.assertEqual(row.locator(".server-more").count(),0)
            self.assertTrue(row.get_by_role("button",name="Edit",exact=True).is_visible())
            self.assertTrue(row.get_by_role('button',name='Delete',exact=True).is_visible())
            row.get_by_role('button',name='Edit',exact=True).click()
            self.assertEqual(page.input_value('#modal [name=content]'),'192.0.2.43')
            page.keyboard.press('Escape')
            self.assertEqual(writes,[])
            click('＋ Add record')
            page.fill('#modal [name=name]','www')
            page.fill('#modal [name=content]','192.0.2.1')
            page.check('#modal [name=proxied]')
            click('Preview')
            page.get_by_text('Confirm live DNS change').wait_for()
            self.assertIn('www.example.org',page.inner_text('#modal'))
            self.assertEqual(writes,[])
            click('Confirm changes')
            page.wait_for_selector('#modal',state='hidden')
            self.assertEqual(len(writes),1)
            self.assertTrue(writes[0]['record']['proxied'])
            query.fill('www')
            kind.select_option('A')
            row=page.locator('.cdn-content tbody tr').filter(has_text='www.example.org')
            row.get_by_role('switch',checked=True).click()
            click('Confirm changes')
            row.get_by_role('switch',checked=False).wait_for()
            row.get_by_role('button',name='Edit',exact=True).click()
            page.fill('#modal [name=content]','192.0.2.55')
            click('Preview')
            click('Confirm changes')
            row.get_by_text('192.0.2.55',exact=True).wait_for()
            row.get_by_role('button',name='Delete',exact=True).click()
            click('Confirm deletion')
            row.wait_for(state='detached')
            self.assertEqual(query.input_value(),'www')
            self.assertEqual(kind.input_value(),'A')
            self.assertEqual(selector.input_value(),'example.org')
            self.assertTrue(page.evaluate('window.sameCDNPage'))
            page.context.grant_permissions(['clipboard-read','clipboard-write'])
            records[:]=[dict(type=kind,id=str(i),name='edge.example.org',content=value,ttl=120,proxied=False)
                        for i,(kind,value) in enumerate([('A','192.0.2.43, 192.0.2.44'),('AAAA','2001:db8::1'),('TXT','192.0.2.45')])]
            self.post('account',provider='Cloudflare',cdnLive=True,label='Test CF',token=secrets.token_urlsafe())
            page.reload()
            for network,width in [('ArvanCloud',360),('Cloudflare',1280)]:
                page.set_viewport_size(dict(width=width,height=820))
                click(network)
                addresses=page.locator('.cdn-content .copy-address')
                addresses.nth(2).wait_for()
                self.assertEqual(addresses.count(),3)
                for i,ip in enumerate(['192.0.2.43','192.0.2.44','2001:db8::1']):
                    item=addresses.nth(i)
                    self.assertLess(item.locator('button').bounding_box()['x'],item.locator('bdi').bounding_box()['x'])
                    for target in ['button','bdi']:
                        page.evaluate("navigator.clipboard.writeText('')")
                        item.locator(target).click()
                        page.wait_for_function('async ip=>await navigator.clipboard.readText()===ip',arg=ip)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            page.evaluate('window.sameCDNPage=true')
            switch=page.locator('.cdn-content tbody tr').first.get_by_role('switch')
            switch.click()
            click('Confirm changes')
            page.locator('.cdn-content').get_by_role('switch',checked=True).wait_for(timeout=9000)
            self.assertTrue(page.evaluate('window.sameCDNPage'))
            self.assertEqual(stale,[])
            self.assertEqual(len(writes),5)
            self.assertEqual(errors,[])
            browser.close()

    def test_zzz_vm_browser(self):
        from tests.test_vm_cloud import fixture, MANAGE, DOPRAX
        ids={}
        for provider in [MANAGE,DOPRAX]:
            ids[provider]=self.post('account',provider=provider,label='UI '+provider,manage=True,token=secrets.token_urlsafe())['id']
        server=make_server('127.0.0.1',0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        def catalog_fixture(url,*args,**kwargs):
            response=fixture(url,*args,**kwargs)
            if url.endswith('/servers/plans/1'):
                response['data'][0].update(price_per_month=710000,price_per_hour='1181.00')
            if url.endswith(('/servers/locations','/servers/plans/1')):
                return {'5':response['data'][0]}
            return response
        with patch('adapters.call',side_effect=catalog_fixture),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(4500)
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#accounts']")
            modal=page.locator('#modal')
            def button(label):
                return modal.get_by_role('button',name=label,exact=True)
            for provider in [MANAGE,DOPRAX]:
                page.locator('.provider-switch').get_by_role('button',name=provider).click()
                row=page.locator(f'.provider-line[data-account="{ids[provider]}"]')
                self.assertEqual(row.locator('.provider-controls button').all_text_contents(),['Create Server'])
                machine=page.locator('.provider-list tr').filter(has_text='UI '+provider)
                machine.get_by_role('button',name='More').click()
                machine.get_by_role('button',name='Reboot').wait_for()
                self.assertEqual(machine.get_by_role('button',name='Resize').count(),int(provider==MANAGE))
                self.assertEqual(machine.get_by_role('button',name='Reinstall OS').count(),int(provider==MANAGE))
                page.keyboard.press('Escape')
                row.get_by_role('button',name='Create Server',exact=True).click()
                if provider==MANAGE:
                    rates='1,181 toman / hour · 30-day estimate (720 h): 850,320 toman · Listed monthly price: 710,000 toman'
                    modal.locator('.cloud-plans').get_by_text(rates,exact=True).wait_for()
                button('Create server').click()
                if provider==MANAGE:
                    self.assertEqual(modal.locator('select').first.input_value(),'project')
                    self.assertIn(rates,modal.inner_text())
                modal.locator('.cloud-body input').fill('vm-test')
                button('Create server').click()
                button('Confirm · Create server').wait_for()
                self.assertIn('Test Project' if provider==MANAGE else 'USD 7.95',modal.inner_text())
                if provider==MANAGE:self.assertIn(rates,modal.inner_text())
                self.assertNotIn('undefined',modal.inner_text())
                page.keyboard.press('Escape')
            self.assertEqual(errors,[])
            browser.close()

    def test_zzz_vm_create(self):
        from tests.test_vm_cloud import MANAGE,DOPRAX,UID,fixture
        for provider in [MANAGE,DOPRAX]:
            dop=provider==DOPRAX
            aid=self.post('account',provider=provider,label='Create '+provider,manage=True,token=secrets.token_urlsafe())['id']
            operation=dict(cmd='create',name='vm-test',plan='P1' if dop else '2',region='provm_1' if dop else '1',
                           image='default' if dop else '3',project='project')
            with self.client.session_transaction() as session:
                csrf=session['csrf']
            with patch('adapters.call',side_effect=fixture):
                preview=self.client.post('/api/cloud',json=dict(id=aid,operation=operation),headers={'X-CSRF':csrf}).json
            result=dict(service_id=UID) if dop else dict(data=dict(hash='vm',password='private-password'))
            with patch('provision.resume'),patch('adapters.call',return_value=result) as api:
                created=self.post('cloud',id=aid,operation=operation,confirm=preview['confirm'])
                self.post('cloud',id=aid,operation=operation,confirm=preview['confirm'],expected=400)
                api.assert_called_once()
                state=self.post('state')
                # Complete the synthetic provisioning job before another test resumes it.
                import provision
                from app import connect
                rid=UID if dop else 'project.vm'
                row=dict(provider=provider,address='8.8.8.8',status='running')
                with patch('inventory.discover',return_value={rid:row}):
                    provision.reconcile(connect,app.config)
            self.assertNotIn('private-password',str(state))
            self.assertEqual(state['servers'][created['serverId']]['providerId'],UID if dop else 'project.vm')

    def test_zzzz_doprax_password_import(self):
        import provision,server_access
        from app import connect
        from tests.test_vm_cloud import fixture,UID
        aid=self.post('account',provider='Doprax',label='VM import',token=secrets.token_urlsafe())['id']
        def replies(*args,**kwargs):
            result=fixture(*args,**kwargs)
            if args[0].endswith(UID+'/'):
                result['data']['access'].update(public_ipv4='8.8.8.8',username='ubuntu')
            return result
        with patch.dict(app.config,SSH_ENABLED=True),patch('adapters.call',side_effect=replies):
            with self.client.session_transaction() as session:
                csrf=session['csrf']
            preview=self.client.post('/api/import',json={'id':aid},headers={'X-CSRF':csrf}).json
            self.assertNotIn('private',str(preview))
            result=self.post('import',id=aid,confirm=preview['confirm'],selected=[UID])
            sid=aid+'-'+UID
            self.assertEqual(result['sshSaved'],[sid])
            with connect() as db:
                state,tokens=provision.load(db)
            access=server_access.read_access(app.config['DATA'],sid,state['servers'][sid],tokens)
            self.assertEqual(access['password'],'private')
            self.assertEqual(state['servers'][sid]['sshUser'],'ubuntu')

    def test_zzzz_manage_import(self):
        import provision,server_access,provider_bridge,vm_cloud
        from app import connect
        from tests.test_vm_cloud import fixture
        aid=self.post('account',provider='ManageIt',label='SSH import',token=secrets.token_urlsafe())['id']
        sid=aid+'-project.imported'
        password=secrets.token_urlsafe()
        def replies(*args,**kwargs):
            result=fixture(*args,**kwargs)
            if args[0].endswith('/servers'):
                result['data']=[dict(hash=key,name=key,username='tester',password=pw,
                    status='active',ips=[dict(ip='8.8.8.8')]) for key,pw in [('imported',password),('blank',None)]]
            return result
        with tempfile.TemporaryDirectory() as tmp,provider_bridge.Bridge(tmp+'/sock',provider_bridge.Handler) as bridge, \
             patch.dict(app.config,SSH_ENABLED=True,PROVIDER_SOCKET=tmp+'/sock'),patch('adapters.call',side_effect=replies):
            threading.Thread(target=bridge.serve_forever,daemon=True).start()
            try:
                self.post('cloud',expected=400,id=aid,operation=dict(cmd='manageImport',selected=['project.imported']))
                for index in range(2):
                    with self.client.session_transaction() as session:
                        csrf=session['csrf']
                    preview=self.client.post('/api/import',json={'id':aid},headers={'X-CSRF':csrf}).json
                    self.assertNotIn(password,str(preview))
                    result=self.post('import',id=aid,confirm=preview['confirm'],selected=list(preview['data']))
                    self.assertEqual(result['sshSaved'],[] if index else [sid])
                    self.assertEqual(result['sshMissing'],[aid+'-project.blank'])
                    self.assertNotIn(password,str(result))
                    with connect() as db:
                        state,tokens=provision.load(db)
                    self.assertNotIn(password,str(state)+str(tokens))
                    access=server_access.read_access(app.config['DATA'],sid,state['servers'][sid],tokens)
                    self.assertEqual(access['password'],'manual' if index else password)
                    self.assertFalse(access.get('pin'))
                    self.assertNotIn(password,str(self.post('state')))
                    if not index:
                        from app import pack
                        passphrase=secrets.token_urlsafe()
                        archive=self.post('export',password=passphrase)['file']
                        restored=pack(archive,passphrase,True)
                        self.assertNotIn(password,str(restored))
                        self.assertNotIn(tokens['ssh:'+sid],str(restored))
                    change=dict(id=sid,label='manual',sshUser='manual',sshPassword='manual')
                    self.post('server',**change,expected=400)
                    self.post('server',**change,confirmPasswordChange=False,expected=400)
                    self.assertEqual(self.post('revealSSH',id=sid)['password'],access['password'])
                    self.post('server',**change,confirmPasswordChange=True)
                    self.assertEqual(self.post('revealSSH',id=sid)['password'],'manual')
            finally:
                bridge.shutdown()
        self.assertFalse(vm_cloud.login_fields('user','*****'))

    def test_linode_password_binding(self):
        import provision,server_access
        from app import connect
        aid=self.post('account',provider='Linode',label='Password fixture',token=secrets.token_urlsafe())['id']
        with patch.dict(app.config,SSH_ENABLED=True),patch('provision.resume'):
            for rid,enabled in [('510',True),('511',False)]:
                password=secrets.token_urlsafe()
                with connect() as db:
                    _,tokens=provision.load(db)
                result=provision.create(lambda spec:dict(reference=rid,initialPassword=password),
                    connect,app.config,aid,'Linode',tokens[aid],dict(name='linode-test',region='de',autoSSH=enabled),{})
                sid=result['serverId']
                with connect() as db:
                    state,stored=provision.load(db)
                    server=state['servers'][sid]
                    self.assertNotIn(password,str(state)+str(stored))
                    self.assertEqual('pendingSSH:'+sid in stored,enabled)
                    self.assertTrue(provision.finish_binding(app.config,sid,server,dict(provider='Linode',address='8.8.8.8'),stored))
                    self.assertEqual('ssh:'+sid in stored,enabled)
                    self.assertNotIn('pendingSSH:'+sid,stored)
                    if enabled:
                        self.assertEqual(server['sshUser'],'root')
                        self.assertEqual(server_access.read_access(app.config['DATA'],sid,server,stored)['password'],password)
                    provision.remove_local(state,stored,sid)
                    provision.save(db,state)
                    provision.save_tokens(db,stored)

    def test_zzzz_manage_pending(self):
        import provision,server_access
        from app import connect
        aid=self.post('account',provider='ManageIt',label='SSH pending',token=secrets.token_urlsafe())['id']
        password=secrets.token_urlsafe()
        with connect() as db:
            _,tokens=provision.load(db)
        with patch.dict(app.config,SSH_ENABLED=True),patch('provision.resume'):
            def create(spec):
                return dict(accepted=True,reference='project.pending',initialUsername='test',initialPassword=password)
            result=provision.create(create,connect,app.config,aid,'ManageIt',tokens[aid],
                                    dict(autoSSH=True,name='new-host',region='1'),{})
            sid=result['serverId']
            with connect() as db:
                state,stored=provision.load(db)
            self.assertNotIn(password,str(result)+str(state)+str(stored))
            self.assertIn('pendingSSH:'+sid,stored)
            row=dict(provider='ManageIt',address='8.8.4.4',status='running')
            # Other tests share this database. Reconcile only the new pending VM.
            pending=provision.pending
            def this_job(state,credentials):
                return {k:v for k,v in pending(state,credentials).items() if k==sid}
            with patch('provision.pending',side_effect=this_job), \
                 patch('provision.manage_import',return_value=({'project.pending':row},{})):
                provision.reconcile(connect,app.config)
            with connect() as db:
                state,stored=provision.load(db)
            self.assertNotIn('pendingSSH:'+sid,stored)
            self.assertNotIn(password,str(state)+str(stored))
            self.assertEqual(server_access.read_access(app.config['DATA'],sid,state['servers'][sid],stored)['password'],password)

    def test_zzzz_manage_browser(self):
        from tests.ssh_fixture import Echo
        from tests.test_vm_cloud import fixture
        password=secrets.token_urlsafe()
        peer=Echo(password)
        self.addCleanup(peer.listener.close)
        self.post('account',provider='ManageIt',label='Import SSH browser',token=secrets.token_urlsafe())
        def replies(*args,**kwargs):
            result=fixture(*args,**kwargs)
            if args[0].endswith('/servers'):
                result['data'][0].update(hash='browser',name='browser-ssh',username='tester',password=password,
                                         ips=[dict(ip='8.8.8.8')])
            return result
        server=make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch.dict(app.config,SSH_ENABLED=True),patch('adapters.call',side_effect=replies), \
             patch('server_access.target',return_value=peer.endpoint),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(6000)
            page.on('dialog',lambda dialog:dialog.accept())
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#accounts']")
            page.evaluate("window.manageImportDocument=true")
            page.click('.provider-switch [aria-label=ManageIt]')
            page.locator('.provider-list tr').filter(has_text='Import SSH browser').get_by_role('button',name='Import',exact=True).click()
            page.wait_for_selector("#modal .host-pin code:text('SHA256')")
            self.assertEqual(peer.logins,0)
            page.get_by_role('button',name='Trust and connect').click()
            page.wait_for_selector('#modal',state='hidden')
            self.assertGreater(peer.logins,0)
            self.assertTrue(page.evaluate("window.manageImportDocument"))
            self.assertNotIn(password,page.content())
            browser.close()

    def test_zzzzzzz_provider_buttons(self):
        for provider in adapters.providers:
            self.post('account',provider=provider,label='Buttons '+provider,manage=True,token=secrets.token_urlsafe())
        def fake(provider,token):
            return {str(i):dict(name=provider+'-vm-'+str(i),address='192.0.2.1',region='DE',country='DE',status='off' if i else 'running')
                    for i in range(2 if provider=='Hetzner' else 1)}
        server=make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch('adapters.inventory',side_effect=fake),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport=dict(width=360,height=800))
            page.set_default_timeout(9000)
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#accounts']")
            page.wait_for_function("""()=>document.querySelectorAll('.provider-switch img').length===5 &&
              [...document.querySelectorAll('.provider-switch img')].every(i=>i.naturalWidth>0) &&
              [...document.querySelectorAll('.provider-switch bdi')].every(i=>i.textContent!=='—')""")
            for provider in adapters.providers:
                button=page.locator('.provider-switch button[aria-label="'+provider+'"]')
                button.click()
                rows=page.locator('.provider-list tbody tr')
                self.assertGreater(rows.count(),0)
                for width in (360,1280):
                    page.set_viewport_size(dict(width=width,height=820))
                    self.assertFalse(page.is_visible('[data-view=accounts] > .sheet'))
                    self.assertFalse(page.is_visible('.connection-tools'))
                    controls=page.locator('.provider-line:visible').first.bounding_box()
                    tops=page.locator('.provider-line:visible').first.locator('button:visible').evaluate_all('bs=>bs.map(b=>Math.round(b.getBoundingClientRect().top))')
                    self.assertEqual(len(set(tops)),1)
                    self.assertLessEqual(controls['y']+controls['height'],page.locator('.provider-list').bounding_box()['y'])
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                self.assertEqual(int(button.locator('bdi').inner_text()),rows.count())
                self.assertTrue(all(provider+'-vm-' in row for row in rows.all_text_contents()))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            page.locator('.provider-switch button[aria-label=Hetzner]').click()
            listing=page.locator('.provider-list')
            row=listing.locator('tr').filter(has_text='Buttons Hetzner').filter(has_text='Hetzner-vm-0')
            self.assertEqual(page.locator('[data-view=accounts]').get_by_role('button',name='Preview',exact=True).count(),0)
            page.set_viewport_size(dict(width=360,height=820))
            off=listing.locator('tr').filter(has_text='Buttons Hetzner').filter(has_text='Hetzner-vm-1')
            ip_buttons=listing.locator('.copy-address button')
            self.assertGreaterEqual(ip_buttons.count(),2)
            self.assertEqual(len(set(ip_buttons.evaluate_all('els=>els.map(e=>e.getBoundingClientRect().x)'))),1)
            off.locator('.server-more').click()
            off.get_by_text('روشن کردن',exact=True).wait_for()
            self.assertEqual(off.get_by_text('ریبوت',exact=True).count(),0)
            page.keyboard.press('Escape')
            row.get_by_role('button',name='وارد کردن',exact=True).click()
            row.get_by_text('واردشده',exact=True).wait_for()
            self.assertEqual(row.get_by_role('button',name='وارد کردن',exact=True).count(),0)
            row.locator('.server-more').click()
            row.get_by_text('ریبوت',exact=True).wait_for()
            page.keyboard.press('Escape')
            self.assertEqual(len([v for v in self.post('state')['servers'].values() if v.get('name')=='Hetzner-vm-0']),1)
            page.click('.provider-home')
            self.assertTrue(page.is_visible('.connection-tools button'))
            self.assertTrue(page.is_visible('[data-view=accounts] > .sheet'))
            self.assertEqual(page.locator('.provider-controls:visible').count(),0)
            self.assertEqual(page.locator('.provider-list tbody tr').count(),0)
            self.assertEqual(errors,[])
            browser.close()

    def test_zzzzz_live_workspace(self):
        self.post('server',address='192.0.2.90',country='DE',region='1',label='sync-base')
        server=make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch("adapters.inventory",return_value={}),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            reader=browser.new_page(viewport=dict(width=360,height=800))
            writer=browser.new_page()
            errors=[]
            for page in [writer,reader]:
                page.set_default_timeout(7000)
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(f'http://127.0.0.1:{server.server_port}')
                if page==writer:
                    page.click('#lang')
                    page.wait_for_selector('html[dir=ltr]')
                page.fill('[name=username]','admin')
                page.fill('[name=password]',self.password)
                page.click('#login button[type=submit]')
                page.wait_for_selector('[data-view=dashboard] .overview-totals')
                navigate(page,"nav a[href='#servers']")
                page.wait_for_selector('.country-all')
            reader.evaluate('window.noReload=true')
            count=reader.locator('.country-all .country-count')
            before=int(count.inner_text())
            def write(op,data):
                return writer.evaluate('([op,data])=>api(op,data,true)',[op,data])
            fields=dict(address='192.0.2.91',country='JP',region='Tokyo',label='sync-first')
            sid=write('server',fields)['data']['id']
            reader.locator('[data-view=servers] tbody').get_by_text('sync-first',exact=True).first.wait_for()
            self.assertEqual(int(count.inner_text()),before+1)
            reader.click('[data-country=JP]')
            search=reader.locator('[data-view=servers] input[type=search]')
            search.fill('sync-')
            other=write('server',dict(fields,label='sync-second',address='192.0.2.92'))['data']['id']
            reader.locator('[data-view=servers] tbody').get_by_text('sync-second',exact=True).first.wait_for()
            self.assertEqual(search.input_value(),'sync-')
            self.assertTrue(search.evaluate('el=>el===document.activeElement'))
            self.assertEqual(reader.locator('[data-country=JP]').get_attribute('aria-pressed'),'true')
            self.assertEqual(int(reader.locator('[data-country=JP] .country-count').inner_text()),2)
            reader.click('[data-view=servers] .primary')
            reader.fill('#modal [name=label]','unfinished')
            write('server',dict(fields,id=sid,label='sync-renamed'))
            reader.wait_for_timeout(1750)
            self.assertEqual(reader.input_value('#modal [name=label]'),'unfinished')
            reader.keyboard.press('Escape')
            reader.locator('.panel-question .remove-entry').click()
            reader.locator('[data-view=servers] tbody').get_by_text('sync-renamed',exact=True).first.wait_for()
            navigate(reader,"nav a[href='#notes']")
            reader.fill('#note textarea','unsaved')
            reader.select_option('#note [name=servers]',sid)
            write('note',dict(text='synchronized-note',servers=[sid]))
            reader.locator('#notes p').filter(has_text='synchronized-note').wait_for()
            self.assertEqual(reader.input_value('#note textarea'),'unsaved')
            self.assertEqual(reader.input_value('#note [name=servers]'),sid)
            navigate(reader,"nav a[href='#servers']")
            preview=write('removeServer',dict(id=other))
            write('removeServer',dict(id=other,confirm=preview['confirm']))
            reader.locator('[data-view=servers] tbody').get_by_text('sync-second',exact=True).first.wait_for(state='detached')
            self.assertEqual(int(count.inner_text()),before+1)
            write('account',dict(provider='Hetzner',label='sync-account',fixture=True))
            navigate(reader,"nav a[href='#accounts']")
            reader.locator('[data-view=accounts] tbody').get_by_text('sync-account',exact=True).first.wait_for()
            navigate(reader,"nav a[href='#topology']")
            reader.locator('.graph-node').filter(has_text='sync-renamed').first.wait_for()
            self.assertTrue(reader.evaluate('window.noReload'))
            self.assertEqual(errors,[])
            browser.close()

    def test_zzzzz_state_revision(self):
        state=self.post('state')
        query=dict(revision=state['revision'],auditRevision=state['auditRevision'])
        self.assertEqual(self.post('state',**query),{'unchanged':True})
        self.post('test',id='invalid',expected=400)
        audit=self.post('state',**query)
        self.assertTrue(audit['unchanged'])
        self.assertNotIn('servers',audit)
        self.assertGreater(audit['auditRevision'],state['auditRevision'])
        self.post('note',text='revision test',servers=[])
        updated=self.post('state',**query)
        self.assertNotEqual(updated['revision'],state['revision'])

    def test_zzzzzz_manage_import_many(self):
        aid=self.post('account',provider='Linode',label='Bulk import',manage=False,token=secrets.token_urlsafe())['id']
        rows={str(i):dict(provider='Linode',name='bulk-'+str(i),address='192.0.2.'+str(i),
                          country='DE',region='Berlin',status='running') for i in [51,52,53]}
        server=make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with patch('adapters.inventory',return_value=rows),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page(viewport=dict(width=390,height=844))
            page.set_default_timeout(6000)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr]')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            navigate(page,"nav a[href='#servers']")
            page.wait_for_selector('[data-view=servers] .primary')
            page.evaluate('window.importDocument=true')
            modal=page.locator('#modal')
            for attempt in range(2):
                page.set_viewport_size(dict(width=390 if attempt==0 else 1280,height=844))
                navigate(page,"nav a[href='#accounts']")
                if not attempt:page.click('.provider-switch [aria-label=Linode]')
                machines=page.locator('.provider-list tbody tr').filter(has=page.locator('td:nth-child(5)').filter(has_text='Bulk import'))
                machines.filter(has_text='bulk-51').wait_for()
                self.assertEqual(modal.get_by_role('button',name='Import servers',exact=True).count(),0)
                for n in (51,52,53):
                    row=machines.filter(has_text=f'bulk-{n}')
                    linked=attempt==1 and n!=52
                    self.assertEqual(row.get_by_text('Imported',exact=True).count(),int(linked))
                    self.assertEqual(row.get_by_role('button',name='Import',exact=True).count(),int(not linked))
                if attempt:
                    page.keyboard.press('Escape')
                    break
                first=machines.filter(has_text='bulk-51')
                first.get_by_role('button',name='More').click()
                self.assertEqual(first.get_by_role('button',name='Delete server').count(),0)
                first.get_by_role('button',name='Bulk import').click()
                submit=modal.get_by_role('button',name='Import selected',exact=True)
                self.assertTrue(modal.get_by_role('checkbox',name='bulk-51').is_checked())
                modal.get_by_role('checkbox',name='bulk-53').check()
                submit.click()
                page.wait_for_selector('[data-view=servers] strong:text("bulk-53")')
                self.assertTrue(page.evaluate('window.importDocument'))
                self.assertEqual(page.locator('[data-view=servers] tbody tr').filter(has_text='bulk-').count(),2)
                self.assertEqual({v['providerId'] for v in self.post('state')['servers'].values() if v.get('account')==aid},{'51','53'})
            browser.close()

    def test_panel_notices(self):
        server=make_server("127.0.0.1",0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page=browser.new_page(viewport=dict(width=360,height=800))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.route("**/api/login",lambda r:r.fulfill(status=400,json=dict(error="denied")))
            page.fill("[name=username]","sample")
            page.fill("[name=password]","temporary-fixture")
            page.click("#login button[type=submit]")
            error=page.locator(".panel-notice.failure")
            error.wait_for(timeout=4000)
            self.assertNotIn("temporary-fixture",error.inner_text())
            self.assertTrue(error.evaluate("e=>e.getBoundingClientRect().right<=innerWidth"))
            light=error.evaluate("e=>getComputedStyle(e).backgroundColor")
            page.click("#login-theme")
            self.assertNotEqual(light,error.evaluate("e=>getComputedStyle(e).backgroundColor"))
            error.wait_for(state="detached",timeout=7000)
            page.evaluate("notify('saved')")
            page.locator(".panel-notice.success").wait_for(state="detached",timeout=5000)
            browser.close()

    def test_login_theme(self):
        server=make_server("127.0.0.1",0,app)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path="/usr/bin/chromium",args=["--no-sandbox"])
            page=browser.new_page()
            page.set_default_timeout(5000)
            page.goto(f"http://127.0.0.1:{server.server_port}")
            for lang in ("fa","en"):
                if page.locator("html").get_attribute("lang")!=lang:
                    page.click("#lang")
                    page.wait_for_selector(f"html[lang={lang}]")
                for width in (360,1366):
                    page.set_viewport_size(dict(width=width,height=800))
                    logo=page.locator("#login img")
                    self.assertTrue(logo.evaluate("el=>el.naturalWidth>0 && el.width===64"))
                    self.assertLess(logo.bounding_box()["y"],page.locator("#login input").first.bounding_box()["y"])
                    self.assertFalse(page.is_checked("[name=remember]"))
                    page.fill("#login-password","sample")
                    for kind in ("text","password"):
                        page.click("#show-password")
                        self.assertEqual(page.get_attribute("#login-password","type"),kind)
                        self.assertEqual(page.input_value("#login-password"),"sample")
                    page.fill("[name=username]","sample")
                    page.click("#login-theme")
                    self.assertEqual(page.input_value("[name=username]"),"sample")
                    page.reload()
                    page.wait_for_selector("body.dark")
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
                    page.click("#login-theme")
                    page.wait_for_selector("body:not(.dark)")
            browser.close()

    def test_dashboard_live(self):
        state=self.post('state')
        state.update(sshEnabled=True,notes={},accounts={
            'cloud':dict(provider='Linode',label='Compute'),
            'edge':dict(provider='Cloudflare',label='CDN',cdnLive=True),
            'demo':dict(provider='Hetzner',label='Demo',fixture=True)},
            servers={str(i):dict(label=f'host-{i}',provider='Manual',country=country,region='',
                     address=f'192.0.2.{i}',sshChecked=i<4,sshSaved=i<4,sample=i==5)
                     for i,country in enumerate(['DE','DE','FR','IR','NL'],1)},
            tunnels={str(i):dict(kind='Lightnet',source='1',destination='3',transport='tcp',
                     managed=True,status=status,port=46000+i) for i,status in enumerate(['running','stopped'])})
        server=make_server('127.0.0.1',0,app,threaded=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
            page=browser.new_page()
            page.set_default_timeout(6000)
            errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            metrics={'1':dict(status='online'),'2':dict(status='offline'),'3':dict(status='pending')}
            links={'0':dict(status='running'),'1':dict(status='stopped')}
            page.route('**/api/state',lambda r:r.fulfill(json={'data':state}))
            page.route('**/api/metrics',lambda r:r.fulfill(json={'data':metrics}))
            page.route('**/api/topology',lambda r:r.fulfill(json={'data':dict(links=links,after={'1':1})}))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.fill('[name=username]','admin')
            page.fill('[name=password]',self.password)
            page.click('#login button[type=submit]')
            page.wait_for_selector('[data-view=dashboard] .overview-totals')
            for _ in range(2):
                cards=page.locator('.overview-totals a')
                self.assertEqual(cards.count(),4)
                colors=cards.evaluate_all("""els=>els.flatMap(el=>[getComputedStyle(el).borderInlineStartColor,
                    getComputedStyle(el.querySelector('strong')).color])""")
                self.assertEqual(len(set(colors)),1)
                waiting=page.locator('.overview-panel .waiting')
                self.assertEqual(waiting.count(),4)
                self.assertEqual(set(waiting.evaluate_all("els=>els.map(el=>getComputedStyle(el).backgroundColor)")),{'rgb(249, 115, 22)'})
                page.locator('header').get_by_text('◐',exact=True).click()
            self.assertEqual(page.inner_text('h1'),'داشبورد')
            self.assertEqual(page.locator('.overview-totals strong').all_text_contents(),['۴','۲','۱','۱'])
            self.assertEqual(page.locator('.overview-row progress').count(),3)
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            page.set_viewport_size(dict(width=360,height=820))
            navigate(page,"nav a[href='#tunnels']")
            for view in ('monitoring','automation','tunnels'):
                page.click(f".tunnel-tabs a[href='#{view}']")
                page.wait_for_selector("nav a.current[href='#tunnels']",state='attached')
                page.wait_for_selector(f".tunnel-tabs a[href='#{view}'][aria-current=page]")
                page.wait_for_selector(f'[data-view={view}]:visible')
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            navigate(page,"nav a[href='#dashboard']")
            germany=page.locator(".overview-row[href='#servers?country=DE']")
            self.assertEqual(germany.locator('bdi').inner_text(),'۲')
            germany.locator('img').click()
            page.wait_for_selector('[data-country=DE][aria-pressed=true]')
            listed=page.locator('[data-view=servers] tbody tr:visible')
            self.assertEqual(listed.count(),2)
            self.assertTrue(all(f'host-{n}' in listed.nth(n-1).inner_text() for n in (1,2)))
            page.go_back()
            page.wait_for_selector('[data-view=dashboard]')
            page.set_viewport_size(dict(width=1280,height=820))
            page.click('#lang')
            page.wait_for_selector('html[dir=ltr] .overview-totals')
            page.wait_for_function("""()=>[...document.querySelectorAll('.overview-list')].slice(0,2).every(
              list=>list.querySelector('bdi').textContent==='1')""")
            panels=page.locator('.overview-panel')
            self.assertEqual(panels.nth(0).locator('bdi').all_text_contents(),['1','1','1','1','0'])
            self.assertEqual(panels.nth(1).locator('bdi').all_text_contents(),['1','0','0','1','0'])
            page.evaluate("window.dashboardDocument=true")
            def dashboard():
                navigate(page,"nav a[href='#dashboard']")
                page.wait_for_selector('[data-view=dashboard]')
            def choose(section,status):
                page.click(f".overview-row[href='#{section}?status={status}']")
                page.wait_for_selector(f'[data-view={section}] .status-filter:visible')
            servers=page.locator('[data-view=servers] tbody tr:visible')
            tunnels=page.locator('[data-view=tunnels] tbody tr:visible')
            navigate(page,"nav a[href='#servers']")
            page.fill('[data-view=servers] input[type=search]','no matches')
            dashboard()
            page.click(".overview-row[href='#servers?country=IR'] img")
            page.wait_for_selector('[data-country=IR][aria-pressed=true]')
            self.assertIn('host-4',servers.inner_text())
            page.click('.country-all')
            self.assertEqual(servers.count(),5)
            dashboard()
            choose('servers','online')
            self.assertEqual(servers.count(),1)
            self.assertIn('host-1',servers.inner_text())
            metrics['1']['status']='offline'
            servers.first.wait_for(state='hidden')
            dashboard()
            choose('servers','offline')
            self.assertEqual(servers.count(),2)
            self.assertIn('host-2',servers.all_text_contents()[1])
            page.click('[data-view=servers] .status-filter a')
            page.wait_for_selector('[data-view=servers] .status-filter',state='hidden')
            self.assertEqual(servers.count(),5)
            dashboard()
            choose('tunnels','running')
            self.assertEqual(tunnels.count(),1)
            links['0']['status']='partial'
            tunnels.first.wait_for(state='hidden')
            dashboard()
            page.set_viewport_size(dict(width=360,height=800))
            choose('tunnels','disconnected')
            self.assertEqual(tunnels.count(),1)
            self.assertNotIn('Saved · stopped',tunnels.inner_text())
            page.click('[data-view=tunnels] .status-filter a')
            page.wait_for_selector('[data-view=tunnels] .status-filter',state='hidden')
            self.assertEqual(tunnels.count(),2)
            dashboard()
            self.assertEqual(panels.nth(0).locator('bdi').nth(1).inner_text(),'2')
            self.assertEqual(panels.nth(1).locator('bdi').nth(1).inner_text(),'1')
            self.assertTrue(page.evaluate("window.dashboardDocument"))
            self.assertEqual(errors,[])
            links['0'].update(status='running',ping=23.4,measurement='TCP')
            navigate(page,"nav a[href='#topology']")
            page.wait_for_selector('.edge-label:has-text("23.4 ms")')
            links['0']['ping']=41
            page.wait_for_selector('.edge-label:has-text("41 ms")')
            theme=page.locator('header').get_by_text('◐',exact=True)
            theme.click()
            for width,height in [(1280,720),(360,700),(768,620),(844,390)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.wait_for_function("""()=>{
                    const map=document.querySelector('.routes')
                    const flag=map.querySelector('.graph-node .country-flag')
                    return getComputedStyle(flag).borderRadius==='50%'
                        && flag.offsetWidth===flag.offsetHeight
                        && getComputedStyle(map).overflowY==='auto'
                        && map.querySelector('svg').clientHeight>=410
                }""")
            self.assertGreater(page.locator('.routes').evaluate("el=>{el.scrollTop=80;return el.scrollTop}"),0)
            page.locator('.routes').evaluate("el=>el.scrollTop=0")
            theme.click()
            for width in (360,1280):
                page.set_viewport_size(dict(width=width,height=820))
                page.wait_for_function("w=>document.querySelector('.routes svg').viewBox.baseVal.width===w",arg=322 if width==360 else 820)
                node=page.locator('.graph-node').filter(has_text='host-4')
                node.scroll_into_view_if_needed()
                flag=node.locator('.country-flag').bounding_box()
                ip=node.locator('bdi').bounding_box()
                self.assertLess(ip['x']+ip['width'],flag['x'])
                self.assertEqual(page.locator('.map-zoom:visible').count(),0 if width==360 else 3)
                self.assertTrue(page.evaluate("""()=>{
                    const flags=[...document.querySelectorAll('.graph-node .node-glow')].map(e=>e.getBoundingClientRect())
                    return [...document.querySelectorAll('.graph-edge .line')].every(path=>
                        [0,path.getTotalLength()].every(d=>{
                            const p=path.getPointAtLength(d).matrixTransform(path.getScreenCTM())
                            return flags.some(f=>Math.hypot(f.x+f.width/2-p.x,f.y+f.height/2-p.y)<1)
                        }))
                }"""))
                self.assertTrue(page.evaluate("""()=>{
                    const [a,b]=Array.from(document.querySelectorAll('.edge-label'),e=>e.getBoundingClientRect())
                    return a.bottom<b.top || b.bottom<a.top
                }"""))
                self.assertEqual(page.locator('.move-server').count(),0)
                first=page.locator('.graph-node').filter(has_text='host-1')
                second=page.locator('.graph-node').filter(has_text='host-3')
                unlinked=page.locator('.graph-node').filter(has_text='host-2')
                self.assertLess(second.bounding_box()['y'],unlinked.bounding_box()['y'])
                page.locator('.edit-order').click()
                self.assertTrue(page.get_by_role('button',name='Move up · host-1').is_disabled())
                self.assertTrue(page.get_by_role('button',name='Move up · host-2').is_disabled())
                page.get_by_role('button',name='Move down · host-1').click()
                self.assertGreater(first.bounding_box()['y'],second.bounding_box()['y'])
                page.locator('.edit-order').click()
                self.assertEqual(page.locator('.move-server').count(),0)
                page.reload()
                first.wait_for()
                self.assertGreater(first.bounding_box()['y'],second.bounding_box()['y'])
                page.locator('.edit-order').click()
                page.get_by_role('button',name='Move up · host-1').click()
                self.assertLess(first.bounding_box()['y'],second.bounding_box()['y'])
                page.get_by_text('Auto layout',exact=True).click()
                page.locator('.edit-order').click()
            navigate(page,"nav a[href='#security']")
            page.click('[data-view=security] button')
            self.assertEqual(page.input_value('#modal [name=username]'),'admin')
            page.keyboard.press('Escape')
            self.assertEqual(errors,[])
            browser.close()
