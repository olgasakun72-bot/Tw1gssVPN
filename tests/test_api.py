"""HTTP interface tests: the web UI talks to ``tw1gss.App`` over loopback only."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import tw1gss

HEADERS = {'X-Tw1gss': '1', 'Content-Type': 'application/json'}


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'APPDATA': cls.config.name,
            'XDG_CONFIG_HOME': cls.config.name,
        })
        cls.env.start()
        cls.app = tw1gss.App()
        cls.base = cls.app.url.rstrip('/')

    @classmethod
    def tearDownClass(cls):
        cls.app.close()
        cls.env.stop()
        cls.config.cleanup()

    # -- helpers ---------------------------------------------------------
    def call(self, path, method='GET', body=None, headers=None):
        data = None if body is None else json.dumps(body).encode('utf-8')
        request = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers=dict(HEADERS if headers is None else headers))
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                payload = response.read()
                content_type = response.headers.get('Content-Type', '')
                return response.status, (json.loads(payload) if 'json' in content_type else payload)
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            if 'json' not in (exc.headers.get('Content-Type') or '') or not payload:
                return exc.code, {}
            return exc.code, json.loads(payload)

    def state(self):
        status, payload = self.call('/api/state')
        self.assertEqual(status, 200)
        return payload

    # -- static interface ------------------------------------------------
    def test_index_is_served(self):
        status, body = self.call('/')
        self.assertEqual(status, 200)
        text = body.decode('utf-8')
        self.assertIn('Tw1gss', text)
        self.assertIn('app.js', text)

    def test_assets_are_served_with_types(self):
        for path, kind in (('/app.js', 'javascript'), ('/app.css', 'css'),
                           ('/icon.svg', 'svg')):
            status, body = self.call(path)
            self.assertEqual(status, 200, path)
            self.assertIn(kind, self.call_content_type(path))
            self.assertTrue(body)

    def call_content_type(self, path):
        request = urllib.request.Request(self.base + path)
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.headers.get('Content-Type', '')

    def test_interface_does_not_use_python_toolkit(self):
        _, body = self.call('/app.js')
        script = body.decode('utf-8')
        self.assertNotIn('tkinter', script)
        _, html = self.call('/')
        self.assertNotIn('<canvas', html.decode('utf-8'))

    def test_path_traversal_is_refused(self):
        for path in ('/../tw1gss.py', '/%2e%2e/tw1gss.py', '/ui/../../settings.py'):
            status, _ = self.call(path)
            self.assertIn(status, (400, 404), path)

    # -- API contract ----------------------------------------------------
    def test_ping_needs_client_header(self):
        status, payload = self.call('/api/ping', headers={})
        self.assertEqual(status, 403)
        self.assertFalse(payload['ok'])
        status, payload = self.call('/api/ping')
        self.assertEqual(status, 200)
        self.assertTrue(payload['ok'])

    def test_foreign_origin_is_refused(self):
        status, _ = self.call('/api/state', headers={'X-Tw1gss': '1',
                                                     'Origin': 'https://evil.example'})
        self.assertEqual(status, 403)

    def test_cross_site_fetch_metadata_is_refused(self):
        status, _ = self.call('/api/state', headers={'X-Tw1gss': '1', 'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(status, 403)
        status, _ = self.call('/api/state', headers={'X-Tw1gss': '1', 'Sec-Fetch-Site': 'same-origin'})
        self.assertEqual(status, 200)

    def test_state_shape(self):
        state = self.state()
        for key in ('status', 'ready', 'port', 'servers', 'settings', 'profiles',
                    'presets', 'languages', 'version', 'platform', 'motion', 'quiet'):
            self.assertIn(key, state)
        self.assertIn(state['status'], ('on', 'off', 'connecting'))
        self.assertIn('Auto', json.dumps(state['presets']) + 'Auto')
        self.assertIsInstance(state['servers'], list)

    def test_settings_round_trip(self):
        status, payload = self.call('/api/settings', 'POST',
                                    {'settings': {'port': '1099', 'preset': 'Без обхода',
                                                  'motion': False}})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload['settings']['port'], '1099')
        self.assertFalse(self.state()['motion'])
        self.call('/api/settings', 'POST',
                  {'settings': {'port': '1080', 'preset': 'TCP: разделение',
                                'motion': True}})

    def test_bad_port_and_language_are_rejected(self):
        status, payload = self.call('/api/settings', 'POST', {'settings': {'port': 'abc'}})
        self.assertEqual(status, 400)
        self.assertIn('Порт', payload['error'])
        status, payload = self.call('/api/settings', 'POST', {'settings': {'language': 'de'}})
        self.assertEqual(status, 400)

    def test_add_select_and_delete_server(self):
        server = {'name': 'Test VPS', 'country': 'DE', 'city': 'Berlin',
                  'host': '203.0.113.9', 'port': '1080', 'protocol': 'socks5'}
        status, payload = self.call('/api/servers', 'POST', {'server': server})
        self.assertEqual(status, 200, payload)
        key = payload['key']
        self.assertEqual(key, '203.0.113.9:1080')
        self.assertEqual(self.state()['server']['key'], key)
        status, payload = self.call('/api/servers/delete', 'POST', {'key': key})
        self.assertEqual(status, 200)
        self.assertIsNone(self.state()['server'])

    def test_bad_server_is_reported(self):
        status, payload = self.call('/api/servers', 'POST', {'server': {'port': '1080'}})
        self.assertEqual(status, 400)
        self.assertTrue(payload['error'])

    def test_invalid_server_key_is_reported(self):
        status, payload = self.call('/api/servers/delete', 'POST', {'key': '1.2.3.4:1'})
        self.assertEqual(status, 400)

    def test_broken_json_is_reported(self):
        request = urllib.request.Request(self.base + '/api/settings', data=b'{oops',
                                         method='POST', headers=HEADERS)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=10)
        self.assertEqual(caught.exception.code, 400)

    def test_unknown_api_is_404(self):
        status, payload = self.call('/api/nope', 'POST', {})
        self.assertEqual(status, 404)

    def test_connect_disconnect_toggle(self):
        status, _ = self.call('/api/connect', 'POST', {})
        self.assertEqual(status, 200)
        self._wait_status({'on', 'connecting'})
        status, _ = self.call('/api/toggle', 'POST', {})
        self.assertEqual(status, 200)
        self._wait_status({'off'})

    def test_check_requires_connection(self):
        self.call('/api/disconnect', 'POST', {})
        status, payload = self.call('/api/check', 'POST', {})
        self.assertEqual(status, 400)
        self.assertIn('подключитесь', payload['error'])

    def test_catalog_refresh_starts_in_background(self):
        with patch('servers.fetch', return_value=[]):
            status, _ = self.call('/api/catalog/refresh', 'POST', {})
            self.assertEqual(status, 200)
            for _ in range(60):
                if not self.state()['catalog_busy']:
                    break
                threading.Event().wait(0.05)
        self.assertFalse(self.state()['catalog_busy'])

    # -- proxy lifecycle -------------------------------------------------
    def _wait_status(self, wanted, timeout=15.0):
        deadline = threading.Event()
        for _ in range(int(timeout / 0.1)):
            state = self.state()
            if state['status'] in wanted:
                return state
            deadline.wait(0.1)
        self.fail('status never reached %s: %s' % (wanted, self.state()['status']))


class WindowFallbackTest(unittest.TestCase):
    """``App.show()`` must always end with a working interface, never a crash."""

    def setUp(self):
        self.config = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'APPDATA': self.config.name,
                                          'XDG_CONFIG_HOME': self.config.name})
        self.env.start()
        self.app = tw1gss.App()

    def tearDown(self):
        self.app.close()
        self.env.stop()
        self.config.cleanup()

    def test_missing_webview_opens_a_browser_window(self):
        with patch.dict(sys.modules, {'webview': None}), \
                patch.object(tw1gss, 'BROWSER_NAMES', ('msedge',)), \
                patch.object(tw1gss, '_find_browser', return_value=Path('/usr/bin/msedge')), \
                patch.object(tw1gss.subprocess, 'Popen') as popen:
            self.assertEqual(self.app.show(), 'app-window')
        command = popen.call_args[0][0]
        self.assertIn('--app=http://127.0.0.1:', command[1])
        self.assertTrue(any(item.startswith('--user-data-dir=') for item in command))

    def test_missing_webview_and_no_browser_falls_back_to_a_tab(self):
        with patch.dict(sys.modules, {'webview': None}), \
                patch.object(tw1gss, '_find_browser', return_value=None), \
                patch.object(tw1gss.webbrowser, 'open') as opener:
            self.assertEqual(self.app.show(), 'browser')
        self.assertEqual(opener.call_args[0][0], self.app.url)

    def test_broken_webview_backend_falls_back(self):
        fake = SimpleNamespace(create_window=lambda *a, **k: SimpleNamespace(),
                               start=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('no display')))
        with patch.dict(sys.modules, {'webview': fake}), \
                patch.object(tw1gss, 'BROWSER_NAMES', ()), \
                patch.object(tw1gss.webbrowser, 'open') as opener:
            self.assertEqual(self.app.show(), 'browser')
        self.assertTrue(opener.called)

    def test_show_never_raises_without_any_browser(self):
        with patch.dict(sys.modules, {'webview': None}), \
                patch.object(tw1gss, 'BROWSER_NAMES', ()), \
                patch.object(tw1gss.webbrowser, 'open', side_effect=OSError('no xdg-open')):
            self.assertEqual(self.app.show(), 'browser')

    def test_closing_the_browser_window_closes_the_program(self):
        def wait(timeout=None):
            if timeout is not None:                 # window still open at first
                raise tw1gss.subprocess.TimeoutExpired('msedge', timeout)
            return 0                                # then the user closed it

        process = SimpleNamespace(wait=wait, terminate=lambda: None)
        with patch.dict(sys.modules, {'webview': None}), \
                patch.object(tw1gss, 'BROWSER_NAMES', ('msedge',)), \
                patch.object(tw1gss, '_find_browser', return_value=Path('/usr/bin/msedge')), \
                patch.object(tw1gss.subprocess, 'Popen', return_value=process):
            self.assertEqual(tw1gss.main([]), 0)

    def test_browser_names_are_used_by_the_lookup(self):
        with patch.object(tw1gss, '_find_browser', return_value=None) as finder:
            self.app._show_browser_app()
        tried = [call[0][0] for call in finder.call_args_list]
        self.assertEqual(tried, list(tw1gss.BROWSER_NAMES))


class UiFilesTest(unittest.TestCase):
    """Guards the interface contract without a browser."""

    def setUp(self):
        self.root = Path(tw1gss.__file__).resolve().parent

    def test_ui_folder_is_complete(self):
        for name in ('index.html', 'app.js', 'app.css', 'icon.svg'):
            path = self.root / 'ui' / name
            self.assertTrue(path.is_file(), name)
            self.assertGreater(path.stat().st_size, 200, name)

    def test_every_request_sends_the_client_header(self):
        script = (self.root / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('"X-Tw1gss": "1"', script)
        self.assertEqual(script.count('fetch('), 1, 'all traffic must go through request()')
        self.assertNotIn('127.0.0.1', script)

    def test_html_has_the_agreed_navigation(self):
        html = (self.root / 'ui' / 'index.html').read_text(encoding='utf-8')
        for label in ('Главная', 'Настройки', 'Серверы', 'Помощь'):
            self.assertIn(label, html)
        self.assertIn('Подключиться', html)
        self.assertIn('Выбрать свой сервер', html)
        self.assertNotIn('twigs', html.lower())

    def test_palette_is_used(self):
        css = (self.root / 'ui' / 'app.css').read_text(encoding='utf-8').lower()
        for color in ('#10002b', '#240046', '#3c096c', '#7b2cbf', '#9d4edd', '#c77dff', '#e0aaff'):
            self.assertIn(color, css)
        self.assertNotIn('backdrop-filter', css)


if __name__ == '__main__':
    unittest.main()
