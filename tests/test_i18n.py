import json
import tempfile
import unittest
from pathlib import Path

import i18n
from settings import load_settings, save_settings


class LanguageTests(unittest.TestCase):
    def test_catalog_fallback_and_translation(self):
        english = i18n.load_catalog('en')
        self.assertEqual(i18n.translate('Запустить прокси', english), 'Start proxy')
        self.assertEqual(i18n.translate('неизвестное сообщение', english), 'неизвестное сообщение')
        self.assertEqual(i18n.load_catalog('ru'), {})
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(i18n.load_catalog('en', directory), {})
            file = Path(directory) / 'locales' / 'en.json'
            file.parent.mkdir()
            file.write_text('{bad', encoding='utf-8')
            self.assertEqual(i18n.load_catalog('en', directory), {})

    def test_save_load_language_and_validate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            save_settings({'port': 1080, 'language': 'en'}, path)
            self.assertEqual(load_settings(path)['language'], 'en')
            with self.assertRaises(ValueError):
                save_settings({'port': 1080, 'language': '../../secret'}, path)
            self.assertEqual(load_settings(path)['language'], 'en')
            path.write_text(json.dumps({'language': '../../secret'}), encoding='utf-8')
            self.assertEqual(load_settings(path)['language'], 'ru')


if __name__ == '__main__':
    unittest.main()
