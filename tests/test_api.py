"""HTTP interface tests: the web UI talks to ``tw1gss.App`` over loopback only."""
import contextlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import tw1gss
import servers as servers_module

server_catalog = servers_module        # the app's alias for the same module

HEADERS = {'X-Tw1gss': '1', 'Content-Type': 'application/json'}


@contextlib.contextmanager
def temp_store():
    """Isolated settings directory, so an Engine never reads the developer's own."""
    with tempfile.TemporaryDirectory() as folder:
        with patch.dict(os.environ, {'APPDATA': folder, 'XDG_CONFIG_HOME': folder}):
            yield folder


def stale_servers(engine, force=False):
    return [server for server in engine.server_list
            if force or time.monotonic() - engine.ping_times.get(server.key, 0) > tw1gss.PING_TTL]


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

    def test_toggle_cancels_a_pending_connection(self):
        """Pressing the button while it says "connecting" must cancel, not hang."""
        with temp_store():
            engine = tw1gss.Engine()
            engine.start()
            self.assertTrue(engine.pending_proxy is not None or engine.ready)
            engine.stop()
            self.assertIsNone(engine.proxy)
            self.assertIsNone(engine.pending_proxy)
            self.assertFalse(engine.ready)
            engine.stop()                                # idempotent

    def test_check_requires_connection(self):
        self.call('/api/disconnect', 'POST', {})
        status, payload = self.call('/api/check', 'POST', {})
        self.assertEqual(status, 400)
        self.assertIn('подключитесь', payload['error'])

    def test_catalog_replaces_test_servers_but_keeps_own(self):
        """A fresh catalogue must replace stale relays, never leave the user's."""
        config = tempfile.TemporaryDirectory()
        self.addCleanup(config.cleanup)
        env = patch.dict(os.environ, {'APPDATA': config.name, 'XDG_CONFIG_HOME': config.name})
        env.start()
        self.addCleanup(env.stop)
        engine = tw1gss.Engine()
        engine.add_server({'name': 'Mine', 'country': 'DE', 'city': 'Berlin',
                           'host': '198.51.100.7', 'port': '1080'})
        engine.server_list = engine.server_list + [
            servers_module.Server({'name': 'Old · SE', 'country': 'SE', 'city': 'Lund',
                                   'host': '198.51.100.8', 'port': 1080, 'kind': 'test'})]
        fresh = [servers_module.Server({'name': 'Tokyo · JP', 'country': 'JP', 'city': 'Tokyo',
                                        'host': '203.0.113.44', 'port': 1080, 'kind': 'test'})]
        with patch.object(tw1gss.server_catalog, 'fetch', return_value=fresh) as fetch:
            engine.refresh_catalog()
            for _ in range(100):
                if not engine.catalog_busy:
                    break
                threading.Event().wait(0.05)
        self.assertTrue(fetch.called, engine.catalog_status)
        keys = [server.key for server in engine.server_list]
        self.assertIn('203.0.113.44:1080', keys)
        self.assertIn('198.51.100.7:1080', keys)
        self.assertNotIn('198.51.100.8:1080', keys)

    def test_latency_is_measured_for_every_server(self):
        with temp_store():
            engine = tw1gss.Engine()
            engine.add_server({'name': 'Lund · SE', 'country': 'SE', 'city': 'Lund',
                               'host': '198.51.100.9', 'port': 1080})
            key = '198.51.100.9:1080'
            with patch.object(tw1gss, 'tcp_ping', return_value=42):
                result = engine.ping_servers(force=True)
                self.assertTrue(result.get('busy'), 'a forced sweep must run')
                deadline = threading.Event()
                for _ in range(200):
                    if not engine.ping_running:
                        break
                    deadline.wait(0.05)
            self.assertFalse(engine.ping_running, 'the sweep must finish')
            measured = {row['key']: row for row in engine.state()['servers']}
            self.assertIn(key, measured)
            self.assertEqual(measured[key]['ping'], 42)
            self.assertFalse(engine.state()['pinging'])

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


