"""Tests for packaged-build hardening and installation integrity."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import integrity


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'Tw1gssDPI.exe').write_bytes(b'binary')
        (self.root / 'assets').mkdir()
        (self.root / 'assets' / 'twigs.png').write_bytes(b'png')
        (self.root / '__pycache__').mkdir()
        (self.root / '__pycache__' / 'x.pyc').write_bytes(b'cache')

    def tearDown(self):
        self.temp.cleanup()

    def test_manifest_skips_caches(self):
        integrity.write_manifest(self.root)
        data = json.loads((self.root / integrity.MANIFEST_NAME).read_text())
        self.assertEqual(sorted(data['files']), ['Tw1gssDPI.exe', 'assets/twigs.png'])

    def test_verify_detects_changes(self):
        integrity.write_manifest(self.root)
        self.assertTrue(integrity.verify_manifest(self.root)['ok'])
        (self.root / 'Tw1gssDPI.exe').write_bytes(b'patched')
        report = integrity.verify_manifest(self.root)
        self.assertFalse(report['ok'])
        self.assertEqual(report['changed'], ['Tw1gssDPI.exe'])
        (self.root / 'assets' / 'twigs.png').unlink()
        report = integrity.verify_manifest(self.root)
        self.assertEqual(report['missing'], ['assets/twigs.png'])

    def test_missing_manifest_is_not_an_error(self):
        report = integrity.verify_manifest(self.root)
        self.assertTrue(report['ok'])
        self.assertFalse(report['manifest'])

    def test_hardening_only_applies_to_frozen_builds(self):
        with patch.object(integrity, 'packaged', return_value=False):
            self.assertFalse(integrity.prefer_packaged_python())
        with patch.object(integrity, 'packaged', return_value=True), \
             patch.object(integrity.sys, 'dont_write_bytecode', False):
            self.assertTrue(integrity.prefer_packaged_python())

    def test_source_fingerprint_is_stable(self):
        first = integrity.source_fingerprint([self.root / 'Tw1gssDPI.exe'])
        second = integrity.source_fingerprint([self.root / 'Tw1gssDPI.exe'])
        self.assertEqual(first, second)
        (self.root / 'Tw1gssDPI.exe').write_bytes(b'other')
        self.assertNotEqual(first, integrity.source_fingerprint([self.root / 'Tw1gssDPI.exe']))


if __name__ == '__main__':
    unittest.main()
