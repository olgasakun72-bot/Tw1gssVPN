"""Catch missing mobile messages and incompatible format placeholders."""
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ('en', 'ru', 'es', 'uk', 'de', 'pl')


def android_strings(language):
    folder = 'values' if language == 'en' else 'values-' + language
    root = ET.parse(ROOT / 'android/app/src/main/res' / folder / 'strings.xml').getroot()
    items = [(item.attrib['name'], item.text or '') for item in root.findall('string')]
    if len(dict(items)) != len(items):
        raise ValueError(f'duplicate Android keys in {language}')
    return dict(items)


def ios_strings(language):
    path = ROOT / 'ios/Tw1gss' / (language + '.lproj') / 'Localizable.strings'
    lines = path.read_text(encoding='utf-8').splitlines()
    pattern = re.compile(r'^"([^"\\]+)"\s*=\s*"((?:[^"\\]|\\.)*)";$')
    pairs = []
    for line in lines:
        match = pattern.fullmatch(line)
        if not match:
            raise ValueError(f'invalid strings line: {path}: {line}')
        pairs.append(match.groups())
    if len(dict(pairs)) != len(pairs):
        raise ValueError(f'duplicate iOS keys in {language}')
    return dict(pairs)


class LocalizationTests(unittest.TestCase):
    def test_all_keys_and_numeric_placeholders_match(self):
        android_base = android_strings('en')
        ios_base = ios_strings('en')
        for language in LANGUAGES:
            for read, base, placeholder in ((android_strings, android_base, '%1$d'),
                                             (ios_strings, ios_base, '%d')):
                with self.subTest(language=language, reader=read.__name__):
                    values = read(language)
                    self.assertEqual(set(base), set(values))
                    for key, value in values.items():
                        self.assertTrue(value.strip(), (language, key))
                        self.assertEqual(value.count(placeholder), base[key].count(placeholder), (language, key))

    def test_platform_key_parity(self):
        # Android names the app and its subtitle separately; iOS has one title.
        android_keys = set(android_strings('en')) - {'app_name', 'mobile_subtitle'}
        ios_keys = set(ios_strings('en')) - {'title'}
        self.assertEqual(android_keys, ios_keys)


if __name__ == '__main__':
    unittest.main()
