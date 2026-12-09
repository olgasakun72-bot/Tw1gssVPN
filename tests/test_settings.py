import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from settings import (DEFAULTS, load_settings, parse_port, parse_timeout, save_settings,
                      settings_path)


class SettingsTests(unittest.TestCase):
    def test_port_validation(self):
        self.assertEqual(parse_port(' 1080 '), 1080)
        self.assertEqual(parse_port('65535'), 65535)
        for value in ('0', '65536', '-1', '1.5', '', '１２３'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_port(value)

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config' / 'settings.json'
            values = {'port': ' 9000 ', 'preset': 'TCP: разделение', 'url': 'https://пример.рф/'}
            save_settings(values, path)
            self.assertEqual(load_settings(path), {**DEFAULTS, **values, 'port': '9000', 'language': 'ru'})
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['url'], values['url'])
            self.assertFalse(path.with_name('settings.json.tmp').exists())

    def test_invalid_port_does_not_overwrite_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            path.write_text('original', encoding='utf-8')
            with self.assertRaises(ValueError):
                save_settings({'port': 'not a port'}, path)
            self.assertEqual(path.read_text(encoding='utf-8'), 'original')

    def test_bad_settings_fall_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            self.assertEqual(load_settings(path), DEFAULTS)
            path.write_text('{ broken', encoding='utf-8')
            self.assertEqual(load_settings(path), DEFAULTS)
            path.write_text('{"port": 12, "url": "https://test.example/"}', encoding='utf-8')
            self.assertEqual(load_settings(path)['port'], DEFAULTS['port'])
            self.assertEqual(load_settings(path)['url'], 'https://test.example/')

    def test_whitelist_and_server_fields_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            values = {'port': '1080', 'whitelist_enabled': True,
                      'whitelist_hosts': 'example.ru,  *.gosuslugi.ru ,10.0.0.0/8',
                      'blocked_hosts': 'ads.example',
                      'server': 'de1.example.net:1080', 'chain': '',
                      'catalog_url': 'https://ref.supabase.co/rest/v1/tw1gss_servers?select=*'}
            save_settings(values, path)
            loaded = load_settings(path)
            self.assertTrue(loaded['whitelist_enabled'])
            self.assertEqual(loaded['whitelist_hosts'], 'example.ru *.gosuslugi.ru 10.0.0.0/8')
            self.assertEqual(loaded['blocked_hosts'], 'ads.example')
            self.assertEqual(loaded['server'], 'de1.example.net:1080')
            self.assertEqual(loaded['catalog_url'], values['catalog_url'])
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['whitelist_enabled'], True)

    def test_non_boolean_whitelist_flag_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            path.write_text('{"whitelist_enabled": "yes"}', encoding='utf-8')
            self.assertFalse(load_settings(path)['whitelist_enabled'])

    def test_catalog_defaults_and_seen_flag(self):
        from settings import DEFAULT_CATALOG
        self.assertTrue(DEFAULT_CATALOG.startswith('https://'))
        self.assertIn('tw1gss_servers', DEFAULT_CATALOG)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            save_settings({'port': '1080', 'catalog_seen': True}, path)
            loaded = load_settings(path)
            self.assertTrue(loaded['catalog_seen'])
            self.assertEqual(loaded['catalog_url'], '')
            path.write_text('{"catalog_seen": "yes"}', encoding='utf-8')
            self.assertFalse(load_settings(path)['catalog_seen'])

    def test_connection_tuning_keys_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            values = {'port': '1080', 'connect_timeout': '15', 'keepalive': False,
                      'dns_cache': False, 'auto_connect': True, 'auto_fastest': True}
            save_settings(values, path)
            loaded = load_settings(path)
            self.assertEqual(loaded['connect_timeout'], '15')
            self.assertFalse(loaded['keepalive'])
            self.assertFalse(loaded['dns_cache'])
            self.assertTrue(loaded['auto_connect'])
            self.assertTrue(loaded['auto_fastest'])

    def test_timeout_validation(self):
        self.assertEqual(parse_timeout(' 10 '), 10)
        for value in ('0', '31', '-1', '2.5', 'fast', ''):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_timeout(value)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            with self.assertRaises(ValueError):
                save_settings({'port': '1080', 'connect_timeout': '99'}, path)
            # a bad saved value falls back to the default instead of crashing
            path.write_text('{"connect_timeout": "soon"}', encoding='utf-8')
            self.assertEqual(load_settings(path)['connect_timeout'],
                             DEFAULTS['connect_timeout'])

    def test_windows_appdata_location(self):
        with patch.dict('os.environ', {'APPDATA': '/appdata'}):
            self.assertEqual(settings_path(), Path('/appdata/Tw1gssDPI/settings.json'))


if __name__ == '__main__':
    unittest.main()
