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
                    return dict(status,status='updating')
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
                page.wait_for_selector('.update-card p:text("Backing up")')
                self.assertIn('apply '+'a'*40,calls)
                browser.close()
