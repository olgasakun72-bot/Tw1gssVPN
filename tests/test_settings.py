import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from settings import DEFAULTS, load_settings, parse_port, save_settings, settings_path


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
            values = {'port': ' 9000 ', 'executable': 'C:/тест/ciadpi.exe',
                      'preset': 'Разделение', 'url': 'https://example.com/'}
            save_settings(values, path)
            self.assertEqual(load_settings(path), {**values, 'port': '9000'})
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['executable'], values['executable'])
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

    def test_windows_appdata_location(self):
        with patch.dict('os.environ', {'APPDATA': '/appdata'}):
            self.assertEqual(settings_path(), Path('/appdata/Tw1gssDPI/settings.json'))


if __name__ == '__main__':
    unittest.main()
