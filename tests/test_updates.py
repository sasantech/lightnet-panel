import os
import unittest
from unittest.mock import patch
import threading
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server
from tests import test_panel
from personal import updater
import panel_update
from version import VERSION


class TestUpdate(unittest.TestCase):
    def test_pinned_release(self):
        info=dict(status='ready',latest='9.0.0',commit='a'*40)
        with patch.object(panel_update,'exchange',return_value=info) as call:
            for d in [dict(action='apply'),dict(action='apply',confirm=True,commit='b'*40)]:
                self.assertEqual(panel_update.request(d)['status'],'expired')
            self.assertTrue(all(c.args==('status',) for c in call.call_args_list))
            panel_update.request(dict(action='apply',confirm=True,commit='a'*40))
            call.assert_called_with('apply '+'a'*40)
        with patch.dict(updater.state,dict(info,checked=9999999999)):
            self.assertEqual(updater.request('apply','b'*40)['status'],'expired')

    def test_progress(self):
        import time
        import tempfile
        from pathlib import Path
        from personal.download import measure
        with tempfile.TemporaryDirectory() as folder, patch.dict(updater.state,status='ready',latest='9.0.0',commit='a'*40,checked=time.time()):
            path=Path(folder)
            headers=path/'headers'
            headers.write_bytes(b'HTTP/2 302\r\nContent-Length: 3\r\n\r\nHTTP/2 200\r\ncontent-length: 500\r\n\r\n')
            target=path/'file'
            target.write_bytes(b'x'*100)
            self.assertEqual(measure(headers,target),(100,500))
            with patch.object(updater.threading,'Thread'):
                first=updater.request('apply','a'*40)
            script=path/'setup'
            script.write_text('printf "backup\\nsource\\nengines\\ndownload\\nbytes 100 500 20\\nsecret=private\\nverify\\nrollback\\nrestored\\n" >> "$LIGHTNET_PROGRESS"\nexit 1\n')
            original=updater.subprocess.Popen
            with patch.object(updater.subprocess,'Popen',side_effect=lambda *a,**kw:original(*a,cwd=folder,**kw)):
                updater.worker('apply','a'*40)
            info=updater.request('status')
            self.assertEqual(info['status'],'failed')
            self.assertEqual(first['run']['step'],'check')
            run=info['run']
            self.assertEqual((run['step'],run['rollback'],run['speed']),('verify','restored',20))
            self.assertNotIn('private',str(run))
            self.assertEqual(run['events'][-1][1],'failed')
            updater.finish('done')
            self.assertEqual(updater.request('status')['run']['result'],'done')

    def test_browser(self):
        app=test_panel.app
        password=os.urandom(18).hex()
        with test_panel.tempfile.TemporaryDirectory() as folder,patch.dict(app.config,DATA=folder):
            import app as module
            module.init()
            self.assertEqual(app.test_cli_runner().invoke(module.setup,input=(password+'\n')*2).exit_code,0)
            server=make_server('127.0.0.1',0,app,threaded=True)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            status=dict(status='idle',latest='',commit='')
            calls=[]
            def exchange(command):
                calls.append(command)
                if command=='check':
                    status.update(status='ready',latest=VERSION,checked=1700000000,commit='a'*40)
                if command.startswith('apply '):
                    status.update(status='updating',run=dict(target='9.0.0',steps=updater.STEPS,step='download',
                        events=[[1700000000,'backup'],[1700000010,'download']],elapsed=65,
                        result='updating',size=1048576,total=2097152,speed=524288))
                return status
            with patch.object(panel_update,'exchange',side_effect=exchange),sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
                page=browser.new_page()
                page.set_default_timeout(5000)
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.click('#lang')
                page.wait_for_selector('html[dir=ltr]')
                page.fill('[name=username]','admin')
                page.fill('[name=password]',password)
                page.click('#login button[type=submit]')
                page.wait_for_selector('.release-summary span:text("Up to date")')
                self.assertIn('check',calls)
                status.update(latest='9.0.0',notes='<strong>Changes</strong>')
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                page.wait_for_selector('nav a.has-update')
                test_panel.navigate(page,"nav a[href='#update']")
                page.wait_for_selector('.update-versions bdi:text("9.0.0")')
                self.assertIn('Last successful check',page.inner_text('.release-checked'))
                self.assertIn('<strong>Changes</strong>',page.inner_text('.release-notes'))
                self.assertIn(VERSION,page.inner_text('.update-versions'))
                page.locator('.update-card .primary').click()
                self.assertFalse(any(c.startswith('apply ') for c in calls))
                page.locator('.panel-question').get_by_text('Update now',exact=True).click()
                page.wait_for_selector('.update-report li[data-state=active]:has-text("Download")')
                self.assertEqual(page.locator('.update-report progress').get_attribute('value'),'50')
                self.assertIn('0.5 MiB/s',page.inner_text('.update-report'))
                page.click('.update-report summary')
                self.assertIn('Encrypted backup',page.inner_text('.update-report [role=log]'))
                page.reload()
                page.wait_for_selector('.update-report li[data-state=active]')
                page.set_viewport_size(dict(width=375,height=800))
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth"))
                status.update(status='unavailable')
                page.wait_for_selector('.update-card p:has-text("Reconnecting")')
                self.assertEqual(page.locator('.update-report progress').get_attribute('value'),'50')
                status['run'].update(result='failed',step='restart',rollback='restored')
                status.update(status='failed')
                page.wait_for_selector('.update-report:has-text("Previous release restored")')
                status['run'].update(result='done',step='health',rollback='')
                status.update(status='done',latest=VERSION)
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                page.wait_for_selector('.update-report progress[value="100"]')
                self.assertEqual(len([c for c in calls if c.startswith('apply ')]),1)
                self.assertIn('apply '+'a'*40,calls)
                browser.close()