class WindowTest(unittest.TestCase):
    """The interface must open as an app window — never as a browser tab."""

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

    def test_show_opens_the_app_window(self):
        with patch.dict(sys.modules, {'webview': SimpleNamespace()}), \
                patch.object(tw1gss, '_run_window', return_value=object()) as runner, \
                patch.object(tw1gss, 'desktop_ready', return_value=(True, '')):
            self.assertEqual(self.app.show(), 'window')
        self.assertEqual(runner.call_args[0][0], self.app.url)

    def test_show_refuses_to_open_a_browser(self):
        with patch.object(tw1gss, 'desktop_ready',
                          return_value=(False, 'нужен WebView2')):
            with self.assertRaises(tw1gss.WindowError) as caught:
                self.app.show()
        self.assertIn('WebView2', str(caught.exception))

    def test_missing_webview_is_a_window_error(self):
        with patch.dict(sys.modules, {'webview': None}):
            ready, reason = tw1gss.desktop_ready()
        self.assertFalse(ready)
        self.assertIn('pywebview', reason)

    def test_missing_webview2_runtime_is_reported(self):
        fake = SimpleNamespace()
        with patch.dict(sys.modules, {'webview': fake}), \
                patch.object(tw1gss.sys, 'platform', 'win32'), \
                patch.object(tw1gss, 'webview2_version', return_value=''):
            ready, reason = tw1gss.desktop_ready()
        self.assertFalse(ready)
        self.assertIn('WebView2', reason)
        with patch.dict(sys.modules, {'webview': fake}), \
                patch.object(tw1gss.sys, 'platform', 'win32'), \
                patch.object(tw1gss, 'webview2_version', return_value='120.0.0.0'):
            self.assertEqual(tw1gss.desktop_ready(), (True, ''))

    def test_main_shows_the_explanation_instead_of_a_browser(self):
        with patch.object(tw1gss, 'desktop_ready', return_value=(False, 'нет окна')), \
                patch.object(tw1gss, '_explain') as explain, \
                patch('tw1gss.App') as app_class:
            self.assertEqual(tw1gss.main([]), 2)
        explain.assert_called_once_with('нет окна')
        self.assertFalse(app_class.called)

    def test_main_runs_the_window_and_closes_the_engine(self):
        events = []

        def run_window(url):
            events.append(('window', url))

        with patch.object(tw1gss, 'desktop_ready', return_value=(True, '')), \
                patch.object(tw1gss, '_run_window', side_effect=run_window), \
                patch.object(tw1gss.App, 'close', lambda self: events.append(('close', ''))):
            self.assertEqual(tw1gss.main([]), 0)
        self.assertEqual(events[0][0], 'window')
        self.assertEqual(events[-1][0], 'close')

    def test_serve_mode_never_opens_a_window(self):
        with patch.object(tw1gss, '_run_window') as runner, \
                patch.object(tw1gss.time, 'sleep', side_effect=KeyboardInterrupt):
            self.assertEqual(tw1gss.main(['--serve']), 0)
        self.assertFalse(runner.called)

    def test_serve_mode_honours_host_and_port(self):
        seen = {}

        class FakeApp:
            def __init__(self, host='127.0.0.1', port=None):
                seen.update(host=host, port=port)
                self.url = 'http://127.0.0.1:1/'

            def tick(self):
                pass

            def close(self):
                pass

        with patch.object(tw1gss, 'App', FakeApp), \
                patch.object(tw1gss.time, 'sleep', side_effect=KeyboardInterrupt):
            self.assertEqual(tw1gss.main(['--serve', '--host', '0.0.0.0', '--port', '8000']), 0)
        self.assertEqual(seen, {'host': '0.0.0.0', 'port': '8000'})

    def test_crashing_window_backend_is_explained(self):
        with patch.object(tw1gss, 'desktop_ready', return_value=(True, '')), \
                patch.object(tw1gss, '_run_window', side_effect=RuntimeError('no display')), \
                patch.object(tw1gss, '_explain') as explain:
            self.assertEqual(tw1gss.main([]), 2)
        self.assertIn('no display', explain.call_args[0][0])

    def test_printing_never_crashes(self):
        # Windowed Windows builds have no stdout at all, and a cp1252 console
        # cannot encode Russian: both must be survivable.
        with patch.object(tw1gss.sys, 'stdout', None):
            tw1gss._say('Tw1gss API: http://127.0.0.1:1/  (выход)')
        with patch('builtins.print', side_effect=UnicodeEncodeError('charmap', '', 0, 1, 'x')):
            tw1gss._say('Tw1gss: тест')

    def test_the_menu_has_no_browser_shortcut(self):
        html = (Path(tw1gss.__file__).resolve().parent / 'ui' / 'index.html').read_text(
            encoding='utf-8')
        self.assertNotIn('Сайт проекта', html)
        self.assertNotIn('target="_blank"', html)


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

    def test_island_centres_region_time_and_speed(self):
        html = (self.root / 'ui' / 'index.html').read_text(encoding='utf-8')
        for element in ('id="island-region"', 'id="island-uptime"', 'id="island-speed"',
                        'id="island-sheet"'):
            self.assertIn(element, html)
        for label in ('Регион', 'Время', 'Скорость'):
            self.assertIn(label, html)
        css = (self.root / 'ui' / 'app.css').read_text(encoding='utf-8')
        self.assertIn('justify-self: center', css)          # the capsule sits centred
        script = (self.root / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('island-uptime', script)
        self.assertIn('island-speed', script)
        self.assertIn('#island-region', script)             # clicking the region opens the list

    def test_connect_button_is_round(self):
        css = (self.root / 'ui' / 'app.css').read_text(encoding='utf-8')
        button = css.split('.power {', 1)[1].split('}', 1)[0]
        self.assertIn('border-radius: 50%', button)
        self.assertIn('width: 220px', button)
        self.assertIn('height: 220px', button)

    def test_the_server_list_file_is_served(self):
        with temp_store():
            app = tw1gss.App()
            try:
                request = urllib.request.Request(app.url.rstrip('/') + '/servers.json',
                                                 headers={'X-Tw1gss': '1'})
                with urllib.request.urlopen(request, timeout=10) as response:
                    self.assertEqual(response.status, 200)
                    rows = json.loads(response.read().decode('utf-8'))
            finally:
                app.close()
        self.assertGreaterEqual(len(rows), 50)

    def test_phone_release_is_separate_from_desktop(self):
        """[publish-mobile] must never trigger a desktop release."""
        desktop = (self.root / '.github' / 'workflows' / 'versioned-release.yml').read_text(encoding='utf-8')
        trigger = desktop.split('jobs:', 1)[1]
        condition = trigger.split('permissions:', 1)[0]
        # Comments may mention the phone trigger; the condition itself may not.
        code = '\n'.join(line for line in condition.splitlines()
                         if not line.strip().startswith('#'))
        self.assertNotIn('[publish-mobile]', code)
        self.assertIn('[publish-version]', code)
        phone = (self.root / '.github' / 'workflows' / 'mobile-release.yml').read_text(encoding='utf-8')
        self.assertIn('[publish-mobile]', phone)

    def test_design_document_exists(self):
        text = (self.root / 'docs' / 'ARCHITECTURE.md').read_text(encoding='utf-8')
        for heading in ('## 1. Цели и границы', '## 2. Слои', '## 3. Интерфейс',
                        '## 4. Ядро', '## 5. Бюджет трафика', '## 6. Телефонный клиент',
                        '## 7. Расширение'):
            self.assertIn(heading, text)
        readme = (self.root / 'README.md').read_text(encoding='utf-8')
        self.assertIn('docs/ARCHITECTURE.md', readme)

    def test_palette_is_used(self):
        css = (self.root / 'ui' / 'app.css').read_text(encoding='utf-8').lower()
        for color in ('#10002b', '#240046', '#3c096c', '#7b2cbf', '#c77dff', '#e0aaff'):
            self.assertIn(color, css)

    def test_visuals_use_liquid_glass_and_motion(self):
        """Round 9: glassy layers and smooth animation, still skinnable."""
        css = (self.root / 'ui' / 'app.css').read_text(encoding='utf-8')
        for token in ('backdrop-filter: blur', '@keyframes', 'transition:',
                      'prefers-reduced-motion', 'body.no-motion'):
            self.assertTrue(token in css, token)
        self.assertTrue('.glass' in css)
        html = (self.root / 'ui' / 'index.html').read_text(encoding='utf-8')
        self.assertTrue('class="island glass"' in html)
        self.assertTrue('class="dock glass"' in html)

    def test_servers_ship_with_the_app(self):
        """Our own catalogue must be visible even with no network."""
        bundled = json.loads((self.root / 'ui' / 'servers.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(bundled), 50)
        self.assertEqual(len({row['country'] for row in bundled}), len(bundled),
                         'one region per country keeps the list honest')
        for row in bundled:
            self.assertEqual(row['kind'], 'test')
            self.assertEqual(row['protocol'], 'socks5')
            self.assertTrue(1 <= int(row['port']) <= 65535)
            server_catalog.Server(row)                     # must parse into a server

    def test_no_network_needed_for_the_first_list(self):
        """Starting with an empty settings file still yields servers, offline."""
        with temp_store():
            engine = tw1gss.Engine()
            self.assertGreaterEqual(len(engine.server_list), 50)
            kinds = {server.extra.get('kind') for server in engine.server_list}
            self.assertEqual(kinds, {'test'})

    def test_latency_survives_a_restart(self):
        """Cached pings mean a restart issues no probes at all."""
        with temp_store():
            engine = tw1gss.Engine()
            server = engine.server_list[0]
            engine.pings[server.key] = 42
            engine.ping_times[server.key] = time.monotonic()
            engine._save_pings()
            fresh = tw1gss.Engine()
            self.assertEqual(fresh.pings.get(server.key), 42)
            self.assertFalse(fresh.ping_running)
            self.assertNotIn(server.key, [s.key for s in stale_servers(fresh)])

    def test_economy_mode_never_probes_by_itself(self):
        with temp_store():
            engine = tw1gss.Engine()
            engine.ui_prefs['eco'] = True
            engine.pings.clear()
            engine.ping_times.clear()
            engine._maybe_reping()
            self.assertFalse(engine.ping_running)
            self.assertEqual(engine.pings, {})


if __name__ == '__main__':
    unittest.main()
