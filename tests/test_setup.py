"""Offline tests for update checks, verified downloads and the PC setup."""
import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import tw1gss_setup as setup
import updater


class FakeResponse(io.BytesIO):
    def __init__(self, payload, status=200):
        super().__init__(payload)
        self.status = status
        self.headers = {'Content-Length': str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def fake_opener(payload, status=200):
    def opener(request, **kwargs):
        return FakeResponse(payload, status)
    return opener


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as bundle:
        for name, data in files.items():
            bundle.writestr(name, data)
    return buffer.getvalue()


class VersionTests(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(updater.parse_version('v0.0.10'), (0, 0, 10))
        self.assertIsNone(updater.parse_version('release-1'))
        self.assertTrue(updater.is_newer('0.0.6', '0.0.5'))
        self.assertTrue(updater.is_newer('v0.1.0', '0.0.9'))
        self.assertFalse(updater.is_newer('0.0.5', '0.0.5'))
        self.assertFalse(updater.is_newer('bad', '0.0.5'))

    def test_asset_names_per_platform(self):
        self.assertEqual(updater.asset_candidates('0.0.6', 'win32')[0], 'Tw1gss-Setup-0.0.6.exe')
        self.assertIn('Tw1gssDPI-Linux-x86_64.tar.gz', updater.asset_candidates('0.0.6', 'linux'))
        self.assertEqual(updater.asset_candidates('0.0.6', 'darwin')[0], 'Tw1gssDPI-macOS-arm64.zip')

    def test_parse_sums(self):
        digest = 'a' * 64
        sums = updater.parse_sums(f'{digest}  Tw1gssDPI-Windows-x64.zip\nnot a line\n')
        self.assertEqual(sums, {'Tw1gssDPI-Windows-x64.zip': digest})


class ReleaseTests(unittest.TestCase):
    payload = [
        {'tag_name': 'v0.0.5', 'draft': False, 'prerelease': True, 'html_url': 'x',
         'assets': [{'name': 'Tw1gss-Setup-0.0.5.exe', 'browser_download_url': 'https://1', 'size': 1}]},
        {'tag_name': 'v0.0.6', 'draft': False, 'prerelease': True, 'html_url': 'y',
         'assets': [{'name': 'Tw1gssDPI-Windows-x64.zip', 'browser_download_url': 'https://2', 'size': 2},
                    {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://3', 'size': 3}]},
        {'tag_name': 'v0.0.9', 'draft': True, 'assets': []},
    ]

    def test_newest_published_release_wins(self):
        release = updater.latest_release(fetch=lambda url: self.payload)
        self.assertEqual(release['version'], '0.0.6')
        self.assertNotIn('Tw1gss-Setup-0.0.5.exe', release['files'])

    def test_mobile_ignores_desktop_only_releases(self):
        """A phone build must never be offered a Windows installer."""
        self.assertIsNone(updater.check_for_update('0.0.1', fetch=lambda url: self.payload,
                                                   mobile=True))
        phone = [{'tag_name': 'v0.5.2', 'draft': False, 'prerelease': True, 'html_url': 'z',
                  'assets': [{'name': 'Tw1gss-Android.apk', 'browser_download_url': 'https://4',
                              'size': 4}]}]
        release = updater.check_for_update('0.5.1', fetch=lambda url: phone, mobile=True)
        self.assertEqual(release['version'], '0.5.2')
        self.assertIsNone(updater.check_for_update('0.5.2', fetch=lambda url: phone, mobile=True))

    def test_check_for_update_returns_none_when_current(self):
        self.assertIsNone(updater.check_for_update('0.0.6', fetch=lambda url: self.payload))
        release = updater.check_for_update('0.0.5', fetch=lambda url: self.payload)
        self.assertEqual(release['version'], '0.0.6')
        self.assertEqual(updater.pick_asset(release, 'windows')['name'], 'Tw1gssDPI-Windows-x64.zip')
        self.assertIsNone(updater.pick_asset(release, 'linux'))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_verified_download_is_saved(self):
        payload = b'verified payload'
        digest = hashlib.sha256(payload).hexdigest()
        seen = []
        path = updater.download('https://example.com/f.bin', self.root / 'f.bin', digest,
                                fake_opener(payload), progress=lambda f, n: seen.append(f))
        self.assertEqual(path.read_bytes(), payload)
        self.assertTrue(seen and seen[-1] == 1.0)
        self.assertFalse((self.root / 'f.bin.part').exists())

    def test_checksum_mismatch_leaves_nothing(self):
        with self.assertRaisesRegex(updater.UpdateError, 'Контрольная сумма'):
            updater.download('https://example.com/f.bin', self.root / 'f.bin', 'b' * 64,
                             fake_opener(b'tampered'))
        self.assertFalse((self.root / 'f.bin').exists())
        self.assertFalse((self.root / 'f.bin.part').exists())

    def test_plain_http_is_refused(self):
        with self.assertRaises(updater.UpdateError):
            updater.download('http://example.com/f.bin', self.root / 'f.bin')

    def test_missing_checksum_file_is_reported(self):
        def failing(request, **kwargs):
            raise OSError('network down')
        release = {'version': '0.0.9', 'asset': {'name': 'Tw1gssDPI-Linux-x86_64.tar.gz',
                                                 'url': 'https://example.com/a.tgz'},
                   'files': {'SHA256SUMS.txt': {'url': 'https://example.com/sums'}}}
        with self.assertRaises(updater.UpdateError):
            updater.download_release(release, self.root, failing)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'home'
        self.root.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def test_install_records_version_and_keeps_user_data(self):
        archive = self.root / 'Tw1gssDPI-Windows-x64.zip'
        archive.write_bytes(make_zip({'Tw1gssDPI.exe': 'binary', 'VERSION': '0.0.6\n',
                                      'README.md': 'docs'}))
        (self.root / 'settings.json').write_text('{"port": "1111"}', encoding='utf-8')
        setup.install_archive(archive, '0.0.6', self.root)
        self.assertEqual(setup.installed_version(self.root), '0.0.6')
        self.assertTrue((setup.install_dir(self.root) / 'Tw1gssDPI.exe').exists())
        self.assertEqual((self.root / 'settings.json').read_text(encoding='utf-8'), '{"port": "1111"}')

    def test_update_keeps_a_backup_of_the_previous_version(self):
        first = self.root / 'a.zip'
        first.write_bytes(make_zip({'Tw1gssDPI.exe': 'old'}))
        setup.install_archive(first, '0.0.6', self.root)
        second = self.root / 'b.zip'
        second.write_bytes(make_zip({'Tw1gssDPI.exe': 'new'}))
        setup.install_archive(second, '0.0.7', self.root)
        self.assertEqual((setup.install_dir(self.root) / 'Tw1gssDPI.exe').read_text(), 'new')
        self.assertEqual((self.root / 'backup' / 'Tw1gssDPI.exe').read_text(), 'old')
        self.assertEqual(json.loads(setup.manifest_path(self.root).read_text())['version'], '0.0.7')

    def test_unsafe_archive_paths_are_rejected(self):
        archive = self.root / 'evil.zip'
        archive.write_bytes(make_zip({'../escape.txt': 'x'}))
        with self.assertRaises(updater.UpdateError):
            setup.install_archive(archive, '0.0.6', self.root)
        self.assertFalse((self.root.parent / 'escape.txt').exists())

    def test_tar_gz_archive_is_supported(self):
        archive = self.root / 'Tw1gssDPI-Linux-x86_64.tar.gz'
        with tarfile.open(archive, 'w:gz') as bundle:
            data = b'#!/bin/sh\necho ok\n'
            info = tarfile.TarInfo('Tw1gssDPI/Tw1gssDPI')
            info.size = len(data)
            bundle.addfile(info, io.BytesIO(data))
        setup.install_archive(archive, '0.0.6', self.root)
        self.assertTrue((setup.install_dir(self.root) / 'Tw1gssDPI' / 'Tw1gssDPI').exists())

    def test_failed_update_restores_the_previous_install(self):
        current = self.root / 'a.zip'
        current.write_bytes(make_zip({'Tw1gssDPI.exe': 'working'}))
        setup.install_archive(current, '0.0.6', self.root)
        with patch('tw1gss_setup.shutil.move', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                setup.install_archive(current, '0.0.7', self.root)
        self.assertEqual((setup.install_dir(self.root) / 'Tw1gssDPI.exe').read_text(), 'working')

    def test_silent_run_reports_no_update(self):
        lines = []
        with patch.object(updater, 'check_for_update', return_value=None):
            self.assertFalse(setup.silent_run(self.root, log=lines.append))
        self.assertTrue(any('Обновлений нет' in line for line in lines))

    def test_silent_run_installs_downloaded_archive(self):
        archive_bytes = make_zip({'Tw1gssDPI.exe': 'binary'})
        release = {'version': '0.0.7',
                   'asset': {'name': 'Tw1gssDPI-Windows-x64.zip', 'url': 'https://example.com/a.zip'},
                   'files': {}}
        lines = []
        with patch.object(updater, 'check_for_update', return_value=release), \
             patch.object(updater, 'download_release') as download:
            def fake_download(rel, folder, opener=None, progress=None):
                path = Path(folder) / 'a.zip'
                path.write_bytes(archive_bytes)
                return path, 'c' * 64
            download.side_effect = fake_download
            self.assertTrue(setup.silent_run(self.root, log=lines.append))
        self.assertEqual(setup.installed_version(self.root), '0.0.7')
        self.assertTrue(any('Обновлено до 0.0.7' in line for line in lines))


if __name__ == '__main__':
    unittest.main()
